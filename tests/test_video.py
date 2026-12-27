"""End-to-end tests. They make their own small clips, so no footage is needed."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from shabdcap import check, hdr
from shabdcap.cli import main
from shabdcap.media import loudness, probe, run


def clip(path, source, extra=(), sound=True):
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source]
    if sound:
        cmd += ["-f", "lavfi", "-i", "sine=frequency=300:duration=2", "-c:a", "aac"]
    run(cmd + ["-t", "2", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "8",
               "-pix_fmt", "yuv420p", *extra, str(path)])


def pixel(path, x, y, at=1.0):
    """Average colour of a small square, read as Rec.709."""
    import subprocess
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1", "-vf",
                          f"scale=in_color_matrix=bt709,format=gbrp,crop=16:16:{x}:{y},scale=1:1:flags=area,format=rgb24",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return tuple(raw[:3])


def cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([str(a) for a in args])
    return code, out.getvalue() + err.getvalue()


class Video(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        # A space and an apostrophe on purpose: these often break video tools.
        cls.dir = Path(cls.temp.name) / "Editor's reels"
        cls.dir.mkdir()
        cls.grey = cls.dir / "grey clip.mp4"
        clip(cls.grey, "color=0x806040:s=540x960:r=24", ["-vf", "scale=out_color_matrix=bt709", "-colorspace", "bt709"])
        cls.words = cls.dir / "words.json"
        cls.words.write_text(json.dumps([{"text": "WWWW", "start": 0.1, "end": 0.4}]), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_look_at_zero_strength_keeps_colour(self):
        out = self.dir / "same.mp4"
        self.assertEqual(cli("make", self.grey, "-o", out, "--look", "food", "--strength", 0, "--crf", 8)[0], 0)
        for a, b in zip(pixel(self.grey, 200, 200), pixel(out, 200, 200)):
            self.assertLessEqual(abs(a - b), 3)

    def test_captions_appear_in_place_and_nowhere_else(self):
        out = self.dir / "text.mp4"
        code, said = cli("make", self.grey, "-o", out, "--words", self.words, "--style", "loud", "--crf", 8)
        self.assertEqual(code, 0, said)
        middle, before = int(960 * 0.74) - 8, pixel(self.grey, 262, 200)
        changed = [pixel(out, x, middle) for x in range(170, 350, 20)]
        self.assertTrue(any(abs(c[2] - before[2]) > 40 for c in changed), changed)
        self.assertLessEqual(abs(pixel(out, 262, 200)[0] - before[0]), 3)

    def test_output_keeps_size_length_and_sound(self):
        out = self.dir / "keep.mp4"
        cli("make", self.grey, "-o", out, "--title", "Hello", "--kicker", "A small")
        a, b = probe(self.grey), probe(out)
        self.assertEqual((a["width"], a["height"], a["fps"]), (b["width"], b["height"], b["fps"]))
        self.assertAlmostEqual(a["duration"], b["duration"], delta=0.1)
        self.assertEqual(b["audio"], "aac")

    def test_silent_video_works(self):
        quiet, out = self.dir / "quiet.mp4", self.dir / "quiet out.mp4"
        clip(quiet, "color=gray:s=540x960:r=24", sound=False)
        self.assertEqual(cli("make", quiet, "-o", out, "--look", "clean")[0], 0)
        self.assertIsNone(probe(out)["audio"])

    def test_hdr_becomes_normal_video(self):
        for number, name in ((18, "arib-std-b67"), (16, "smpte2084")):
            source, out = self.dir / f"{name}.mp4", self.dir / f"{name} out.mp4"
            clip(source, "color=0x909090:s=540x960:r=24",
                 ["-bsf:v", f"h264_metadata=transfer_characteristics={number}:matrix_coefficients=9:colour_primaries=9"])
            code, said = cli("make", source, "-o", out, "--crf", 8)
            self.assertEqual(code, 0, said)
            self.assertIn("HDR", said)
            self.assertEqual(probe(out)["transfer"], "bt709")
            wanted = hdr.convert((0x90 / 255,) * 3, name)[0] * 255
            for value in pixel(out, 200, 200):
                self.assertAlmostEqual(value, wanted, delta=4)

    def test_phone_clip_is_made_ready(self):
        """Big, turned sideways, quiet, 60 fps and carrying a location."""
        flat, phone, out = self.dir / "flat.mp4", self.dir / "phone.mov", self.dir / "phone out.mp4"
        clip(flat, "color=gray:s=3840x2160:r=60", ["-af", "volume=-12dB"])
        run(["ffmpeg", "-v", "error", "-y", "-display_rotation", "90", "-i", str(flat), "-c", "copy",
             "-metadata", "location=+12.3456+065.4321/", str(phone)])
        self.assertIn("12.3456", self.tags(phone))
        self.assertEqual(probe(phone)["width"], 2160)
        code, said = cli("make", phone, "-o", out, "--level-sound", "--fps", 30, "--preset", "ultrafast")
        self.assertEqual(code, 0, said)
        info = probe(out)
        self.assertEqual((info["width"], info["height"], info["fps"]), (1080, 1920, 30))
        self.assertNotIn("12.3456", self.tags(out))
        self.assertAlmostEqual(float(loudness(out)["input_i"]), -14, delta=1.5)

    def tags(self, path):
        return run(["ffprobe", "-v", "error", "-show_entries", "format_tags:stream_tags", str(path)]).stdout

    def test_never_overwrites_by_accident(self):
        code, said = cli("make", self.grey, "-o", self.words, "--look", "warm")
        self.assertEqual(code, 2)
        self.assertIn("--overwrite", said)
        self.assertEqual(cli("make", self.grey, "-o", self.grey, "--look", "warm", "--overwrite")[0], 2)

    def test_check_finds_problems(self):
        wide = self.dir / "wide.mp4"
        clip(wide, "color=black:s=640x360:r=24", sound=False)
        found = check.report(wide)
        self.assertIn("fail", [level for level, _ in found])
        text = " ".join(m for _, m in found)
        for word in ("not vertical", "almost black", "no sound"):
            self.assertIn(word, text)
        self.assertEqual(cli("check", wide)[0], 1)
        self.assertEqual(cli("check", self.grey)[0], 0)


if __name__ == "__main__":
    unittest.main()
