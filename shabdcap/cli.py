import argparse
import shutil
import sys
import tempfile
from pathlib import Path

from . import ShabdcapError, __version__, captions, check, get_fonts, grade, hdr, words
from .media import HDR_TRANSFERS, loudness, probe, run
from .styles import STYLES


def _strength(text):
    value = float(text)
    if not 0 <= value <= 1:
        raise argparse.ArgumentTypeError("use a number from 0 to 1")
    return value


def _cube(args):
    look = grade.LOOKS[args.look] if args.look else {}
    strength = look.get("strength", grade.STRENGTH) if args.strength is None else args.strength
    return grade.cube(look, strength, title=f"Shabdcap {args.look or 'light'}", light=args.brighten)


def _size(info, keep):
    """Reels are 1080 wide, so shrink bigger footage. Sizes must be even."""
    width, height = info["width"], info["height"]
    shrink = 1 if keep else min(1, 1080 / min(width, height))
    return round(width * shrink / 2) * 2, round(height * shrink / 2) * 2


def _level_sound(source):
    """Bring quiet or loud speech to the level apps expect."""
    found = loudness(source)
    if float(found["input_i"]) < -50:
        return []       # silence, nothing to raise
    known = ":".join(f"measured_{ours}={found[theirs]}" for ours, theirs in (
        ("I", "input_i"), ("TP", "input_tp"), ("LRA", "input_lra"), ("thresh", "input_thresh")))
    return ["-af", f"loudnorm=I=-14:TP=-2:LRA=11:{known}:offset={found['target_offset']}", "-ar", "48000"]


def make(args):
    source, target = Path(args.video).resolve(), Path(args.output).resolve()
    if not source.exists():
        raise ShabdcapError(f"Video not found: {source}")
    if source == target:
        raise ShabdcapError("The output must be a different file from the input.")
    if target.exists() and not args.overwrite:
        raise ShabdcapError(f"{target.name} already exists. Add --overwrite to replace it.")
    if args.kicker and not args.title:
        raise ShabdcapError("--kicker needs --title as well.")
    info = probe(source)
    is_hdr = info["transfer"] in HDR_TRANSFERS
    width, height = _size(info, args.keep_size)
    resized = (width, height) != (info["width"], info["height"])
    if not (args.words or args.title or args.look or args.brighten or args.level_sound or args.fps or is_hdr or resized):
        raise ShabdcapError("Nothing to do. Add --words, --title, --look, --brighten or --level-sound.")
    if is_hdr:
        print(f"This is {HDR_TRANSFERS[info['transfer']]} footage, so I am converting it to normal colour.")

    with tempfile.TemporaryDirectory(prefix="shabdcap-") as folder:
        # Work from inside the folder: filter paths then need no escaping.
        work, chain = Path(folder), []
        if args.fps:
            chain.append(f"fps={args.fps}")
        if resized:
            chain.append(f"scale={width}:{height}:flags=lanczos")
        matrix = "bt2020" if is_hdr else info["matrix"] if info["matrix"] in ("bt709", "smpte170m", "bt470bg") else "bt709"
        cubes = {}
        if is_hdr:
            cubes["hdr.cube"] = hdr.cube(info["transfer"])
        if args.look or args.brighten:
            cubes["look.cube"] = _cube(args)
        if cubes:
            chain += [f"scale=in_color_matrix={matrix}", "format=gbrp10" if is_hdr else "format=gbrp"]
        for name, table in cubes.items():
            (work / name).write_text(table, encoding="ascii")
            chain.append(f"lut3d=file={name}:interp=tetrahedral")
        chain += [f"scale={'' if cubes else f'in_color_matrix={matrix}:'}"
                  "out_color_matrix=bt709:out_range=tv", "format=yuv420p",
                  # Phone clips label every frame as HDR. Drop that, or players convert twice.
                  "sidedata=mode=delete",
                  "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"]
        if args.words or args.title:
            style = STYLES[args.style]
            text = captions.build(words.load(args.words) if args.words else [], style,
                                  width, height, args.position,
                                  args.title, args.kicker, args.title_length, args.title_position, args.fonts, args.shade)
            (work / "text.ass").write_text(text, encoding="utf-8")
            (work / "fonts").mkdir()
            for font in captions.font_files(style, args.fonts):
                shutil.copy(font, work / "fonts")
            chain.append("ass=filename=text.ass:fontsdir=fonts:shaping=complex")
        run(["ffmpeg", "-hide_banner", "-y", "-i", str(source), "-map", "0:v:0", "-map", "0:a:0?",
             "-vf", ",".join(chain), "-c:v", "libx264", "-crf", str(args.crf), "-preset", args.preset,
             "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
             "-color_range", "tv", *(_level_sound(source) if args.level_sound and info["audio"] else []),
             # Phones store where a clip was filmed. Never pass that on.
             "-map_metadata", "-1", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart",
             str(work / "out.mp4")], cwd=work)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(work / "out.mp4", target)
    print(f"Saved {target}")


