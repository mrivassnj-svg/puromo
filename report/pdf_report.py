"""
pdf_report.py
-------------
Build guide (PDF) for a handheld Raspberry Pi device, in a "Pi hack build" look:
workshop-paper pages, PCB-green bands, raspberry accents, real renders and
dimensioned diagrams drawn from the design data.

Sections:
  1. Meet your board        - dimensioned top view, spec table, shopping list
  2. Physical design        - exploded stack diagram, shell geometry
  3. Display mathematics    - PPI, pixel pitch, lid cutout
  4. Pinout reference       - 40-pin header map with this design's signals
  5. Wiring & wire colours  - colour code, wiring rules
  6. Firmware               - SPI enable commands, boot sequence, scheduler
  7. Assembly guide         - BOM, filament, numbered steps
  8. 3D print settings
  9. Safety checklist
 10. Notes & sign-off

`images` (optional) maps "hero" / "closed" / "exploded" to PNG renders made by
blender_gen/blender_report_images.py; without them the vector diagrams are used.
"""

import os
from datetime import datetime
from typing import Optional
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor, Color
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    KeepTogether, CondPageBreak, Image,
)
from reportlab.platypus.flowables import Flowable

from report import theme as T
from report.report_figures import BoardDrawing, StackDiagram, PinoutDiagram

PAGE_W, PAGE_H = A4
MARGIN = 18 * mm
INNER_W = PAGE_W - 2 * MARGIN


def esc(text):
    """Escape data-derived text for use inside a Paragraph."""
    return escape(T.clean(text))


def _styles():
    return {
        "kicker": ParagraphStyle("kicker", fontName=T.BOLD, fontSize=8.5, leading=11,
                                 textColor=T.GOLD, spaceAfter=3 * mm),
        "cover_title": ParagraphStyle("cover_title", fontName=T.BOLD, fontSize=30, leading=35,
                                      textColor=T.WHITE, spaceAfter=2 * mm),
        "cover_sub": ParagraphStyle("cover_sub", fontName=T.SANS, fontSize=13, leading=17,
                                    textColor=T.PCB_LT, spaceAfter=4 * mm),
        "h2": ParagraphStyle("h2", fontName=T.BOLD, fontSize=11.5, leading=15, textColor=T.PCB,
                             spaceBefore=5 * mm, spaceAfter=2 * mm),
        "h3": ParagraphStyle("h3", fontName=T.BOLD, fontSize=9.5, leading=13, textColor=T.INK,
                             spaceBefore=2 * mm, spaceAfter=0.5 * mm, keepWithNext=1),
        "body": ParagraphStyle("body", fontName=T.SANS, fontSize=9, leading=13.5,
                               textColor=T.INK, spaceAfter=2 * mm),
        "note": ParagraphStyle("note", fontName=T.ITALIC, fontSize=8, leading=11.5,
                               textColor=T.MUTED, spaceAfter=1 * mm),
        "caption": ParagraphStyle("caption", fontName=T.ITALIC, fontSize=7.5, leading=10.5,
                                  textColor=T.MUTED, alignment=TA_CENTER, spaceBefore=1 * mm,
                                  spaceAfter=3 * mm),
        "cell": ParagraphStyle("cell", fontName=T.SANS, fontSize=8, leading=10.5, textColor=T.INK),
        "cell_b": ParagraphStyle("cell_b", fontName=T.BOLD, fontSize=8, leading=10.5, textColor=T.INK),
        "th": ParagraphStyle("th", fontName=T.BOLD, fontSize=8, leading=10.5, textColor=T.WHITE),
        "mono": ParagraphStyle("mono", fontName=T.MONO, fontSize=7.5, leading=10.5, textColor=T.INK),
        "callout": ParagraphStyle("callout", fontName=T.SANS, fontSize=8.5, leading=12.5, textColor=T.INK),
        "callout_t": ParagraphStyle("callout_t", fontName=T.BOLD, fontSize=8, leading=11, spaceAfter=1 * mm),
        "step_t": ParagraphStyle("step_t", fontName=T.BOLD, fontSize=10, leading=13, textColor=T.PCB),
        "step": ParagraphStyle("step", fontName=T.SANS, fontSize=8.8, leading=13, textColor=T.INK),
    }


# ═══════════════════════════════════════════════════════════════
#  Page furniture
# ═══════════════════════════════════════════════════════════════
def _vias(c, x0, x1, y, step, r):
    c.setFillColor(T.COPPER)
    x = x0
    while x < x1:
        c.circle(x, y, r, fill=1, stroke=0)
        x += step


def _page_decor(canvas, doc):
    """Body pages: paper, PCB-green header band with copper rule and vias, page chip."""
    canvas.saveState()
    canvas.setFillColor(T.PAPER)
    canvas.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    canvas.setFillColor(T.PCB)
    canvas.rect(0, PAGE_H - 9 * mm, PAGE_W, 9 * mm, fill=1, stroke=0)
    canvas.setFillColor(T.COPPER)
    canvas.rect(0, PAGE_H - 10 * mm, PAGE_W, 1 * mm, fill=1, stroke=0)
    _vias(canvas, MARGIN, PAGE_W - MARGIN + 1, PAGE_H - 4.5 * mm, 9 * mm, 0.55 * mm)
    canvas.setFillColor(T.PCB)
    canvas.rect(MARGIN - 1 * mm, PAGE_H - 7.2 * mm, 62 * mm, 5.4 * mm, fill=1, stroke=0)
    canvas.setFillColor(T.WHITE)
    canvas.setFont(T.BOLD, 7.5)
    canvas.drawString(MARGIN, PAGE_H - 5.8 * mm, "PUROMO  /  RASPBERRY PI BUILD GUIDE")
    model = getattr(doc, "_model_name", "Handheld Device")
    canvas.setFillColor(T.PCB)
    w = stringWidth(model, T.BOLD, 7.5) + 4 * mm
    canvas.rect(PAGE_W - MARGIN - w + 1 * mm, PAGE_H - 7.2 * mm, w, 5.4 * mm, fill=1, stroke=0)
    canvas.setFillColor(T.PCB_LT)
    canvas.drawRightString(PAGE_W - MARGIN, PAGE_H - 5.8 * mm, model)
    # footer
    canvas.setStrokeColor(T.RULE)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN, 12 * mm, PAGE_W - MARGIN, 12 * mm)
    canvas.setFillColor(T.MUTED)
    canvas.setFont(T.SANS, 7)
    canvas.drawString(MARGIN, 7.5 * mm,
                      f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} by Puromo "
                      "(github.com/mrivassnj-svg/puromo)")
    cx, cy = PAGE_W - MARGIN - 3.5 * mm, 8.6 * mm
    canvas.setFillColor(T.BERRY)
    canvas.circle(cx, cy, 3.6 * mm, fill=1, stroke=0)
    canvas.setFillColor(T.WHITE)
    canvas.setFont(T.BOLD, 8)
    canvas.drawCentredString(cx, cy - 2.8, str(doc.page))
    canvas.restoreState()


