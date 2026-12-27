"""Small wrappers around ffmpeg and ffprobe."""
import json
import shutil
import subprocess

from . import ShabdcapError

HDR_TRANSFERS = {"smpte2084": "HDR (PQ)", "arib-std-b67": "HDR (HLG)"}


def run(cmd, cwd=None):
    if shutil.which(cmd[0]) is None:
        raise ShabdcapError(f"{cmd[0]} was not found. Install FFmpeg and add it to your PATH.")
    done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        tail = "\n".join(done.stderr.strip().splitlines()[-6:])
        raise ShabdcapError(f"{cmd[0]} failed:\n{tail}")
    return done


def _ratio(text):
    top, _, bottom = (text or "0/1").partition("/")
    bottom = float(bottom or 1)
    return float(top) / bottom if bottom else 0.0


def loudness(path):
    """Measure the sound. Returns FFmpeg's loudnorm figures."""
    err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0",
               "-af", "loudnorm=print_format=json", "-f", "null", "-"]).stderr
    return json.loads(err[err.rindex("{"):err.rindex("}") + 1])


def probe(path):
    out = run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
               "-of", "json", str(path)]).stdout
    data = json.loads(out)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    if video is None:
        raise ShabdcapError(f"{path} has no video in it.")
    audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    width, height = video["width"], video["height"]
    for side in video.get("side_data_list", []):
        # Phones often store vertical video sideways with a rotation note.
        if abs(int(side.get("rotation", 0))) % 180 == 90:
            width, height = height, width
    return {
        "width": width, "height": height,
        "fps": _ratio(video.get("avg_frame_rate")),
        "duration": float(data["format"].get("duration", 0)),
        "codec": video["codec_name"], "pix_fmt": video.get("pix_fmt", ""),
        "transfer": video.get("color_transfer", "unknown"),
        "matrix": video.get("color_space", "unknown"),
        "audio": audio["codec_name"] if audio else None,
    }
