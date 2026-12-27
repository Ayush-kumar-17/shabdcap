"""Type styles. Sizes are fractions of the frame width, so any resolution works.

Each style is a pair: "lead" sets up the phrase, "main" carries the point.
"""
STYLES = {
    "editorial": {
        "about": "Small clean line, large serif italic. Calm, premium, fashion and food.",
        "lead": {"font": "Poppins-Medium.ttf", "size": 0.076, "color": "FFFFFF"},
        "main": {"font": "InstrumentSerif-Italic.ttf", "size": 0.165, "color": "FFFFFF"},
        "blur": 14, "words": 5,
    },
    "loud": {
        "about": "Heavy condensed capitals with a colour on key words. Hooks and offers.",
        "lead": {"font": "Anton-Regular.ttf", "size": 0.095, "color": "FFFFFF", "caps": True},
        "main": {"font": "Anton-Regular.ttf", "size": 0.185, "color": "FFD400", "caps": True},
        "blur": 6, "words": 4,
    },
    "clean": {
        "about": "One size, easy to read. Tutorials, product demos and interviews.",
        "lead": {"font": "Poppins-SemiBold.ttf", "size": 0.092, "color": "FFFFFF"},
        "main": {"font": "Poppins-SemiBold.ttf", "size": 0.092, "color": "FFFFFF"},
        "blur": 8, "words": 5,
    },
    "hindi": {
        "about": "Devanagari and English together. Hindi and Hinglish reels.",
        "lead": {"font": "Mukta-Medium.ttf", "size": 0.085, "color": "FFFFFF"},
        "main": {"font": "Mukta-ExtraBold.ttf", "size": 0.150, "color": "FFFFFF"},
        "blur": 10, "words": 5,
    },
}

# Space that app buttons and text usually cover, as fractions of the frame.
# These are cautious estimates, not official figures from any app.
SAFE = {"top": 0.12, "bottom": 0.20, "side": 0.09}