def _traces(c, x0, y0, w, h):
    """A bundle of 45-degree PCB traces ending in copper pads, like an SPI bus."""
    c.setStrokeColor(HexColor("#1c8a57"))
    c.setLineWidth(1.1)
    n = 8
    for i in range(n):
        y = y0 + h * 0.10 + i * 2.6 * mm
        xb = x0 + w * (0.46 + 0.035 * i)
        dy = 5 * mm + (n - i) * 1.6 * mm
        p = c.beginPath()
        p.moveTo(x0, y)
        p.lineTo(xb, y)
        p.lineTo(xb + dy, y + dy)
        xe = x0 + w - 12 * mm - (n - i) * 1.2 * mm
        p.lineTo(xe, y + dy)
        c.drawPath(p, fill=0, stroke=1)
        c.setFillColor(T.COPPER)
        c.circle(xe, y + dy, 1.5 * mm, fill=1, stroke=0)
        c.setFillColor(T.PCB)
        c.circle(xe, y + dy, 0.6 * mm, fill=1, stroke=0)
        c.setFillColor(T.COPPER)
        c.circle(x0 + 3 * mm, y, 1.2 * mm, fill=1, stroke=0)
        c.setFillColor(T.PCB)
        c.circle(x0 + 3 * mm, y, 0.5 * mm, fill=1, stroke=0)


BAND_H = 108 * mm


def _cover_decor(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(T.PAPER)
    canvas.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    canvas.setFillColor(T.PCB)
    canvas.rect(0, PAGE_H - BAND_H, PAGE_W, BAND_H, fill=1, stroke=0)
    _traces(canvas, 0, PAGE_H - BAND_H, PAGE_W, BAND_H)
    canvas.setFillColor(T.COPPER)
    canvas.rect(0, PAGE_H - BAND_H - 1.6 * mm, PAGE_W, 1.6 * mm, fill=1, stroke=0)
    _vias(canvas, 6 * mm, PAGE_W, PAGE_H - BAND_H - 4.2 * mm, 12 * mm, 0.6 * mm)
    # footer
    canvas.setFillColor(T.MUTED)
    canvas.setFont(T.SANS, 7)
    canvas.drawString(MARGIN, 8 * mm,
                      f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} by Puromo "
                      "(github.com/mrivassnj-svg/puromo)")
    canvas.setFillColor(T.BERRY)
    canvas.circle(PAGE_W - MARGIN - 3 * mm, 9 * mm, 3 * mm, fill=1, stroke=0)
    canvas.restoreState()


# ═══════════════════════════════════════════════════════════════
#  Flowables
# ═══════════════════════════════════════════════════════════════
class SectionHead(Flowable):
    """Numbered section title: raspberry chip, big heading, copper rule."""

    def __init__(self, num, title, width=INNER_W):
        super().__init__()
        self.num, self.title, self.width, self.height = num, title, width, 14 * mm
        self.keepWithNext = 1

    def wrap(self, aw, ah):
        return self.width, self.height

    def draw(self):
        c = self.canv
        c.setFillColor(T.BERRY)
        c.roundRect(0, 3.2 * mm, 9 * mm, 8 * mm, 1.6 * mm, fill=1, stroke=0)
        c.setFillColor(T.WHITE)
        c.setFont(T.BOLD, 10 if len(str(self.num)) < 2 else 8.5)
        c.drawCentredString(4.5 * mm, 5.5 * mm, str(self.num))
        c.setFillColor(T.INK)
        c.setFont(T.BOLD, 16)
        c.drawString(12 * mm, 5.2 * mm, T.clean(self.title))
        c.setStrokeColor(T.COPPER)
        c.setLineWidth(1.2)
        c.line(0, 1.2 * mm, self.width, 1.2 * mm)
        c.setFillColor(T.COPPER)
        c.circle(self.width, 1.2 * mm, 1.1 * mm, fill=1, stroke=0)


class Chip(Flowable):
    """Round numbered badge for assembly steps."""

    def __init__(self, n, d=8 * mm, fill=None):
        super().__init__()
        self.n, self.d, self.fill = n, d, fill or T.BERRY
        self.width = self.height = d

    def wrap(self, aw, ah):
        return self.d, self.d

    def draw(self):
        c = self.canv
        c.setFillColor(self.fill)
        c.circle(self.d / 2, self.d / 2, self.d / 2, fill=1, stroke=0)
        c.setFillColor(T.WHITE)
        c.setFont(T.BOLD, 9)
        c.drawCentredString(self.d / 2, self.d / 2 - 3.2, str(self.n))


class CheckBox(Flowable):
    def __init__(self, critical=False, d=3.6 * mm):
        super().__init__()
        self.critical, self.d = critical, d
        self.width = self.height = d

    def wrap(self, aw, ah):
        return self.d, self.d

    def draw(self):
        c = self.canv
        c.setStrokeColor(T.BERRY if self.critical else T.PCB)
        c.setLineWidth(1.1)
        c.setFillColor(T.WHITE)
        c.roundRect(0, 0, self.d, self.d, 0.6 * mm, fill=1, stroke=1)


class Terminal(Flowable):
    """Dark terminal window with a prompt per command; `# ...` is drawn as a muted comment."""

    LINE = 4.6 * mm

    def __init__(self, lines, width=INNER_W):
        super().__init__()
        self.lines, self.width = lines, width
        self.height = 6.5 * mm + len(lines) * self.LINE + 2.5 * mm

    def wrap(self, aw, ah):
        return self.width, self.height

    def draw(self):
        c = self.canv
        c.setFillColor(T.TERM_BG)
        c.roundRect(0, 0, self.width, self.height, 2 * mm, fill=1, stroke=0)
        for i, col in enumerate(("#ff5f56", "#ffbd2e", "#27c93f")):
            c.setFillColor(HexColor(col))
            c.circle(4 * mm + i * 4.4 * mm, self.height - 3.6 * mm, 1.2 * mm, fill=1, stroke=0)
        y = self.height - 6.5 * mm - self.LINE * 0.75
        for ln in self.lines:
            cmd, _, com = T.clean(ln).partition("#")
            x = 5 * mm
            com_x = 78 * mm
            if cmd.strip():
                c.setFillColor(T.PIGREEN)
                c.setFont(T.MONO + "-Bold", 8.5)
                c.drawString(x, y, "$")
                c.setFillColor(T.TERM_FG)
                c.setFont(T.MONO, 8.5)
                c.drawString(x + 4 * mm, y, cmd.strip())
                x = max(com_x, x + 4 * mm + stringWidth(cmd.strip(), T.MONO, 8.5) + 3 * mm)
            if com.strip():
                c.setFillColor(HexColor("#6f8f7c"))
                c.setFont(T.MONO, 8)
                c.drawString(x, y, "# " + com.strip())
            y -= self.LINE


