"""Load word timings and group them into phrases."""
import json
import re
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path

from . import ShabdcapError
from .media import run


@dataclass
class Word:
    text: str
    start: float
    end: float
    strong: bool = False
    y: float | None = None       # height for the phrase that starts here, 0 top to 1 bottom
    color: str | None = None     # colour for the phrase that starts here, such as "FFC83C"


def _mark(words):
    """Turn *stars* into emphasis. One pair of stars can cover several words."""
    inside = False
    for i, word in enumerate(words):
        opens = word.text.startswith("*")
        closes = re.search(r"\*\W*$", word.text[1:]) is not None
        if opens and not closes:
            # Only treat it as a longer span if a closing star really follows.
            inside = any(re.search(r"\*\W*$", w.text) for w in words[i + 1:i + 6])
        word.strong = word.strong or opens or closes or inside
        if closes:
            inside = False
        word.text = word.text.replace("*", "")
    return [w for w in words if w.text]


def _share(tokens, start, end):
    """Give each token a part of the time, by length."""
    total, at, made = sum(len(t) + 1 for t in tokens), start, []
    for token in tokens:
        step = (end - start) * (len(token) + 1) / total
        made.append(Word(token, at, at + step))
        at += step
    return made


def _placing(item):
    y, color = item.get("y"), item.get("color")
    if y is not None and not 0 <= float(y) <= 1:
        raise ValueError(f'"y" must be from 0 to 1, not {y}')
    if color is not None:
        color = str(color).lstrip("#").upper()
        if not re.fullmatch(r"[0-9A-F]{6}", color):
            raise ValueError(f'"color" must look like FFC83C, not {item["color"]}')
    return (None if y is None else float(y)), color


def from_json(data):
    """Accept a plain list of words, or Whisper-style output with segments."""
    if isinstance(data, dict):
        if "segments" in data:
            data = [w for seg in data["segments"] for w in seg.get("words", [])]
        else:
            data = data.get("words", [])
    words = []
    for item in data:
        text = item.get("text", item.get("word", ""))
        if text.strip():
            # A correction may turn one word into several, so share its time out.
            made = _share(text.split(), float(item["start"]), float(item["end"]))
            made[0].y, made[0].color = _placing(item)
            words += made
    return _mark(words)


def _seconds(stamp):
    h, m, s = stamp.replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def from_srt(text):
    """SRT only times whole lines, so share each line's time out by word length."""
    words = []
    pattern = r"(\d+:\d+:\d+[,.]\d+)\s*-->\s*(\d+:\d+:\d+[,.]\d+)[^\n]*\n(.*?)(?:\n\s*\n|\Z)"
    for start, end, body in re.findall(pattern, text.replace("\r\n", "\n"), re.S):
        tokens = re.sub(r"<[^>]+>", "", body).split()
        words += _share(tokens, _seconds(start), _seconds(end))
    return _mark(words)


def load(path):
    path = Path(path)
    if not path.exists():
        raise ShabdcapError(f"Word file not found: {path}")
    text = path.read_text(encoding="utf-8-sig")
    try:
        words = from_srt(text) if path.suffix.lower() == ".srt" else from_json(json.loads(text))
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError, ValueError) as error:
        raise ShabdcapError(f"Could not read word timings from {path}: {error}") from error
    if not words:
        raise ShabdcapError(f"No words found in {path}.")
    for w in words:
        if w.end < w.start:
            raise ShabdcapError(f'"{w.text}" ends before it starts ({w.start} to {w.end}).')
    return sorted(words, key=lambda w: w.start)


def save(words, path):
    rows = []
    for w in words:
        row = {"text": f"*{w.text}*" if w.strong else w.text,
               "start": round(w.start, 3), "end": round(w.end, 3)}
        row.update({k: v for k, v in (("y", w.y), ("color", w.color)) if v is not None})
        rows.append(row)
    body = ",\n".join("  " + json.dumps(r, ensure_ascii=False) for r in rows)
    Path(path).write_text(f"[\n{body}\n]\n", encoding="utf-8")