def transcribe(args):
    found = words.transcribe(args.video, args.model, args.language)
    if not found:
        raise ShabdcapError("No speech was found.")
    words.save(found, args.output)
    print(f"Saved {len(found)} words to {args.output}. Read it through and fix any mistakes "
          "before captioning. Put *stars* around a word to make it big.")


def fetch_fonts(args):
    saved = get_fonts.download(args.folder)
    print(f"Saved {len(saved)} fonts to {args.folder}." if saved else f"All fonts are already in {args.folder}.")


def show(args):
    for heading, table in (("Type styles", STYLES), ("Colour looks", grade.LOOKS)):
        print(heading)
        for name, item in table.items():
            print(f"  {name:<10} {item['about']}")


def lut(args):
    Path(args.output).write_text(
        _cube(args), encoding="ascii")
    print(f"Saved {args.output}. Use it on SDR Rec.709 footage.")


def inspect(args):
    rows = check.report(args.video)
    for level, message in rows:
        print(f"{level.upper():<5} {message}")
    return 1 if any(level == "fail" for level, _ in rows) else 0


def parser():
    top = argparse.ArgumentParser(prog="shabdcap", description="Finish vertical video from one command.")
    top.add_argument("--version", action="version", version=__version__)
    sub = top.add_subparsers(required=True, metavar="command")

    p = sub.add_parser("make", help="add captions, a title and a colour look")
    p.add_argument("video")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--words", help="word timings (.json) or subtitles (.srt)")
    p.add_argument("--style", choices=STYLES, default="editorial")
    p.add_argument("--position", type=_strength, default=0.74, help="caption height, 0 top to 1 bottom")
    p.add_argument("--title")
    p.add_argument("--kicker", help="small line above the title")
    p.add_argument("--title-length", type=float, default=2.5)
    p.add_argument("--title-position", type=_strength, default=0.20, help="title height, 0 top to 1 bottom")
    p.add_argument("--shade", type=_strength, default=0, help="soft dark patch behind the text, 0 to 1, for busy pictures")
    p.add_argument("--look", choices=grade.LOOKS)
    p.add_argument("--strength", type=_strength, help="0 to 1, normally 0.8")
    p.add_argument("--brighten", type=_strength, default=0, help="lift dark faces, 0 to 1")
    p.add_argument("--level-sound", action="store_true", help="bring speech to -14 LUFS, the usual level for apps")
    p.add_argument("--fps", type=int, choices=(24, 25, 30, 50, 60), help="change the frame rate")
    p.add_argument("--keep-size", action="store_true", help="do not shrink 4K footage to 1080 wide")
    p.add_argument("--fonts", help="folder that holds the fonts")
    p.add_argument("--crf", type=int, default=17, help="quality, lower is better")
    p.add_argument("--preset", default="medium", help="x264 speed preset")
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(run=make)

    p = sub.add_parser("transcribe", help="write word timings from speech")
    p.add_argument("video")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--model", default="small")
    p.add_argument("--language", help="for example en or hi")
    p.set_defaults(run=transcribe)

    p = sub.add_parser("lut", help="save a look as a .cube file")
    p.add_argument("look", choices=grade.LOOKS)
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--strength", type=_strength, help="0 to 1, normally 0.8")
    p.add_argument("--brighten", type=_strength, default=0, help="lift dark faces, 0 to 1")
    p.set_defaults(run=lut)

    p = sub.add_parser("check", help="find problems before you upload")
    p.add_argument("video")
    p.set_defaults(run=inspect)

    p = sub.add_parser("fonts", help="download the free fonts the styles use")
    p.add_argument("folder", nargs="?", default=str(Path.home() / "Fonts"))
    p.set_defaults(run=fetch_fonts)

    p = sub.add_parser("list", help="show styles and looks")
    p.set_defaults(run=show)
    return top


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = parser().parse_args(argv)
    try:
        return args.run(args) or 0
    except ShabdcapError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