# ═══════════════════════════════════════════════════════════════
#  Main PDF Generator
# ═══════════════════════════════════════════════════════════════
class PDFReportGenerator:

    def __init__(self,
                 device_name: str,
                 spec: dict,
                 geom: dict,
                 pinout: dict,
                 firmware_arch: dict,
                 assembly_specs: dict,
                 output_path: str,
                 images: Optional[dict] = None):
        self.device_name = device_name
        self.spec = spec
        self.geom = geom
        self.pinout = pinout
        self.fw = firmware_arch
        self.asm = assembly_specs
        self.output_path = output_path
        self.images = {k: v for k, v in (images or {}).items() if v and os.path.isfile(v)}
        self.st = _styles()
        self.has_socket = bool(spec.get("gpio_cols", 20))

    # ── small helpers ────────────────────────────────────────────
    def _h2(self, text):
        """Sub-heading that never sits alone at the bottom of a page (the table after it may still split)."""
        return [CondPageBreak(45 * mm), Paragraph(esc(text), self.st["h2"])]

    def _p(self, text, style="cell"):
        return Paragraph(esc(text), self.st[style])

    def _table(self, rows, widths, bold_first_col=False, fills=None, align_center_cols=()):
        """Header-first table; every cell is a wrapping Paragraph (nothing is truncated)."""
        st = self.st
        data = []
        for r, row in enumerate(rows):
            out = []
            for ci, v in enumerate(row):
                if isinstance(v, Flowable):
                    out.append(v)
                elif r == 0:
                    out.append(self._p(v, "th"))
                else:
                    out.append(self._p(v, "cell_b" if bold_first_col and ci == 0 else "cell"))
            data.append(out)
        t = Table(data, colWidths=widths, repeatRows=1)
        cmds = [
            ("BACKGROUND", (0, 0), (-1, 0), T.PCB),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [T.PAPER, T.TINT]),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, T.RULE),
            ("BOX", (0, 0), (-1, -1), 0.6, T.RULE),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 3.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]
        for ci in align_center_cols:
            cmds.append(("ALIGN", (ci, 0), (ci, -1), "CENTER"))
        for (col, row), colour in (fills or {}).items():
            cmds.append(("BACKGROUND", (col, row), (col, row), colour))
        t.setStyle(TableStyle(cmds))
        return t

    def _callout(self, kind, title, lines):
        accent, tint = {
            "heads": (T.BERRY, T.BERRY_LT),
            "need": (T.PIGREEN, T.PCB_LT),
            "tip": (T.COPPER, HexColor("#f7ede2")),
        }[kind]
        st = self.st
        title_style = ParagraphStyle("ct", parent=st["callout_t"], textColor=accent)
        body = [Paragraph(T.clean(title).upper(), title_style)]
        body += [Paragraph(l, st["callout"]) for l in lines]
        t = Table([["", body]], colWidths=[2.4 * mm, INNER_W - 2.4 * mm])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, 0), accent),
            ("BACKGROUND", (1, 0), (1, 0), tint),
            ("LEFTPADDING", (1, 0), (1, 0), 9),
            ("RIGHTPADDING", (1, 0), (1, 0), 9),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (0, 0), 0),
            ("RIGHTPADDING", (0, 0), (0, 0), 0),
        ]))
        return KeepTogether([t, Spacer(1, 3 * mm)])

    def _image(self, key, width, max_h):
        """Render PNG placed on the figure card; the alpha is flattened onto the card colour here
        because ReportLab would otherwise flatten it onto white and leave a visible box."""
        path = self.images.get(key)
        if not path:
            return None
        import io
        from PIL import Image as PILImage
        im = PILImage.open(path).convert("RGBA")
        im.putalpha(im.getchannel("A").point(lambda v: 0 if v < 4 else v))   # drop near-invisible haze
        bg = PILImage.new("RGBA", im.size, T.TINT.hexval().replace("0x", "#"))
        bg.alpha_composite(im)
        buf = io.BytesIO()
        bg.convert("RGB").save(buf, "PNG")
        buf.seek(0)
        iw, ih = im.size
        w = width
        h = w * ih / iw
        if h > max_h:
            h, w = max_h, max_h * iw / ih
        return Image(buf, width=w, height=h)

    def _photo_card(self, flowable, caption):
        """Figure on a tinted card with a caption underneath."""
        t = Table([[flowable]], colWidths=[INNER_W])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), T.TINT),
            ("BOX", (0, 0), (-1, -1), 0.6, T.RULE),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        return KeepTogether([t, Paragraph(esc(caption), self.st["caption"])])

    # ── build ────────────────────────────────────────────────────
    def generate(self) -> str:
        doc = SimpleDocTemplate(
            self.output_path,
            pagesize=A4,
            leftMargin=MARGIN, rightMargin=MARGIN,
            topMargin=19 * mm, bottomMargin=17 * mm,
            title=f"{self.device_name} - Build Guide",
            author="Puromo",
        )
        doc._model_name = self.spec.get("model") or self.device_name

        story = []
        story += self._cover()
        story += self._toc()
        story += self._section_architecture()
        story += self._section_physical()
        story += self._section_display_math()
        story += self._section_pinout()
        story += self._section_wiring()
        story += self._section_firmware()
        story += self._section_assembly()
        story += self._section_print_settings()
        story += self._section_safety()
        story += self._section_signature()

        doc.build(story, onFirstPage=_cover_decor, onLaterPages=_page_decor)
        return self.output_path

    # ── Cover ────────────────────────────────────────────────────
    def _chips(self, items, on_dark=False):
        """Row of small rounded 'spec chips' (label over value)."""
        st = self.st
        lab = ParagraphStyle("chl", fontName=T.SANS, fontSize=6.5, leading=8,
                             textColor=T.PCB_LT if on_dark else T.MUTED)
        val = ParagraphStyle("chv", fontName=T.BOLD, fontSize=10, leading=12.5,
                             textColor=T.WHITE if on_dark else T.INK)
        cells = [[[Paragraph(esc(l).upper(), lab), Paragraph(esc(v), val)] for l, v in items]]
        n = len(items)
        t = Table(cells, colWidths=[INNER_W / n] * n)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), T.PCB_DK if on_dark else T.TINT),
            ("LINEAFTER", (0, 0), (-2, -1), 0.6, T.PCB if on_dark else T.RULE),
            ("BOX", (0, 0), (-1, -1), 0.6, T.PCB if on_dark else T.RULE),
            ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        return t

    def _cover(self):
        st = self.st
        s, g = self.spec, self.geom
        model = s.get("model", "-")
        vendor = (s.get("vendor") or "-").title()
        rw, rh = s.get("resolution_w", 0), s.get("resolution_h", 0)
        title_style = st["cover_title"]
        if len(self.device_name) > 24:
            title_style = ParagraphStyle("ct2", parent=title_style, fontSize=22, leading=27)

        hero = self._image("hero", INNER_W - 12 * mm, 100 * mm)
        if hero is not None:
            fig, cap = hero, "Rendered from your design - what you are about to build"
        else:
            fig = BoardDrawing(s, g, INNER_W - 12 * mm, max_h=92 * mm)
            cap = "Top view of the board, drawn to scale from the design data"

        return [
            Spacer(1, 14 * mm),
            Paragraph("RASPBERRY PI HANDHELD  /  BUILD GUIDE", st["kicker"]),
            Paragraph(esc(self.device_name), title_style),
            Paragraph(esc(model if vendor.lower() in model.lower() else f"{model}  -  {vendor}"), st["cover_sub"]),
            Spacer(1, 6 * mm),
            self._chips([
                ("Display", f"{rw} x {rh} px"),
                ("Controller", s.get("controller_ic", "-")),
                ("Bus", s.get("interface", "-")),
                ("Host", "Plug-on HAT" if self.has_socket else "8-wire cable"),
            ], on_dark=True),
            Spacer(1, BAND_H - 19 * mm - 62 * mm + 14 * mm),
            self._photo_card(fig, cap),
            self._chips([
                ("Shell", f"{g.get('shell_width_mm', 0):g} x {g.get('shell_height_mm', 0):g} x "
                          f"{g.get('shell_depth_mm', 0):g} mm"),
                ("Pixel density", f"{g.get('ppi', '-')} PPI"),
                ("Date", datetime.now().strftime("%d %b %Y")),
            ]),
        ]

    # ── Table of contents ────────────────────────────────────────
    def _toc(self):
        st = self.st
        sections = [
            ("1", "Meet your board", "dimensions, spec sheet, shopping list"),
            ("2", "Physical design", "stack diagram and shell geometry"),
            ("3", "Display mathematics", "PPI, pixel pitch, lid cutout"),
            ("4", "Pinout reference", "which header pin does what"),
            ("5", "Wiring and wire colours", "colour code and golden rules"),
            ("6", "Firmware", "enable SPI, boot order, scheduler"),
            ("7", "Assembly guide", "parts list and step by step"),
            ("8", "3D print settings", "per-part slicer settings"),
            ("9", "Safety checklist", "before you power on"),
            ("10", "Notes and sign-off", "revision block"),
        ]
        num = ParagraphStyle("tn", parent=st["cell_b"], textColor=T.BERRY, fontSize=9)
        rows = [[Paragraph(n, num), Paragraph(f"<b>{esc(t)}</b>", st["cell"]),
                 Paragraph(esc(d), st["note"])] for n, t, d in sections]
        half = (len(rows) + 1) // 2
        left, right = rows[:half], rows[half:]
        while len(right) < len(left):
            right.append(["", "", ""])
        data = [l + r for l, r in zip(left, right)]
        cw = [8 * mm, 36 * mm, INNER_W / 2 - 44 * mm]
        t = Table(data, colWidths=cw + cw)
        t.setStyle(TableStyle([
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, T.RULE),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (3, 0), (3, -1), 10),
        ]))
        from reportlab.platypus import PageBreak
        return [PageBreak(), SectionHead("*", "In this guide"), Spacer(1, 2 * mm), t, Spacer(1, 6 * mm)]

    # ── 1. Architecture ──────────────────────────────────────────
    def _section_architecture(self):
        st = self.st
        s, g = self.spec, self.geom
        boards = ", ".join(s.get("compatible_boards", []) or ["-"])
        if self.has_socket:
            host = (f"{s.get('gpio_rows', 2)}x{s.get('gpio_cols', 20)} socket "
                    f"({s.get('gpio_rows', 2) * s.get('gpio_cols', 20)} pins), pitch "
                    f"{s.get('gpio_header_pitch_mm', 2.54)} mm, "
                    f"{str(s.get('gpio_header_variant', 'standard_11mm')).replace('_', ' ')}")
            gap = f"{s.get('gpio_header_mated_gap_mm', 11.5)} mm"
            intro = (
                f"The <b>{esc(self.device_name)}</b> is built around the <b>{esc(s.get('model', '-'))}</b> "
                f"({esc((s.get('vendor') or '-').title())}), a {esc(s.get('interface', 'SPI'))} display / input "
                f"HAT driven by the <b>{esc(s.get('controller_ic', 'ST7789'))}</b>. It plugs straight onto the "
                f"Pi's 40-pin header, which leaves a {gap} gap between the two boards. "
                f"The printed shell measures <b>{g.get('shell_width_mm', 0):g} x {g.get('shell_height_mm', 0):g} x "
                f"{g.get('shell_depth_mm', 0):g} mm</b> and keeps 1.5 mm of air above the tallest part.")
        else:
            host = "8-pin cable header (no 40-pin socket) - wired to the Pi with jumper wires"
            gap = "n/a - module is cabled, not stacked"
            intro = (
                f"The <b>{esc(self.device_name)}</b> is built around the <b>{esc(s.get('model', '-'))}</b> "
                f"({esc((s.get('vendor') or '-').title())}), a {esc(s.get('interface', 'SPI'))} display "
                f"module driven by the <b>{esc(s.get('controller_ic', 'ST7789'))}</b>. It has no 40-pin socket: "
                f"eight wires run from its header to the Pi (section 4). "
                f"The printed shell measures <b>{g.get('shell_width_mm', 0):g} x {g.get('shell_height_mm', 0):g} x "
                f"{g.get('shell_depth_mm', 0):g} mm</b> and keeps 1.5 mm of air above the tallest part.")

        rows = [
            ["Field", "Value"],
            ["Device name", self.device_name],
            ["Board", s.get("model", "-")],
            ["Vendor", (s.get("vendor") or "-").title()],
            ["Controller IC", s.get("controller_ic", "-")],
            ["Bus", s.get("interface", "-")],
            ["Logic voltage", f"{s.get('voltage_v', 3.3)} V"],
            ["Works with", boards],
            ["Connection to the Pi", host],
            ["Stack gap", gap],
            ["Board size", f"{s.get('board_width_mm', 0)} x {s.get('board_height_mm', 0)} x "
                           f"{s.get('board_thickness_mm', 1.6)} mm"],
            ["Tallest part", f"{s.get('tallest_component_mm', 0)} mm  ({s.get('tallest_component_label', '-')})"],
        ]

        need = []
        need.append(f"A Raspberry Pi: {esc(boards)}")
        need.append(f"The {esc(s.get('model', 'display board'))}"
                    + ("" if self.has_socket else " plus 8 jumper wires (or its 8-pin cable) to the Pi"))
        for key, d in (self.asm.get("bom_hardware", {}).get("fasteners", {}) or {}).items():
            need.append(f"{d.get('qty', '?')} x {esc(key.replace('_', ' '))} - {esc(d.get('purpose', ''))}")
        fil = self.asm.get("bom_filament", {})
        need.append(f"A 3D printer and about {fil.get('estimated_mass_g', '?')} g of "
                    f"{esc(fil.get('recommended_material', 'PETG'))}")
        need.append("A micro-SD card with Raspberry Pi OS, and a 5 V power supply")

        figure = BoardDrawing(s, g, INNER_W - 12 * mm, max_h=80 * mm)
        cap = ("Top view to scale. Dashed outline: the 40-pin socket on the underside."
               if self.has_socket else
               "Top view to scale. Small rings: the module's 8 through-hole header pads.")
        return [
            SectionHead(1, "Meet your board"),
            Paragraph(intro, st["body"]),
            self._photo_card(figure, cap),
            self._table(rows, [42 * mm, INNER_W - 42 * mm], bold_first_col=True),
            Spacer(1, 4 * mm),
            self._callout("need", "You'll need", [f"-  {n}" for n in need]),
            self._callout("heads", "Heads up", [
                "Every signal on this board is <b>3.3 V</b>. Feeding 5 V into a GPIO pin can "
                "permanently damage the Pi."]),
        ]

    # ── 2. Physical Design ───────────────────────────────────────
    def _section_physical(self):
        st = self.st
        g = self.geom
        notes = g.get("assembly_notes", [])
        rows = [
            ["Dimension", "Value", "Formula"],
            ["Shell width", f"{g.get('shell_width_mm', 0)} mm", "board_w + 2 x clearance + 2 x wall"],
            ["Shell height", f"{g.get('shell_height_mm', 0)} mm", "board_h + 2 x clearance + 2 x wall"],
            ["Shell depth", f"{g.get('shell_depth_mm', 0)} mm", "floor + standoff + Pi PCB + gap + HAT + lid"],
            ["Corner radius", f"{g.get('corner_radius', 3)} mm", "constant"],
            ["Wall thickness", "2.0 mm", "constant"],
            ["Floor thickness", "2.5 mm", "constant"],
            ["Lid thickness", "1.8 mm", "constant"],
            ["Standoff height", "3.0 mm", "constant"],
            ["PCB offset X", f"{g.get('pcb_offset_x', 0)} mm", "wall + clearance"],
            ["PCB offset Y", f"{g.get('pcb_offset_y', 0)} mm", "wall + clearance"],
            ["PCB Z (from floor)", f"{g.get('pcb_z_from_floor', 0)} mm", "floor + standoff"],
            ["Mounting bosses", f"{len(g.get('mounting_bosses', []))} x 5.0 mm OD / 2.9 mm ID",
             "corners, 3.5 mm inset"],
            ["Snap-fit tabs", f"{len(g.get('snap_fit_positions', []))}", "perimeter midpoints"],
            ["Structural ribs", f"{len(g.get('ribs', []))}", "max 20 mm spacing"],
        ]
        stack = StackDiagram(self.spec, g, INNER_W - 12 * mm, height=98 * mm)
        out = [
            CondPageBreak(110 * mm),
            SectionHead(2, "Physical design"),
            Paragraph("Everything stacks on four brass standoffs inside a two-part printed shell. "
                      "The table gives every shell dimension and the stack-up diagram after it pulls each layer "
                      "apart so you can see its real thickness.",
                      st["body"]),
        ]
        closed = self._image("closed", INNER_W - 12 * mm, 75 * mm)
        if closed is not None:
            out.append(self._photo_card(closed, "The printed shell, closed (render of the generated model)"))
        out.append(self._table(rows, [40 * mm, 52 * mm, INNER_W - 92 * mm], bold_first_col=True))
        out += self._h2("Stack-up")
        out.append(self._photo_card(stack, "Exploded side view - thicknesses are from the geometry engine"))
        if notes:
            out += self._h2("Design notes")
            out += [Paragraph("-  " + esc(n), st["body"]) for n in notes]
        return out

    # ── 3. Display Mathematics ───────────────────────────────────
    def _section_display_math(self):
        st = self.st
        s, g = self.spec, self.geom
        rw, rh = s.get("resolution_w", 240), s.get("resolution_h", 240)
        dw, dh = s.get("display_width_mm", 0), s.get("display_height_mm", 0)
        dia = s.get("display_diagonal_inch", 0)
        ppi = g.get("ppi", 0)
        pitch = g.get("pixel_pitch_mm", 0)
        diag_mm = g.get("display_diagonal_mm", 0)
        dc = g.get("display_cutout", {})
        rows = [
            ["Parameter", "Value", "Formula"],
            ["Resolution", f"{rw} x {rh} px", "-"],
            ["Active area", f"{dw} x {dh} mm", "-"],
            ["Diagonal (inch)", f"{dia}\"", "-"],
            ["Diagonal (mm)", f"{diag_mm} mm", "sqrt(w^2 + h^2)"],
            ["Pixel pitch", f"{pitch} mm/px", "active_w / res_w"],
            ["PPI", f"{ppi}", "sqrt(rx^2 + ry^2) / diagonal_in"],
            ["Lid cutout W", f"{dc.get('w', 0)} mm", "active_w - 2 x bezel (0.8 mm)"],
            ["Lid cutout H", f"{dc.get('h', 0)} mm", "active_h - 2 x bezel (0.8 mm)"],
            ["Cutout centre X", f"{dc.get('x', 0) + dc.get('w', 0) / 2:.1f} mm", "pcb_offset_x + board_w x 0.33"],
            ["Cutout centre Y", f"{dc.get('y', 0) + dc.get('h', 0) / 2:.1f} mm", "pcb_offset_y + board_h / 2"],
            ["Recess depth", "1.2 mm", "constant"],
            ["Bezel lip", "0.8 mm", "constant"],
        ]
        return [KeepTogether([
            SectionHead(3, "Display mathematics"),
            Paragraph(
                f"The {dia}\" display ({rw} x {rh} px) works out to <b>{ppi} PPI</b> with a pixel pitch of "
                f"<b>{pitch} mm</b>. The lid cutout is <b>{dc.get('w', 0)} x {dc.get('h', 0)} mm</b>, which "
                f"leaves a 0.8 mm lip around the active area to hold the glass in place.", st["body"]),
            self._table(rows, [40 * mm, 40 * mm, INNER_W - 80 * mm], bold_first_col=True),
        ])]

    # ── 4. Pinout Reference ──────────────────────────────────────
    def _signal_map(self):
        """phys pin -> (label, detail, hex) for every header pin this design uses."""
        p = self.pinout
        gpio_map = p.get("gpio_map", [])
        by_key = {pin["gpio_key"]: pin for pin in gpio_map}
        signals = {}
        for tbl in p.get("wiring_tables", {}).values():
            for row in tbl["rows"]:
                ph = row.get("phys_pin")
                if not isinstance(ph, int):
                    continue
                name = str(row.get("gpio_name", ""))
                detail = (f"{name}  -  {row.get('wire_name', '')} wire" if not self.has_socket
                          else f"{name}  -  {row.get('role', '')}")
                signals[ph] = (str(row.get("module_pin", "")), T.clean(detail), row.get("wire_colour"))
            for sig, info in (tbl.get("extra_signals") or {}).items():
                pin = by_key.get(info.get("gpio_key"))
                if pin:
                    signals[pin["phys"]] = (sig, T.clean(f"{pin['name']}  -  on-board"), "#4f8f1c")
        return signals

    def _section_pinout(self):
        st = self.st
        p = self.pinout
        story = [CondPageBreak(150 * mm), SectionHead(4, "Pinout reference")]
        if self.has_socket:
            story.append(Paragraph(
                "This HAT plugs straight onto all 40 pins - no wires needed. The coloured pins are the ones "
                "it actually uses; grey pins are free for your own add-ons.", st["body"]))
        else:
            story.append(Paragraph(
                "This module is <b>cabled</b>: run one wire from each module pin to the Pi pin shown. "
                "Wire colours follow the table below so you can tell the lines apart.", st["body"]))
        fig = PinoutDiagram(p.get("gpio_map", []), self._signal_map(), INNER_W)
        story.append(self._photo_card(
            fig, "Raspberry Pi 40-pin header. Red = 3V3, orange = 5V, black = ground, "
                 "coloured = used by this design, pale = free."))

        for mod_key, tbl_data in p.get("wiring_tables", {}).items():
            block = [*self._h2(tbl_data["label"]),
                     Paragraph(f"Interface: <b>{esc(tbl_data['interface'])}</b>  -  "
                               f"Voltage: <b>{esc(tbl_data['voltage'])} V</b>", st["note"])]
            rows = [["Module pin", "BCM", "Pi pin", "GPIO", "Wire", "Req", "Note"]]
            fills = {}
            for i, row in enumerate(tbl_data["rows"], start=1):
                rows.append([
                    row["module_pin"],
                    "-" if row.get("bcm") is None else str(row["bcm"]),
                    str(row["phys_pin"]),
                    row["gpio_name"],
                    row["wire_name"],
                    "yes" if row["required"] else "opt",
                    row["note"],
                ])
                try:
                    fills[(4, i)] = HexColor(row["wire_colour"])
                except Exception:
                    pass
            # wire cells sit on their own colour: pick a readable text colour
            for i, row in enumerate(tbl_data["rows"], start=1):
                if (4, i) in fills:
                    c = fills[(4, i)]
                    dark = (0.299 * c.red + 0.587 * c.green + 0.114 * c.blue) < 0.55
                    rows[i][4] = Paragraph(
                        f"<font color='{'#ffffff' if dark else '#1d2622'}'><b>{esc(row['wire_name'])}</b></font>",
                        st["cell"])
            t = self._table(rows, [19 * mm, 11 * mm, 12 * mm, 29 * mm, 26 * mm, 11 * mm,
                                   INNER_W - 108 * mm], bold_first_col=True, fills=fills,
                            align_center_cols=(1, 2, 5))
            block.append(t)

            extras = tbl_data.get("extra_signals", {})
            if extras:
                block.append(Paragraph("On-board keys and joystick (already wired on the PCB)", st["h3"]))
                ex_rows = [["Signal", "GPIO", "Note"]]
                for sig, info in extras.items():
                    ex_rows.append([sig, info.get("gpio_key", "-"), info.get("note", "")])
                block.append(self._table(ex_rows, [26 * mm, 24 * mm, INNER_W - 50 * mm],
                                         bold_first_col=True))
            story += block
        return story

    # ── 5. Wiring ────────────────────────────────────────────────
    def _section_wiring(self):
        st = self.st
        p = self.pinout
        wc = p.get("wire_colours", {})
        used = {row.get("role") for tbl in p.get("wiring_tables", {}).values() for row in tbl["rows"]}
        roles = [r for r in wc if r in used] or list(wc)
        notes = {
            "3V3": "3.3 V power rail - all HAT logic",
            "5V": "5 V power - supply rail, never a GPIO signal",
            "GND": "Common ground - every module shares it",
            "MOSI": "SPI data, Pi to module (DIN on the display)",
            "MISO": "SPI data, module to Pi",
            "SCLK": "SPI clock - shared by all SPI devices",
            "CS": "Chip select - one per SPI device (active LOW)",
            "DC": "Data/command select for the display (HIGH = data)",
            "RST": "Hardware reset - active LOW, pulse at least 10 us",
            "BL": "Backlight control (PWM capable)",
            "SCL": "I2C clock", "SDA": "I2C data",
            "TX": "UART transmit", "RX": "UART receive",
            "GPIO": "General purpose I/O (button, LED, ...)",
        }
        rows = [["Signal", "Colour", "Hex", "What it carries"]]
        fills = {}
        for i, role in enumerate(roles, start=1):
            d = wc[role]
            rows.append([role, d["name"], f"#{d['hex']}", notes.get(role, "")])
            try:
                fills[(0, i)] = HexColor(f"#{d['hex']}")
            except Exception:
                pass
        for i, role in enumerate(roles, start=1):
            c = fills.get((0, i))
            if c is not None:
                dark = (0.299 * c.red + 0.587 * c.green + 0.114 * c.blue) < 0.55
                rows[i][0] = Paragraph(
                    f"<font color='{'#ffffff' if dark else '#1d2622'}'><b>{esc(role)}</b></font>", st["cell"])
        t = self._table(rows, [20 * mm, 28 * mm, 20 * mm, INNER_W - 68 * mm], fills=fills)

        rules = [
            "NEVER connect 5 V to a GPIO signal line - the limit is 3.3 V.",
            "Join every GND to a common ground before you power up.",
            "Keep CS HIGH (deasserted) on every SPI device before you switch the active one.",
            "RST: hold LOW for at least 10 us, then HIGH; wait 120 ms before the first SPI command.",
            "MOSI / MISO / SCLK are shared - only the CS line tells devices apart.",
            "I2C pull-up resistors (4.7 kOhm to 3.3 V) are needed when you add non-HAT I2C devices.",
            "NeoPixel / WS2812B: 300-500 Ohm on the data line and a 1000 uF capacitor across 5 V / GND.",
            "Battery: never connect it backwards, and always use a cell with a protection PCB.",
        ]
        sel = set(p.get("selected_modules") or [])
        if sel:   # keep only the rules for hardware this design actually has
            if not sel & {"i2c_oled_ssd1306", "imu_mpu6050"}:
                rules = [r for r in rules if not r.startswith("I2C pull-up")]
            if "neopixel_ws2812b" not in sel:
                rules = [r for r in rules if not r.startswith("NeoPixel")]
            if "lipo_tp4056" not in sel:
                rules = [r for r in rules if not r.startswith("Battery")]

        lead = ("Only needed if you break the header out into jumper wires - the HAT itself needs none."
                if self.has_socket else "Use these colours for the eight module wires so nothing gets crossed.")
        return [
            CondPageBreak(80 * mm),
            SectionHead(5, "Wiring and wire colours"),
            Paragraph(lead, st["body"]),
            t,
            Spacer(1, 4 * mm),
            self._callout("heads", "Golden rules", [f"-  {esc(r)}" for r in rules]),
        ]

    # ── 6. Firmware ──────────────────────────────────────────────
    def _design_firmware(self):
        """The generic firmware framework narrowed to the modules this design actually selects."""
        fw = self.fw
        mods = set(self.pinout.get("selected_modules") or [])
        if not mods:
            return fw
        has_buttons = bool(self.spec.get("button_positions_mm")) or "tactile_button" in mods
        has_joystick = (self.spec.get("joystick_diameter_mm", 0) or 0) > 0 or "analog_joystick_mcp3008" in mods
        adc_joystick = "analog_joystick_mcp3008" in mods   # the Waveshare HAT's joystick is 5 digital GPIO lines
        by_module = {
            "display_st7789": "waveshare_lcd_hat_st7789",
            "backlight_pwm": "waveshare_lcd_hat_st7789",
            "display_ssd1306": "i2c_oled_ssd1306",
            "imu_mpu6050": "imu_mpu6050",
            "audio_pwm": "audio_jack_3_5mm",
            "neopixel": "neopixel_ws2812b",
            "sd_card": "microsd_spi",
            "battery_monitor": "lipo_tp4056",
        }
        keep = {"power_rails", "gpio", "event_bus", "application"}
        keep |= {d for d, m in by_module.items() if m in mods}
        if has_buttons or has_joystick:
            keep.add("buttons")
        if adc_joystick:
            keep.add("joystick_adc")
        # bus drivers only when a kept driver needs them
        deps = fw.get("driver_deps", {})
        for d in list(keep - {"event_bus", "application"}):   # event_bus lists every possible driver
            keep |= set(deps.get(d, []))
        order = [d for d in fw.get("driver_load_order", []) if d in keep]

        tasks = []
        for t in fw.get("scheduler", {}).get("tasks", []):
            n = t["name"]
            if n == "input_poll_task":
                if not (has_buttons or has_joystick):
                    continue
                t = dict(t, description="Read GPIO keys" + (" + MCP3008 joystick ADC" if adc_joystick
                                                              else " + 5-way joystick (GPIO)") + "; emit events")
            elif n == "battery_task" and "lipo_tp4056" not in mods:
                continue
            elif n == "imu_task" and "imu_mpu6050" not in mods:
                continue
            tasks.append(t)

        events = dict(fw.get("event_types", {}))
        for ev, ok in (("ButtonPressed", has_buttons or has_joystick), ("ButtonReleased", has_buttons or has_joystick),
                       ("JoystickMoved", has_joystick), ("BatteryUpdate", "lipo_tp4056" in mods),
                       ("IMUData", "imu_mpu6050" in mods), ("AudioPlay", "audio_jack_3_5mm" in mods),
                       ("NeopixelSet", "neopixel_ws2812b" in mods)):
            if not ok:
                events.pop(ev, None)

        out = dict(fw)
        out["driver_load_order"] = order
        out["scheduler"] = dict(fw.get("scheduler", {}), tasks=tasks)
        out["event_types"] = events
        return out

    def _section_firmware(self):
        st = self.st
        fw = self._design_firmware()
        story = [CondPageBreak(80 * mm), SectionHead(6, "Firmware")]

        if "SPI" in str(self.spec.get("interface", "")).upper():
            story.append(Paragraph("First, switch on the SPI bus on Raspberry Pi OS and check it is there:",
                                   st["body"]))
            story.append(Terminal([
                "sudo raspi-config        # Interface Options -> SPI -> Enable",
                "sudo reboot",
                "ls /dev/spidev*          # expect /dev/spidev0.0 and /dev/spidev0.1",
                "pinout                   # prints this board's header map",
            ]))
            story.append(Spacer(1, 3 * mm))

        story.append(Paragraph(
            "The firmware runs a <b>cooperative asyncio</b> scheduler on one thread. Hardware comes up in a fixed "
            "boot sequence, and modules talk only through a typed <b>EventBus</b>, so no driver calls another "
            "directly after boot.", st["body"]))

        story += self._h2("Boot sequence")
        rows = [["Phase", "Name", "Delay", "Gate"]]
        sel = set(self.pinout.get("selected_modules") or [])
        absent = {}
        if sel:   # phases for hardware this design does not have stay numbered but are marked n/a
            if "lipo_tp4056" not in sel:
                absent["BATTERY_MONITOR_START"] = "n/a - no battery in this design"
            if not sel & {"i2c_oled_ssd1306", "imu_mpu6050", "microsd_spi", "neopixel_ws2812b", "audio_jack_3_5mm"}:
                absent["SECONDARY_PERIPHERAL_INIT"] = "n/a - no secondary peripherals"
        for p in fw.get("boot_phases", []):
            na = absent.get(p["name"])
            rows.append([str(p["phase"]), p["name"], "-" if na else f"{p['delay_ms']} ms", na or p["gate"]])
        story.append(self._table(rows, [14 * mm, 56 * mm, 18 * mm, INNER_W - 88 * mm],
                                 align_center_cols=(0,)))

        story += self._h2("Driver load order")
        order = fw.get("driver_load_order", [])
        story.append(Paragraph(esc("  ->  ".join(order)), st["mono"]))

        story += self._h2("Task scheduler")
        rows2 = [["Task", "Interval", "Priority", "CPU", "What it does"]]
        for t in fw.get("scheduler", {}).get("tasks", []):
            rows2.append([t["name"], f"{t['interval_ms']} ms", t["priority"], f"{t['cpu_budget_pct']} %",
                          t["description"]])
        story.append(self._table(rows2, [40 * mm, 18 * mm, 18 * mm, 14 * mm, INNER_W - 90 * mm]))

        story += self._h2("EventBus messages")
        rows3 = [["Event", "Fields"]]
        for ev, data in fw.get("event_types", {}).items():
            rows3.append([ev, ", ".join(data["fields"]) if data["fields"] else "-"])
        story.append(self._table(rows3, [42 * mm, INNER_W - 42 * mm], bold_first_col=True))
        return story

    # ── 7. Assembly ──────────────────────────────────────────────
    def _section_assembly(self):
        st = self.st
        a = self.asm
        story = [CondPageBreak(90 * mm), SectionHead(7, "Assembly guide")]

        story += self._h2("Parts list")
        bom = a.get("bom_hardware", {})
        rows = [["Item", "Qty", "Purpose"]]
        for group in ("fasteners", "waveshare_hat"):
            for key, d in (bom.get(group, {}) or {}).items():
                rows.append([d.get("description") or key.replace("_", " "), str(d.get("qty", "-")),
                             d.get("purpose", "")])
        story.append(self._table(rows, [70 * mm, 12 * mm, INNER_W - 82 * mm], align_center_cols=(1,)))

        story += self._h2("Filament and print time")
        fil = a.get("bom_filament", {})
        story.append(self._chips([
            ("Volume", f"{fil.get('estimated_volume_cm3', 0)} cm3"),
            ("Mass", f"{fil.get('estimated_mass_g', 0)} g"),
            ("Material", fil.get("recommended_material", "PETG")),
            ("Cost", f"${fil.get('estimated_cost_usd', 0)}"),
            ("Print time", f"{fil.get('estimated_print_hours', 0)} h"),
        ]))

        exploded = self._image("exploded", INNER_W - 12 * mm, 80 * mm)
        if exploded is not None:
            story.append(Spacer(1, 4 * mm))
            story.append(self._photo_card(exploded, "Exploded view - parts in the order they go together"))

        story += self._h2("Step by step")
        for step in a.get("assembly_steps", []):
            body = [Paragraph(esc(step["title"]), st["step_t"]), Spacer(1, 1 * mm),
                    Paragraph(esc(step["detail"]), st["step"])]
            t = Table([[Chip(step["step"]), body]], colWidths=[13 * mm, INNER_W - 13 * mm])
            t.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (-1, -1), T.TINT),
                ("BOX", (0, 0), (-1, -1), 0.5, T.RULE),
                ("LEFTPADDING", (0, 0), (0, 0), 6), ("RIGHTPADDING", (0, 0), (0, 0), 0),
                ("LEFTPADDING", (1, 0), (1, 0), 4), ("RIGHTPADDING", (1, 0), (1, 0), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]))
            story.append(t)
            story.append(Spacer(1, 2.2 * mm))
        return story

    # ── 8. Print Settings ────────────────────────────────────────
    def _section_print_settings(self):
        st = self.st
        a = self.asm
        story = [CondPageBreak(70 * mm), SectionHead(8, "3D print settings")]
        for part, settings in a.get("print_settings", {}).items():
            items = [(k.replace("_", " "), str(v)) for k, v in settings.items()]
            mid = (len(items) + 1) // 2
            left, right = items[:mid], items[mid:]
            rows = [["Parameter", "Value", "Parameter", "Value"]]
            for i in range(mid):
                l = left[i]
                r = right[i] if i < len(right) else ("", "")
                rows.append([l[0], l[1], r[0], r[1]])
            t = self._table(rows, [INNER_W * 0.2, INNER_W * 0.3, INNER_W * 0.2, INNER_W * 0.3])
            story.append(KeepTogether([Paragraph(esc(part.replace("_", " ").title()), st["h2"]), t,
                                       Spacer(1, 1 * mm)]))
        return story

    # ── 9. Safety ────────────────────────────────────────────────
    def _section_safety(self):
        st = self.st
        p = self.pinout
        story = [CondPageBreak(90 * mm), SectionHead(9, "Safety checklist"),
                 Paragraph("Tick every box before you power on the assembled device. "
                           "Red boxes are critical.", st["body"])]
        rows = []
        for item in p.get("safety_checklist", []):
            crit = item["status"] == "critical"
            rows.append([CheckBox(crit), Paragraph(esc(item["check"]),
                                                   st["cell_b"] if crit else st["cell"])])
        if rows:
            t = Table(rows, colWidths=[9 * mm, INNER_W - 9 * mm])
            t.setStyle(TableStyle([
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, T.RULE),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (0, -1), 4),
            ]))
            story.append(t)
        story.append(Spacer(1, 4 * mm))

        conflicts = p.get("conflicts", [])
        if conflicts:
            story.append(self._callout("heads", "GPIO conflicts detected", [
                esc(f"GPIO {c['gpio_key']} (BCM {c['bcm']}, pin {c['phys_pin']}): {c['note']}")
                for c in conflicts]))
        else:
            story.append(self._callout("need", "No GPIO conflicts",
                                       ["No two modules in this design claim the same pin."]))

        pb = p.get("power_budget", {})
        rows = [
            ["Item", "Value"],
            ["Host board", f"{pb.get('host_tdp_ma', 0)} mA"],
            ["All modules", f"{pb.get('modules_total_ma', 0)} mA"],
            ["Grand total", f"{pb.get('grand_total_ma', 0)} mA  =  {pb.get('grand_total_w', 0)} W"],
            ["Recommended supply", f"{pb.get('recommended_psu_a', 0)} A at 5 V (30 % headroom)"],
        ]
        story.append(KeepTogether([Paragraph("Power budget", st["h2"]),
                                   self._table(rows, [50 * mm, INNER_W - 50 * mm], bold_first_col=True)]))
        return story

    # ── 10. Signature ────────────────────────────────────────────
    def _section_signature(self):
        st = self.st
        fields = ["Device name", "Designer", "Date", "Revision", "Print material", "Host board",
                  "Notes", "", "", "Approved by", "Signature"]
        rows = [[Paragraph(esc(f), st["cell_b"]), ""] for f in fields]
        t = Table(rows, colWidths=[40 * mm, INNER_W - 40 * mm], rowHeights=[9 * mm] * len(rows))
        t.setStyle(TableStyle([
            ("LINEBELOW", (1, 0), (1, -1), 0.6, T.PCB),
            ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        return [
            CondPageBreak(130 * mm),
            SectionHead(10, "Notes and sign-off"),
            Paragraph("Fill this in before you archive the design or send it to a printer.", st["body"]),
            t,
            Spacer(1, 8 * mm),
            Paragraph(f"Generated by Puromo  -  {datetime.now().strftime('%Y-%m-%d %H:%M')}", st["note"]),
        ]
