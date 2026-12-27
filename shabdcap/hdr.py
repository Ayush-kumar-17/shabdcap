"""Turn phone HDR (HLG or PQ, Rec.2020) into normal Rec.709 video.

White paper in HDR sits at 203 nits (ITU-R BT.2408). That level becomes the
bright end of normal video, and anything brighter is rolled off softly, so skies
keep their colour. The result is a .cube file, which FFmpeg applies quickly.
"""
import math

WHITE = 203     # nits
PEAK = 1000     # nits, brighter light than this becomes plain white
KNEE = 0.6      # where the soft roll-off starts
LUMA = (0.2627, 0.6780, 0.0593)
TO_709 = ((1.6605, -0.5876, -0.0728), (-0.1246, 1.1329, -0.0083), (-0.0182, -0.1006, 1.1187))


def _hlg(v):
    if v <= 0.5:
        return v * v / 3
    return (math.exp((v - 0.55991073) / 0.17883277) + 0.28466892) / 12


def _pq(v):
    p = v ** (1 / 78.84375)
    return 10000 * (max(p - 0.8359375, 0) / (18.8515625 - 18.6875 * p)) ** (1 / 0.1593017578125)


def _roll(v):
    """Leave normal tones alone and ease bright ones towards 1."""
    if v <= KNEE:
        return v
    s, p = (v - KNEE) / (1 - KNEE), (PEAK / WHITE - KNEE) / (1 - KNEE)
    return KNEE + (1 - KNEE) * min(1.0, s * (1 + s / (p * p)) / (1 + s))


def convert(rgb, transfer):
    if transfer == "smpte2084":
        light = [_pq(v) / WHITE for v in rgb]
    else:
        scene = [_hlg(v) for v in rgb]
        y = sum(k * v for k, v in zip(LUMA, scene))
        light = [v * y ** 0.2 * 1000 / WHITE for v in scene]
    # Scale all three channels together, so bright colours do not change hue.
    top = max(light)
    scale = _roll(top) / top if top else 0
    light = [v * scale for v in light]
    out = [sum(k * v for k, v in zip(row, light)) for row in TO_709]
    # Colours normal video cannot show go below zero. Pull them towards grey instead.
    y, low = 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2], min(out)
    if low < 0:
        out = [y + (v - y) * y / (y - low) for v in out]
    return tuple(min(1.0, max(0.0, v)) ** (1 / 2.2) for v in out)


def cube(transfer, size=33):
    top, rows = size - 1, [f"LUT_3D_SIZE {size}"]
    for b in range(size):
        for g in range(size):
            for r in range(size):
                rows.append("%.6f %.6f %.6f" % convert((r / top, g / top, b / top), transfer))
    return "\n".join(rows) + "\n"
