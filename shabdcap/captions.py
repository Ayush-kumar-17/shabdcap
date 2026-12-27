"""Turn phrases and titles into an animated subtitle (ASS) file."""
from . import ShabdcapError, fonts
from .styles import SAFE
from .words import TRAILING, Word, phrases

FOCUS = 0.30   # seconds for a word to come into focus
HOLD = 1.6     # longest time a finished phrase stays up
CLEAR = 0.14   # fade out


def _time(seconds):
    cs = max(0, round(seconds * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def _bgr(rgb):
    return f"&H{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}&"


def _escape(text):
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def split_tiers(phrase, same=False):
    """Return (lead, main). Marked words win, otherwise the end of the phrase does.

    A style with one size (same=True) keeps the phrase together as one block.
    """
    if same or len(phrase) <= 2:
        return [], phrase
    strong = [i for i, w in enumerate(phrase) if w.strong]
    if strong and strong[0] > 0:
        return phrase[:strong[0]], phrase[strong[0]:]
    if strong:
        return [], phrase
    take = 2 if len(phrase) >= 4 else 1
    # Never leave a small word such as "se" or "hai" alone in big letters.
    while take < len(phrase) - 1 and phrase[-take].text.lower().strip(",.?!।") in TRAILING:
        take += 1
    return phrase[:-take], phrase[-take:]


def _measure(group, spec, font, width, size):
    text = " ".join(w.text for w in group)
    return font.width(text.upper() if spec.get("caps") else text, size, spec.get("tracking", 0) * width)


def fit(words, spec, font, width, limit):
    """Choose one or two lines and a size that keeps every line inside the limit."""
    size = spec["size"] * width

    def measure(group, at):
        return _measure(group, spec, font, width, at)

    lines = [words]
    if measure(words, size) > limit and len(words) > 1:
        cut = min(range(1, len(words)),
                  key=lambda i: max(measure(words[:i], size), measure(words[i:], size)))
        lines = [words[:cut], words[cut:]]
    widest = max(measure(line, size) for line in lines)
    if widest > limit:
        size *= limit / widest
    return lines, size


def _line(words, begin, spec, size, blur, shadow):
    """One subtitle line. Hidden words still take up space, so nothing jumps."""
    parts = []
    for word in words:
        on = max(0, round((word.start - begin) * 1000))
        off = on + round(FOCUS * 1000)
        text = _escape(word.text.upper() if spec.get("caps") else word.text)
        clear = "&H38&" if shadow else "&H00&"
        rest = round(size * 0.13) if shadow else 0
        parts.append(f"{{\\1a&HFF&\\blur{blur + rest}\\t({on},{off},0.6,\\1a{clear}\\blur{rest})}}{text}")
    return " ".join(parts)


def _block(words, begin, end, y, spec, font, style, width, tint):
    lines, size = fit(words, spec, font, width, width * (1 - 2 * SAFE["side"]))
    step = size * 0.86
    events = []
    for number, line in enumerate(lines):
        line_y = y + step * (number + 0.5)
        for layer, shadow in ((0, True), (1, False)):
            color = "&H000000&" if shadow else _bgr(tint or spec["color"])
            head = (f"{{\\an5\\pos({width / 2:.1f},{line_y:.1f})\\fn{font.name}\\fs{size:.1f}"
                    f"\\1c{color}\\fsp{spec.get('tracking', 0) * width:.2f}"
                    f"\\fad(0,{round(CLEAR * 1000)})}}")
            body = _line(line, begin, spec, size, style["blur"], shadow)
            events.append(f"Dialogue: {layer},{_time(begin)},{_time(end)},Base,,0,0,0,,{head}{body}")
    return events, step * len(lines), max(_measure(line, spec, font, width, size) for line in lines)


def _check_glyphs(words, font):
    missing = font.missing("".join(w.text for w in words))
    if missing:
        raise ShabdcapError(f"{font.path.name} cannot draw: {' '.join(missing)}. "
                           "Try --style hindi for Devanagari, or remove those characters.")


def _pair(lead, main, begin, end, top, style, width, font_dir, tint=None):
    events, y, wide = [], top, 0
    for words, key in ((lead, "lead"), (main, "main")):
        if words:
            font = fonts.load(style[key]["font"], font_dir)
            _check_glyphs(words, font)
            made, used, across = _block(words, begin, end, y, style[key], font, style, width, tint)
            events += made
            y += used
            wide = max(wide, across)
    return events, y - top, wide


def _patch(begin, end, top, used, wide, width, shade):
    """A soft dark area behind the text, so it reads on a busy picture."""
    soft = width * 0.045
    left, right = (width - wide) / 2 - soft, (width + wide) / 2 + soft
    up, down = top - soft * 0.3, top + used + soft * 0.3
    box = f"m {left:.0f} {up:.0f} l {right:.0f} {up:.0f} {right:.0f} {down:.0f} {left:.0f} {down:.0f}"
    return (f"Dialogue: 0,{_time(begin)},{_time(end)},Base,,0,0,0,,{{\\an7\\pos(0,0)\\1c&H000000&"
            f"\\1a&H{round(255 * (1 - shade)):02X}&\\blur{soft:.0f}\\fad(160,{round(CLEAR * 1000)})\\p1}}{box}")


def build(words, style, width, height, position=0.74, title=None, kicker=None,
          title_length=2.5, title_position=0.20, font_dir=None, shade=0):
    events = []
    low, high = height * SAFE["top"], height * (1 - SAFE["bottom"])

    def place(lead, main, begin, end, middle, exact=False, tint=None):
        _, used, wide = _pair(lead, main, begin, end, 0, style, width, font_dir)
        # A height chosen by hand is trusted, as long as the text stays on screen.
        first, last = (height * 0.03, height * 0.97) if exact else (low, high)
        top = min(max(middle * height - used / 2, first), last - used)
        if shade:
            events.append(_patch(begin, end, top, used, wide, width, shade))
        events.extend(_pair(lead, main, begin, end, top, style, width, font_dir, tint)[0])

    if title:
        texts, at, made = [(kicker or "").split(), title.split()], 0.1, []
        for tokens in texts:
            made.append([Word(t, at + 0.12 * i, at + 0.12 * i + 0.1) for i, t in enumerate(tokens)])
            at += 0.12 * len(tokens)
        place(made[0], made[1], 0, title_length, title_position)

    groups = phrases(words, style["words"]) if words else []
    for i, group in enumerate(groups):
        begin = max(0, group[0].start - 0.05)
        end = max(group[-1].end, group[-1].start + FOCUS) + HOLD
        if i + 1 < len(groups):
            end = min(end, max(groups[i + 1][0].start - 0.05, begin + 0.1))
        lead, main = split_tiers(group, style["lead"] == style["main"])
        y, tint = group[0].y, group[0].color
        place(lead, main, begin, end, position if y is None else y, y is not None, tint)

    return "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}",
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "YCbCr Matrix: TV.709", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Base,Arial,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,"
        "100,100,0,0,1,0,0,5,0,0,0,1", "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        *events, ""])


def font_files(style, font_dir=None):
    return {fonts.find(style[k]["font"], font_dir) for k in ("lead", "main")}
