"""Colour looks, written as formulas and saved as standard .cube files.

Every look works on normal SDR (Rec.709) video. Grey stays in order from black
to white, so a look can shift the mood but never flip or band the tones.
"""
import colorsys

LOOKS = {
    "clean":   {"about": "A little more contrast and life. Safe on anything.",
                "contrast": 1.10, "saturation": 1.06},
    "warm":    {"about": "Golden and soft. People, homes, cafes.",
                "temperature": 0.050, "contrast": 1.08, "saturation": 1.04,
                "shadows": (0.010, 0.000, -0.012), "highlights": (0.018, 0.006, -0.022)},
    "food":    {"about": "Rich warm colour with deep blacks.",
                "temperature": 0.030, "contrast": 1.18, "saturation": 1.18, "skin": 0.2},
    "night":   {"about": "Cool shadows, natural faces. City and evening scenes.",
                "temperature": -0.030, "contrast": 1.14, "saturation": 0.94,
                "shadows": (-0.020, 0.002, 0.030), "highlights": (0.014, 0.004, -0.012)},
    "faded":   {"about": "Lifted blacks and quiet colour, like an old print.",
                "contrast": 0.94, "saturation": 0.82, "lift": 0.055, "drop": 0.03,
                "shadows": (0.000, 0.006, 0.010), "highlights": (0.014, 0.006, -0.012)},
    "mono":    {"about": "Black and white with firm contrast.",
                "contrast": 1.20, "saturation": 0.0, "skin": 0.0, "strength": 1.0},
}
PIVOT = 0.42
STRENGTH = 0.8   # how much of a look to use unless told otherwise


def _luma(r, g, b):
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _clamp(v):
    return min(1.0, max(0.0, v))


def _contrast(v, amount):
    if v <= PIVOT:
        return PIVOT * (v / PIVOT) ** amount
    return 1 - (1 - PIVOT) * ((1 - v) / (1 - PIVOT)) ** amount


def _skin_weight(r, g, b):
    """1 for typical skin hues, falling to 0. Covers light to deep skin."""
    hue, sat, _ = colorsys.rgb_to_hsv(r, g, b)
    degrees = hue * 360
    near = _clamp(1 - max(0, abs(degrees - 24) - 14) / 14)
    return near * _clamp((sat - 0.08) / 0.12) * _clamp((0.85 - sat) / 0.15)


def apply(rgb, look, strength=1.0):
    r, g, b = source = tuple(_clamp(v) for v in rgb)
    warm = look.get("temperature", 0)
    # Scale by v(1-v) so white balance never tints pure black or white.
    r, g, b = r + 4 * warm * r * (1 - r), g, b - 4 * warm * b * (1 - b)
    r, g, b = (_contrast(_clamp(v), look.get("contrast", 1)) for v in (r, g, b))

    y = _luma(r, g, b)
    dark, light = y * (1 - y) ** 2 * 6.75, y * y * (1 - y) * 6.75
    lows, highs = look.get("shadows", (0, 0, 0)), look.get("highlights", (0, 0, 0))
    r, g, b = (v + dark * s + light * h for v, s, h in zip((r, g, b), lows, highs))

    y, sat = _luma(r, g, b), look.get("saturation", 1)
    chroma = [(v - y) * sat for v in (r, g, b)]
    keep = look.get("skin", 0.5) * _skin_weight(*source)
    if keep:
        original = _luma(*source)
        chroma = [c + ((s - original) - c) * keep for c, s in zip(chroma, source)]
    lift, drop = look.get("lift", 0), look.get("drop", 0)
    graded = (lift + _clamp(y + c) * (1 - lift - drop) for c in chroma)
    return tuple(_clamp(s + (v - s) * strength) for s, v in zip(source, graded))


def brighten(rgb, amount):
    """Lift dark tones, such as a face against the light. Bright tones barely move."""
    gain = 1 + 1.2 * amount * (1 - _luma(*rgb)) ** 3
    top = max(rgb)
    if top * gain > 1:      # keep the hue of strong colours instead of clipping one channel
        gain = max(1, 1 / top)
    return tuple(v * gain for v in rgb)


def cube(look, strength=1.0, size=33, title="Shabdcap", light=0):
    rows = [f'TITLE "{title}"', f"LUT_3D_SIZE {size}"]
    top = size - 1
    for b in range(size):
        for g in range(size):
            for r in range(size):
                out = apply(brighten((r / top, g / top, b / top), light), look, strength)
                rows.append("%.6f %.6f %.6f" % out)
    return "\n".join(rows) + "\n"
