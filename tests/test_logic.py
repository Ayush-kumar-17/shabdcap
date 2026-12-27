import json
import tempfile
import unittest
from pathlib import Path

from shabdcap import ShabdcapError, captions, fonts, get_fonts, grade, hdr, words
from shabdcap.styles import SAFE, STYLES
from shabdcap.words import Word


def spoken(text, step=0.3):
    return [Word(t, i * step, i * step + 0.25) for i, t in enumerate(text.split())]


class Words(unittest.TestCase):
    def test_reads_whisper_and_plain_json(self):
        item = {"word": " hello", "start": 0, "end": 1}
        self.assertEqual(words.from_json({"segments": [{"words": [item]}]})[0].text, "hello")
        self.assertEqual(words.from_json([{"text": "hi", "start": 0, "end": 1}])[0].text, "hi")

    def test_stars_mark_emphasis_and_survive_saving(self):
        found = words.from_json([{"text": "*sale*,", "start": 0, "end": 1}])
        self.assertTrue(found[0].strong)
        self.assertEqual(found[0].text, "sale,")
        with tempfile.TemporaryDirectory() as d:
            words.save(found, Path(d) / "w.json")
            self.assertTrue(words.load(Path(d) / "w.json")[0].strong)

    def test_srt_time_is_shared_out_exactly(self):
        found = words.from_srt("1\n00:00:01,000 --> 00:00:03,000\none three\n\n2\n00:00:04,000 --> 00:00:05,000\nend\n")
        self.assertEqual([w.text for w in found], ["one", "three", "end"])
        self.assertAlmostEqual(found[0].start, 1)
        self.assertAlmostEqual(found[1].end, 3)

    def test_phrases_break_on_pause_and_sentence_and_lose_nothing(self):
        said = spoken("this is one. and here is a much longer second thought")
        groups = words.phrases(said, 5)
        self.assertEqual([w.text for w in groups[0]], ["this", "is", "one."])
        self.assertEqual([w for g in groups for w in g], said)
        self.assertEqual(len(words.phrases([Word("a", 0, 1), Word("b", 3, 4)])), 2)

    def test_long_runs_split_evenly_and_never_after_a_small_word(self):
        self.assertEqual([len(g) for g in words.phrases(spoken("one two three four five six"), 5)], [3, 3])
        groups = words.phrases(spoken("My head is always full of ideas."), 5)
        self.assertEqual([" ".join(w.text for w in g) for g in groups],
                         ["My head is always", "full of ideas."])

    def test_breaks_at_commas_and_before_joining_words(self):
        def read(text):
            return [" ".join(w.text for w in g) for g in words.phrases(spoken(text), 5)]
        self.assertEqual(read("I just couldn't get them out, the way I saw them."),
                         ["I just couldn't", "get them out,", "the way I saw them."])
        self.assertEqual(read("So I sat down and I tried."), ["So I sat down", "and I tried."])

    def test_hindi_small_words_stay_with_their_noun(self):
        for text in ("आपका स्वागत है Green Valley में, हम लेके आए हैं", "aapka swagat hai hamari colony mein aaj hum aaye hain"):
            for group in words.phrases(spoken(text))[1:]:
                self.assertNotIn(group[0].text.strip(","), words.TRAILING, text)

    def test_a_correction_can_split_one_word(self):
        found = words.from_json([{"text": "Maa jaisi?", "start": 1, "end": 2}])
        self.assertEqual([w.text for w in found], ["Maa", "jaisi?"])
        self.assertEqual((found[0].start, found[1].end), (1, 2))

    def test_timing_snaps_to_real_speech(self):
        # Taken from a real reel: words stretched over silence, a missed phone voice,
        # and a word placed just before the speech it belongs to.
        heard = [("haan", 0, 2.22), ("papa", 2.22, 2.64), ("hai", 5.88, 9.3), ("kya", 9.3, 9.52),
                 ("khaya", 9.52, 11.24), ("maa", 17.96, 18.66), ("thodi", 20.8, 21.12)]
        speech = [(1.89, 3.23), (4.96, 6.24), (6.59, 6.81), (19.11, 19.58), (20.87, 21.31)]
        done = words.tidy([Word(*w) for w in heard], speech)
        for word, real in zip(done, (1.93, 2.16, 5.84, 9.25, 9.45, 18.92, 20.74)):
            self.assertAlmostEqual(word.start, real, delta=0.2, msg=word.text)
        self.assertLess(done[2].end, 6.5)
        self.assertLess(done[4].end, 10.5)

    def test_stars_never_reach_the_screen(self):
        def read(text):
            return words._mark(spoken(text))
        self.assertEqual([w.strong for w in read("so *big sale* now")], [False, True, True, False])
        self.assertEqual([w.strong for w in read("a *half typed star")], [False, True, False, False])
        for text in ("*a*", "*a b*", "*a", "a*", "x * y", "**a**"):
            self.assertFalse(any("*" in w.text for w in read(text)), text)

    def test_bad_files_give_clear_errors(self):
        with tempfile.TemporaryDirectory() as d:
            for body in ("not json", "[]", '[{"text":"x"}]', '[{"text":"x","start":2,"end":1}]', "[1]"):
                path = Path(d) / "w.json"
                path.write_text(body)
                with self.assertRaises(ShabdcapError, msg=body):
                    words.load(path)