def tidy(words, speech):
    """Repair speech-to-text timing using the places where someone is really talking.

    Speech-to-text often stretches a word across the silence next to it, which
    makes a caption appear seconds early. `speech` is a list of (start, end).
    """
    def overlap(word, part):
        return min(word.end, part[1]) - max(word.start, part[0])

    used = {part for w in words for part in speech if overlap(w, part) > 0}
    for i, word in enumerate(words):
        inside = [part for part in speech if overlap(word, part) > 0]
        if inside:
            start, end = max(inside, key=lambda part: overlap(word, part))
            word.start = max(word.start, start - 0.08)
            word.end = min(word.end, end + 0.08)
            continue
        # Nobody was heard here. If speech close by has no words, they belong to it.
        after = words[i + 1].start if i + 1 < len(words) else float("inf")
        spare = [p for p in speech if p not in used and word.start - 0.7 < p[0] < min(word.end + 0.7, after)]
        if spare:
            used.add(spare[0])
            word.start, word.end = spare[0]
        else:
            # Quiet voices, such as one on a phone, are missed. Just limit the length.
            word.end = min(word.end, word.start + 0.2 + 0.1 * len(word.text))
    for word, following in zip(words, words[1:]):
        word.end = max(word.start + 0.02, min(word.end, following.start))
    return words


def transcribe(video, model="small", language=None):
    try:
        from faster_whisper import WhisperModel
        from faster_whisper.vad import VadOptions, get_speech_timestamps
    except ImportError as error:
        raise ShabdcapError("Speech-to-text needs an extra: pip install faster-whisper") from error
    import numpy
    if not Path(video).exists():
        raise ShabdcapError(f"Video not found: {video}")
    # Read the sound with FFmpeg: the library's own reader breaks with some PyAV versions.
    with tempfile.TemporaryDirectory(prefix="shabdcap-") as folder:
        raw = Path(folder) / "sound.raw"
        run(["ffmpeg", "-v", "error", "-i", str(video), "-map", "0:a:0", "-ac", "1",
             "-ar", "16000", "-f", "f32le", str(raw)])
        sound = numpy.fromfile(raw, dtype=numpy.float32)
    engine = WhisperModel(model, device="cpu", compute_type="int8")
    segments, _ = engine.transcribe(sound, word_timestamps=True, language=language)
    found = [Word(w.word.strip(), float(w.start), float(w.end))
             for s in segments for w in (s.words or []) if w.word.strip()]
    options = VadOptions(threshold=0.35, min_silence_duration_ms=150, speech_pad_ms=30,
                         min_speech_duration_ms=60)
    speech = [(p["start"] / 16000, p["end"] / 16000) for p in get_speech_timestamps(sound, options)]
    return tidy(found, speech)


# Small words that should lead into the next word, not end a phrase.
LEADING = set("""a an the of to in on at for from with and or but is are was my your our his her
their this that so if as by i we you it not no very ka ke ki aur""".split())

JOINING = {"and", "but", "or", "so", "because", "aur", "lekin", "par", "kyunki"}


# Hindi puts these after the word they belong to, so a new line must not start with one.
TRAILING = set("""में से का की के को पर ने तक है हैं हूँ था थी थे भी ही तो
mein se ka ki ke ko ne tak hai hain bhi hi""".split())


def _split_run(run_, max_words):
    """Cut a long run into even phrases, avoiding cuts right after a small word."""
    count = len(run_)
    if count <= max_words:
        return [run_]
    ideal = count / -(-count // max_words)
    best = [(0.0, None)] + [(float("inf"), None)] * count
    for end in range(1, count + 1):
        for start in range(max(0, end - max_words), end):
            cost = best[start][0] + (end - start - ideal) ** 2
            if end < count:
                cost += 4 if run_[end - 1].text.lower().strip(",") in LEADING else 0
                cost -= min(run_[end].start - run_[end - 1].end, 0.5) * 4
                cost -= 6 if run_[end - 1].text[-1] in ",;:" else 0
                cost -= 3 if run_[end].text.lower() in JOINING else 0
                cost += 6 if run_[end - 1].strong and run_[end].strong else 0
                cost += 12 if run_[end].text.lower().strip(",.?!।") in TRAILING else 0
            if cost < best[end][0]:
                best[end] = (cost, start)
    cuts, at = [], count
    while at:
        cuts.append((best[at][1], at))
        at = best[at][1]
    # Every piece keeps the height and colour chosen for the whole line.
    return [[replace(run_[a], y=run_[0].y, color=run_[0].color), *run_[a + 1:b]]
            for a, b in reversed(cuts)]


def phrases(words, max_words=5, max_gap=0.6):
    """Split at pauses, sentence ends and placed words, then break long runs evenly."""
    runs = []
    for word in words:
        previous = runs[-1][-1] if runs else None
        if (previous is None or word.start - previous.end > max_gap
                or word.y is not None or word.color is not None
                or re.search(r"[.!?।…][\"'”’)]*$", previous.text)):
            runs.append([])
        runs[-1].append(word)
    return [group for r in runs for group in _split_run(r, max_words)]
