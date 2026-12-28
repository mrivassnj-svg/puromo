"""
theme.py
--------
Colour palette for the Puromo build report: a "Raspberry Pi hack build" look.
Warm workshop paper, PCB-green bands, raspberry-red accents, copper rules.
"""
from reportlab.lib.colors import HexColor, white, black

PAPER   = HexColor("#fbf9f3")   # page
INK     = HexColor("#1d2622")   # body text
MUTED   = HexColor("#5d6b64")
PCB     = HexColor("#0d5c36")   # dark Pi green (bands, table headers)
PCB_DK  = HexColor("#083d24")
PCB_LT  = HexColor("#dfeadb")
TINT    = HexColor("#f0f4ea")   # alternate table rows / cards
BERRY   = HexColor("#c51d4a")   # raspberry accent
BERRY_LT = HexColor("#fdecef")
PIGREEN = HexColor("#6fa820")
COPPER  = HexColor("#b87333")
GOLD    = HexColor("#c8a820")
SILVER  = HexColor("#b4b4ba")
RULE    = HexColor("#cfd8c8")
TERM_BG = HexColor("#141d18")   # terminal box
TERM_FG = HexColor("#b9f3c8")
OK      = HexColor("#2f9e44")
WHITE   = white
BLACK   = black

# Pin colours on the 40-pin header diagram
PIN_3V3 = HexColor("#e03131")
PIN_5V  = HexColor("#f08c00")
PIN_GND = HexColor("#1d1d1d")
PIN_FREE = HexColor("#d9e0d3")

# ── Fonts ─────────────────────────────────────────────────────────
# ReportLab ships the Bitstream Vera TTFs, so every machine gets the same
# glyphs (≤ ≥ Ω √ − …) instead of whatever the PDF viewer substitutes.
SANS, BOLD, ITALIC, MONO = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Courier"
try:
    import os
    import reportlab
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    _fd = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
    for _n, _f in (("Vera", "Vera.ttf"), ("VeraBd", "VeraBd.ttf"), ("VeraIt", "VeraIt.ttf")):
        pdfmetrics.registerFont(TTFont(_n, os.path.join(_fd, _f)))
    SANS, BOLD, ITALIC = "Vera", "VeraBd", "VeraIt"
except Exception:        # fall back to the built-in base-14 fonts
    pass

_GLYPH_FIX = {"→": "->", "←": "<-", "✓": "yes", "⚠": "", "□": "", "☐": "", "✗": "no", "≈": "~"}


def clean(text):
    """Replace the few characters neither Vera nor Courier can draw."""
    s = str(text)
    for a, b in _GLYPH_FIX.items():
        s = s.replace(a, b)
    return s