class Captions(unittest.TestCase):
    def test_marked_word_becomes_the_main_line(self):
        said = spoken("save big today only")
        said[1].strong = True
        lead, main = captions.split_tiers(said)
        self.assertEqual([w.text for w in lead], ["save"])
        self.assertEqual(main[0].text, "big")

    def test_every_style_stays_inside_the_frame(self):
        limit = 1080 * (1 - 2 * SAFE["side"])
        for name, style in STYLES.items():
            for key in ("lead", "main"):
                spec, font = style[key], fonts.load(style[key]["font"])
                for text in ("hi", "extraordinarily uncharacteristic internationalisation", "W" * 40):
                    lines, size = captions.fit(spoken(text), spec, font, 1080, limit)
                    for line in lines:
                        shown = " ".join(w.text for w in line)
                        shown = shown.upper() if spec.get("caps") else shown
                        self.assertLessEqual(font.width(shown, size), limit + 0.01, (name, key, text))

    def test_phrases_never_overlap(self):
        text = captions.build(spoken("one two three four five six seven eight nine ten"),
                              STYLES["clean"], 1080, 1920)
        spans = sorted({tuple(l.split(",")[1:3]) for l in text.splitlines() if l.startswith("Dialogue")})
        for (_, end), (start, _) in zip(spans, spans[1:]):
            self.assertLessEqual(end, start)

    def test_braces_cannot_break_the_subtitle_file(self):
        text = captions.build([Word("{\\b1}x", 0, 1)], STYLES["clean"], 1080, 1920)
        self.assertNotIn("\\b1", text)

    def test_a_phrase_can_have_its_own_height_and_colour(self):
        said = words.from_json([
            {"text": "Haan", "start": 0, "end": 0.3},
            {"text": "Kya", "start": 0.3, "end": 0.6, "y": 0.6, "color": "#ffc83c"}])
        self.assertEqual(len(words.phrases(said)), 2)
        lines = [l for l in captions.build(said, STYLES["clean"], 1000, 1000, position=0.5).splitlines()
                 if l.startswith("Dialogue: 1")]
        self.assertIn("\\pos(500.0,500.0)", lines[0])
        self.assertIn("\\pos(500.0,600.0)", lines[1])
        self.assertIn("&H3CC8FF&", lines[1])
        self.assertNotIn("&H3CC8FF&", lines[0])
        with tempfile.TemporaryDirectory() as d:
            words.save(said, Path(d) / "w.json")
            again = words.load(Path(d) / "w.json")
            self.assertEqual((again[1].y, again[1].color), (0.6, "FFC83C"))

    def test_a_split_line_keeps_its_height_and_colour(self):
        said = spoken("Haan room bhi saaf hai")
        said[0].y, said[0].color = 0.58, "FFC83C"
        groups = words.phrases(said, 4)
        self.assertGreater(len(groups), 1)
        self.assertEqual({(g[0].y, g[0].color) for g in groups}, {(0.58, "FFC83C")})
        self.assertIsNone(said[-1].y)

    def test_bad_height_or_colour_is_explained(self):
        for extra in ('"y": 700', '"color": "yellow"', '"y": "low"'):
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / "w.json"
                path.write_text('[{"text":"x","start":0,"end":1,%s}]' % extra)
                with self.assertRaises(ShabdcapError, msg=extra):
                    words.load(path)

    def test_shade_adds_one_patch_behind_each_phrase(self):
        said = spoken("One two three. Four five six.")
        plain, shaded = (captions.build(said, STYLES["loud"], 1080, 1920, shade=s) for s in (0, 0.5))
        self.assertNotIn("\\p1", plain)
        self.assertEqual(shaded.count("\\p1"), 2)

    def test_a_small_word_is_never_big_alone(self):
        lead, main = captions.split_tiers(spoken("Station Road se"))
        self.assertEqual([w.text for w in main], ["Road", "se"])

    def test_two_words_stay_together(self):
        self.assertEqual(captions.split_tiers(spoken("Thodi si."))[0], [])

    def test_missing_letters_are_reported(self):
        with self.assertRaises(ShabdcapError):
            captions.build([Word("नमस्ते", 0, 1)], STYLES["loud"], 1080, 1920)
        captions.build([Word("नमस्ते", 0, 1)], STYLES["hindi"], 1080, 1920)


