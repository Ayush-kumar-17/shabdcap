"""Make the pictures in the README. Every background is generated, so nothing here
shows a real person or needs a licence. Run from the main folder: python demo/make_demo.py"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
from shabdcap import grade            # noqa: E402
from shabdcap.cli import main         # noqa: E402
from shabdcap.media import run        # noqa: E402

PANELS = (("editorial", "0x2b1a3d", "0xe08a5b", "Say it *softly*"),
          ("loud", "0x0b1f33", "0x1d7a78", "Say it *louder*"),
          ("clean", "0x3a2a22", "0xb98a63", "Say it clearly"),
          ("hindi", "0x14281d", "0x86a35a", "अपनी बात *हिंदी में* कहिए"))


def styles(work):
    parts = []
    for name, dark, light, text in PANELS:
        said = [{"text": t, "start": 0.3 + i * 0.35, "end": 0.6 + i * 0.35} for i, t in enumerate(text.split())]
        (work / "words.json").write_text(json.dumps(said, ensure_ascii=False), encoding="utf-8")
        run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
             f"gradients=s=1080x1920:c0={dark}:c1={light}:x0=0:y0=0:x1=1080:y1=1920:speed=0.004:d=3:r=24",
             "-pix_fmt", "yuv420p", str(work / "back.mp4")])
        if main(["make", str(work / "back.mp4"), "-o", str(work / f"{name}.mp4"),
                 "--words", str(work / "words.json"), "--style", name, "--position", "0.5"]):
            raise SystemExit(1)
        parts += ["-i", str(work / f"{name}.mp4")]
    run(["ffmpeg", "-v", "error", "-y", *parts, "-filter_complex",
         "hstack=4,crop=iw:1000:0:460,scale=1200:-2:flags=lanczos,fps=15,split[a][b];"
         "[a]palettegen=max_colors=160[p];[b][p]paletteuse=dither=bayer:bayer_scale=4", str(HERE / "styles.gif")])


def looks(work):
    """A test card: a sunset gradient, skin tones, strong colours and a grey ramp."""
    skin = ("0xf1c9a5", "0xd9a06f", "0xa86b42", "0x6b3f26")
    strong = ("0xc8322b", "0xe5a72e", "0x3f8a4c", "0x2d5fa6")
    boxes = [f"drawbox=x={i * 75}:y={y}:w=75:h=90:color={c}:t=fill"
             for y, row in ((240, skin), (330, strong)) for i, c in enumerate(row)]
    boxes += [f"drawbox=x={i * 30}:y=420:w=30:h=60:color=0x{v:02x}{v:02x}{v:02x}:t=fill"
              for i, v in enumerate(range(0, 256, 28))]
    names, chain = ["original", *grade.LOOKS], []
    for name in names[1:]:
        look = grade.LOOKS[name]
        (work / f"{name}.cube").write_text(grade.cube(look, look.get("strength", grade.STRENGTH)), encoding="ascii")
    chain.append(f"gradients=s=300x480:c0=0x23365c:c1=0xf2b27a:x0=150:y0=0:x1=150:y1=240:d=1:r=1,"
                 f"{','.join(boxes)},format=gbrp,split={len(names)}" + "".join(f"[i{n}]" for n in names))
    for name in names:
        chain.append(f"[i{name}]{'null' if name == 'original' else f'lut3d=file={name}.cube'}[o{name}]")
    chain.append("".join(f"[o{n}]" for n in names) + f"hstack={len(names)},format=rgb24")
    run(["ffmpeg", "-v", "error", "-y", "-filter_complex", ";".join(chain), "-frames:v", "1",
         str((HERE / "looks.png").resolve())], cwd=work)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        styles(Path(folder))
        looks(Path(folder))
