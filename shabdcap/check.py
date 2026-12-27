"""Look for problems that spoil an upload."""
import re

from .media import HDR_TRANSFERS, loudness, probe, run


def first_frame_brightness(path):
    out = run(["ffmpeg", "-hide_banner", "-i", str(path), "-frames:v", "1", "-an", "-vf",
               "format=yuv420p,signalstats,metadata=print:file=-", "-f", "null", "-"]).stdout
    return float(re.search(r"YAVG=([\d.]+)", out)[1])


def report(path):
    """Return a list of (level, message) where level is ok, warn or fail."""
    info, rows = probe(path), []

    def add(level, message):
        rows.append((level, message))

    w, h = info["width"], info["height"]
    if abs(w / h - 9 / 16) > 0.01:
        add("fail", f"Shape is {w}x{h}, not vertical 9:16.")
    elif w < 1080:
        add("warn", f"{w}x{h} is small. 1080x1920 looks sharper.")
    else:
        add("ok", f"Vertical 9:16 at {w}x{h}.")
    if info["transfer"] in HDR_TRANSFERS:
        add("fail", f"{HDR_TRANSFERS[info['transfer']]} video can look washed out. Export as SDR Rec.709.")
    else:
        add("ok", "Standard dynamic range.")
    if info["codec"] == "h264" and info["pix_fmt"] in ("yuv420p", "yuvj420p"):
        add("ok", "H.264, 8-bit. Plays everywhere.")
    else:
        add("warn", f"{info['codec']} {info['pix_fmt']} may not play on every phone.")
    fps = info["fps"]
    add("ok" if 23 <= fps <= 60.1 else "warn", f"{fps:.2f} frames a second.")
    level = first_frame_brightness(path)
    add("warn" if level < 24 else "ok",
        "The first frame is almost black, so the preview may be too." if level < 24
        else "The first frame is visible.")
    if not info["audio"]:
        add("warn", "There is no sound.")
    else:
        sound = loudness(path)
        loud, peak = float(sound["input_i"]), float(sound["input_tp"])
        if loud < -50:
            add("warn", "The sound is silent or nearly silent.")
        else:
            good = -16.5 <= loud <= -12.5
            add("ok" if good else "warn", f"Loudness {loud:.1f} LUFS" + ("." if good else ", aim for about -14."))
            add("ok" if peak <= -0.9 else "warn",
                f"Loudest peak {peak:.1f} dBTP" + ("." if peak <= -0.9 else ", keep it below -1."))
    return rows