class Fonts(unittest.TestCase):
    def test_download_list_matches_the_styles(self):
        used = {style[k]["font"] for style in STYLES.values() for k in ("lead", "main")}
        self.assertEqual({f.rsplit("/", 1)[1] for f in get_fonts.FILES}, used)


class Grade(unittest.TestCase):
    def test_empty_look_and_zero_strength_change_nothing(self):
        for rgb in ((0, 0, 0), (1, 1, 1), (0.8, 0.5, 0.4), (0.1, 0.6, 0.9)):
            for out in (grade.apply(rgb, {}), grade.apply(rgb, grade.LOOKS["food"], 0)):
                for a, b in zip(rgb, out):
                    self.assertAlmostEqual(a, b, places=6)

    def test_grey_ramp_always_rises(self):
        for name, look in grade.LOOKS.items():
            ramp = [grade._luma(*grade.apply((i / 255,) * 3, look)) for i in range(256)]
            self.assertTrue(all(b > a for a, b in zip(ramp, ramp[1:])), name)

    def test_black_and_white_stay_neutral(self):
        for name, look in grade.LOOKS.items():
            for v in (0, 1):
                out = grade.apply((v, v, v), look)
                self.assertLess(max(out) - min(out), 1e-6, name)

    def test_skin_keeps_its_colour_better_with_protection(self):
        for skin in ((0.87, 0.68, 0.57), (0.62, 0.43, 0.33), (0.36, 0.24, 0.18)):
            def shift(look):
                out, y0 = grade.apply(skin, look), grade._luma(*skin)
                y1 = grade._luma(*out)
                return sum(abs((o - y1) - (s - y0)) for o, s in zip(out, skin))
            self.assertLess(shift(grade.LOOKS["night"]), shift({**grade.LOOKS["night"], "skin": 0}))

    def test_brighten_lifts_shadows_most_and_keeps_order(self):
        lifted = [grade.brighten((i / 50,) * 3, 1)[0] for i in range(51)]
        self.assertEqual(lifted, sorted(lifted))
        self.assertEqual((lifted[0], lifted[50]), (0, 1))
        self.assertGreater(lifted[10] - 0.2, lifted[45] - 0.9)
        self.assertLessEqual(max(grade.brighten((1, 0.1, 0.1), 1)), 1)

    def test_cube_is_complete(self):
        rows = grade.cube(grade.LOOKS["warm"], size=5).splitlines()
        self.assertEqual(len(rows), 2 + 5 ** 3)


class Hdr(unittest.TestCase):
    def test_greys_stay_grey_and_in_order(self):
        for transfer in ("arib-std-b67", "smpte2084"):
            last = -1
            for i in range(101):
                r, g, b = hdr.convert((i / 100,) * 3, transfer)
                self.assertLess(max(r, g, b) - min(r, g, b), 0.002)
                self.assertGreaterEqual(r, last)
                last = r
            self.assertEqual(hdr.convert((0, 0, 0), transfer), (0, 0, 0))
            self.assertGreater(last, 0.99)

    def test_paper_white_is_bright_but_not_clipped(self):
        # 203 nits: 75% HLG and 58% PQ (ITU-R BT.2408).
        for level, transfer in ((0.75, "arib-std-b67"), (0.581, "smpte2084")):
            self.assertTrue(0.85 < hdr.convert((level,) * 3, transfer)[1] < 0.95)

    def test_strong_colours_keep_their_order(self):
        r, g, b = hdr.convert((0.7, 0.2, 0.2), "arib-std-b67")
        self.assertGreater(r, g)
        self.assertGreaterEqual(min(g, b), 0)


if __name__ == "__main__":
    unittest.main()
