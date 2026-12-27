"""Find fonts and measure text, so nothing is drawn wider than the frame."""
import os
import struct
from functools import lru_cache
from pathlib import Path

from . import ShabdcapError


def folders(extra=None):
    places = [extra, os.environ.get("SHABDCAP_FONTS"), Path.home() / "Fonts",
              Path.home() / ".fonts", Path.home() / "Library/Fonts",
              Path.home() / "AppData/Local/Microsoft/Windows/Fonts",
              "C:/Windows/Fonts", "/usr/share/fonts", "/Library/Fonts"]
    return [Path(p) for p in places if p and Path(p).is_dir()]


@lru_cache(maxsize=None)
def find(filename, extra=None):
    for folder in folders(extra):
        for hit in folder.rglob(filename):
            return hit
    raise ShabdcapError(f"Font {filename} was not found. Run: python -m shabdcap fonts. "
                        "Or pass the folder that has it with --fonts.")


class Font:
    def __init__(self, path):
        self.path = Path(path)
        self.data = self.path.read_bytes()
        count = self._u16(4)
        self.tables = {}
        for i in range(count):
            tag, _, offset, length = struct.unpack_from(">4sIII", self.data, 12 + 16 * i)
            self.tables[tag.decode("latin-1")] = (offset, length)
        self.upem = self._u16(self.tables["head"][0] + 18)
        os2 = self.tables["OS/2"][0]
        # Subtitle renderers size text by this height, not by the em square.
        self.line = self._u16(os2 + 74) + self._u16(os2 + 76)
        self.name = self._full_name()
        self.cmap = self._read_cmap()
        self.long_metrics = self._u16(self.tables["hhea"][0] + 34)

    def _u16(self, at):
        return struct.unpack_from(">H", self.data, at)[0]

    def _full_name(self):
        base = self.tables["name"][0]
        count, strings = struct.unpack_from(">HH", self.data, base + 2)
        for i in range(count):
            platform, _, language, name_id, length, offset = struct.unpack_from(
                ">6H", self.data, base + 6 + 12 * i)
            if platform == 3 and name_id == 4 and language == 0x409:
                at = base + strings + offset
                return self.data[at:at + length].decode("utf-16-be")
        raise ShabdcapError(f"Could not read the font name in {self.path.name}.")

    def _read_cmap(self):
        base = self.tables["cmap"][0]
        best = None
        for i in range(self._u16(base + 2)):
            platform, encoding, offset = struct.unpack_from(">HHI", self.data, base + 4 + 8 * i)
            kind = self._u16(base + offset)
            if (platform in (0, 3)) and kind in (4, 12) and (best is None or kind > best[0]):
                best = (kind, base + offset)
        if best is None:
            raise ShabdcapError(f"{self.path.name} has no readable character map.")
        return self._cmap12(best[1]) if best[0] == 12 else self._cmap4(best[1])

    def _cmap12(self, at):
        table = {}
        for i in range(struct.unpack_from(">I", self.data, at + 12)[0]):
            first, last, glyph = struct.unpack_from(">III", self.data, at + 16 + 12 * i)
            for code in range(first, last + 1):
                table[code] = glyph + code - first
        return table

    def _cmap4(self, at):
        table, n = {}, self._u16(at + 6) // 2
        ends, starts = at + 14, at + 16 + 2 * n
        deltas, ranges = starts + 2 * n, starts + 4 * n
        for i in range(n):
            start, end = self._u16(starts + 2 * i), self._u16(ends + 2 * i)
            delta, offset = self._u16(deltas + 2 * i), self._u16(ranges + 2 * i)
            for code in range(start, min(end, 0xFFFE) + 1):
                if offset == 0:
                    glyph = (code + delta) & 0xFFFF
                else:
                    glyph = self._u16(ranges + 2 * i + offset + 2 * (code - start))
                    glyph = (glyph + delta) & 0xFFFF if glyph else 0
                if glyph:
                    table[code] = glyph
        return table

    def width(self, text, size, tracking=0):
        """Width in pixels when drawn at this subtitle font size."""
        hmtx, units = self.tables["hmtx"][0], 0
        for char in text:
            glyph = self.cmap.get(ord(char), 0)
            units += self._u16(hmtx + 4 * min(glyph, self.long_metrics - 1))
        return units * size / self.line + tracking * len(text)

    def missing(self, text):
        return sorted({c for c in text if not c.isspace() and ord(c) not in self.cmap
                       and c not in "\u200c\u200d"})


@lru_cache(maxsize=None)
def load(filename, extra=None):
    return Font(find(filename, extra))
