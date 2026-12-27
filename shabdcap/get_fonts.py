"""Download the open-licence fonts the styles use, from Google's font collection."""
import urllib.request
from pathlib import Path

from . import ShabdcapError

SOURCE = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FILES = ("poppins/Poppins-Medium.ttf", "poppins/Poppins-SemiBold.ttf",
         "instrumentserif/InstrumentSerif-Italic.ttf", "anton/Anton-Regular.ttf",
         "mukta/Mukta-Medium.ttf", "mukta/Mukta-ExtraBold.ttf")


def download(folder):
    """Save the fonts that are missing and return their names."""
    folder, saved = Path(folder), []
    folder.mkdir(parents=True, exist_ok=True)
    for path in FILES:
        target = folder / path.rsplit("/", 1)[1]
        if target.exists():
            continue
        try:
            with urllib.request.urlopen(SOURCE + path, timeout=60) as reply:
                data = reply.read()
        except OSError as error:
            raise ShabdcapError(f"Could not download {target.name}: {error}") from error
        if data[:4] not in (b"\0\1\0\0", b"true"):
            raise ShabdcapError(f"{target.name} did not arrive as a font. Try again later.")
        target.write_bytes(data)
        saved.append(target.name)
    return saved
