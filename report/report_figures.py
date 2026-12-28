"""
report_figures.py
-----------------
Vector diagrams for the Puromo build report, drawn straight from the design data
(spec, geometry, pinout) so they always match the board being built:

  BoardDrawing    dimensioned top view of the HAT / module PCB
  StackDiagram    exploded side view of the build stack, layer by layer
  PinoutDiagram   pinout.xyz-style 40-pin header with this design's wires called out
"""
import math

from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor
from reportlab.platypus.flowables import Flowable

from report import theme as T


def _hex(value, default):
    try:
        return HexColor(value)
    except Exception:
        return default


def _dim_h(c, x0, x1, y, text, size=6.5):
    """Horizontal dimension line with end ticks and a centred label."""
    c.setStrokeColor(T.MUTED); c.setFillColor(T.MUTED); c.setLineWidth(0.5)
    c.line(x0, y, x1, y)
    for x in (x0, x1):
        c.line(x, y - 1.6 * mm, x, y + 1.6 * mm)
    c.setFont(T.BOLD, size)
    c.drawCentredString((x0 + x1) / 2, y - 3.2 * mm, text)


def _dim_v(c, x, y0, y1, text, size=6.5):
    """Vertical dimension line with end ticks and a rotated centred label."""
    c.setStrokeColor(T.MUTED); c.setFillColor(T.MUTED); c.setLineWidth(0.5)
    c.line(x, y0, x, y1)
    for y in (y0, y1):
        c.line(x - 1.6 * mm, y, x + 1.6 * mm, y)
    c.saveState()
    c.translate(x - 1.6 * mm, (y0 + y1) / 2)
    c.rotate(90)
    c.setFont(T.BOLD, size)
    c.drawCentredString(0, 0, text)
    c.restoreState()


# ═══════════════════════════════════════════════════════════════
#  Board top view
# ═══════════════════════════════════════════════════════════════
class BoardDrawing(Flowable):
    """Dimensioned top view of the PCB with every part at its real position (mm)."""

    LEFT, BOTTOM, TOP, RIGHT = 12 * mm, 11 * mm, 3 * mm, 3 * mm

    def __init__(self, spec, geom, width, max_h=76 * mm):
        super().__init__()
        self.spec, self.geom = spec, geom
        self.BW = float(spec.get("board_width_mm") or 65.0)
        self.BH = float(spec.get("board_height_mm") or 30.2)
        self.width = width
        self.s = min((width - self.LEFT - self.RIGHT) / self.BW,
                     (max_h - self.BOTTOM - self.TOP) / self.BH)
        self.height = self.BH * self.s + self.BOTTOM + self.TOP

    def wrap(self, aw, ah):
        return self.width, self.height

    def _p(self, x, y):
        return self.LEFT + x * self.s, self.BOTTOM + y * self.s

    def draw(self):
        c, s, sp = self.canv, self.s, self.spec
        BW, BH = self.BW, self.BH
        ox, oy = self._p(0, 0)

        # PCB outline (solder-mask colour from the spec)
        c.setFillColor(_hex(sp.get("pcb_color_hex"), T.PCB))
        c.setStrokeColor(T.PCB_DK); c.setLineWidth(0.8)
        r = float(sp.get("board_corner_radius_mm") or 0) * s
        if r > 0:
            c.roundRect(ox, oy, BW * s, BH * s, r, fill=1, stroke=1)
        else:
            c.rect(ox, oy, BW * s, BH * s, fill=1, stroke=1)

        # underside 40-pin socket footprint (dashed)
        hp = self.geom.get("gpio_header_position_mm") or [7.1, 3.5]
        cols = sp.get("gpio_cols", 20)
        if cols:
            hx, hy = self._p(hp[0], hp[1])
            c.setDash(2, 2); c.setStrokeColor(T.WHITE); c.setLineWidth(0.6)
            c.rect(hx, hy, cols * 2.54 * s, 2 * 2.54 * s, fill=0, stroke=1)
            c.setDash()

        # display: silver glass edge, black active area, amber flex
        dw, dh = float(sp.get("display_width_mm") or 0), float(sp.get("display_height_mm") or 0)
        if dw > 0 and dh > 0:
            dc = sp.get("display_center_mm") or (BW / 2, BH / 2)
            bz = float(sp.get("display_bezel_mm") or 1.2)
            gx, gy = self._p(dc[0] - dw / 2 - bz, dc[1] - dh / 2 - bz)
            c.setFillColor(HexColor("#9a9a9f")); c.setStrokeColor(T.PCB_DK); c.setLineWidth(0.4)
            c.rect(gx, gy, (dw + 2 * bz) * s, (dh + 2 * bz) * s, fill=1, stroke=1)
            ax, ay = self._p(dc[0] - dw / 2, dc[1] - dh / 2)
            c.setFillColor(HexColor("#04040a"))
            c.rect(ax, ay, dw * s, dh * s, fill=1, stroke=0)
            fx = ax - 1.8 * s if sp.get("display_flex_edge") == "-x" else ax + dw * s
            c.setFillColor(HexColor("#c8962a"))
            c.rect(fx, ay + dh * s * 0.15, 1.8 * s, dh * s * 0.7, fill=1, stroke=0)
            c.setFillColor(T.WHITE); c.setFont(T.BOLD, 6.5)
            c.drawCentredString(ax + dw * s / 2, ay + dh * s / 2 + 1,
                                f"{dw:g} x {dh:g} mm")
            c.setFont(T.SANS, 5.5)
            c.drawCentredString(ax + dw * s / 2, ay + dh * s / 2 - 6, "active area")

        # mounting holes with plated rings
        hd = float(sp.get("mounting_hole_diameter_mm") or 2.9)
        for hx_mm, hy_mm in sp.get("mounting_hole_positions_mm", []):
            px, py = self._p(hx_mm, hy_mm)
            c.setFillColor(HexColor("#e8e8ea")); c.setStrokeColor(T.PCB_DK); c.setLineWidth(0.3)
            c.circle(px, py, (hd / 2 + 0.9) * s, fill=1, stroke=1)
            c.setFillColor(T.PAPER)
            c.circle(px, py, hd / 2 * s, fill=1, stroke=0)

        # plated through-hole pads (e.g. the 2inch module's 8-pin cable header)
        for pad in sp.get("through_hole_pads_mm", []):
            px, py = self._p(pad[0], pad[1])
            c.setFillColor(HexColor("#d8d8dc")); c.circle(px, py, 0.95 * s, fill=1, stroke=0)
            c.setFillColor(T.PAPER); c.circle(px, py, 0.5 * s, fill=1, stroke=0)

        # tact keys
        for b in sp.get("button_positions_mm", []):
            px, py = self._p(b[0], b[1])
            c.setFillColor(T.SILVER); c.setStrokeColor(T.PCB_DK); c.setLineWidth(0.3)
            c.rect(px - 3 * s, py - 2.25 * s, 6 * s, 4.5 * s, fill=1, stroke=1)
            c.setFillColor(HexColor("#f4f4f4"))
            c.rect(px - 2.2 * s, py - 1.4 * s, 4.4 * s, 2.8 * s, fill=1, stroke=0)

        # 5-way joystick
        jc = sp.get("joystick_center_mm")
        if jc and len(jc) >= 2:
            px, py = self._p(jc[0], jc[1])
            c.setFillColor(T.SILVER); c.setStrokeColor(T.PCB_DK); c.setLineWidth(0.3)
            c.rect(px - 3.2 * s, py - 3.2 * s, 6.4 * s, 6.4 * s, fill=1, stroke=1)
            c.setFillColor(HexColor("#0d0d10")); c.circle(px, py, 2.0 * s, fill=1, stroke=0)
            c.setFillColor(T.WHITE)
            for ang in (0, 90, 180, 270):
                a = math.radians(ang)
                cx, cy = px + math.cos(a) * 4.4 * s, py + math.sin(a) * 4.4 * s
                p = c.beginPath()
                p.moveTo(cx + math.cos(a) * 1.0 * s, cy + math.sin(a) * 1.0 * s)
                p.lineTo(cx + math.cos(a + 2.4) * 1.0 * s, cy + math.sin(a + 2.4) * 1.0 * s)
                p.lineTo(cx + math.cos(a - 2.4) * 1.0 * s, cy + math.sin(a - 2.4) * 1.0 * s)
                p.close(); c.drawPath(p, fill=1, stroke=0)

        # silkscreen lettering
        for st in sp.get("silkscreen_text", []):
            px, py = self._p(st["x"], st["y"])
            c.saveState(); c.translate(px, py); c.rotate(st.get("rot_deg", 0))
            c.setFillColor(HexColor("#e8e8e8")); c.setFont(T.BOLD, max(4.5, st["size"] * s))
            c.drawCentredString(0, -1.2, st["text"]); c.restoreState()

        # part labels, only for keys the silkscreen does not already name
        named = {st["text"] for st in sp.get("silkscreen_text", [])}
        c.setFillColor(T.INK); c.setFont(T.BOLD, 6)
        for i, b in enumerate(sp.get("button_positions_mm", [])):
            label = b[2] if len(b) > 2 else f"KEY{i + 1}"
            if label not in named:
                px, py = self._p(b[0], b[1])
                c.drawString(px + 3.6 * s, py - 2, label)

        # dimensions
        _dim_h(c, ox, ox + BW * s, oy - 4 * mm, f"{BW:g} mm")
        _dim_v(c, ox - 4 * mm, oy, oy + BH * s, f"{BH:g} mm")
        # origin marker
        c.setStrokeColor(T.BERRY); c.setFillColor(T.BERRY); c.setLineWidth(0.8)
        c.line(ox, oy, ox + 6 * mm, oy); c.line(ox, oy, ox, oy + 6 * mm)
        c.setFont(T.BOLD, 5.5); c.drawString(ox + 6.5 * mm, oy - 1.5, "x")
        c.drawString(ox - 2.2, oy + 6.5 * mm, "y")


# ═══════════════════════════════════════════════════════════════
#  Exploded stack side view
# ═══════════════════════════════════════════════════════════════
class StackDiagram(Flowable):
    """Exploded side view: every layer of the build with its real thickness."""

    GAP = 5.0   # mm of visual separation between layers

    def __init__(self, spec, geom, width, height=96 * mm):
        super().__init__()
        self.spec, self.geom = spec, geom
        self.width, self.height = width, height

    def wrap(self, aw, ah):
        return self.width, self.height

    def draw(self):
        c, g, sp = self.canv, self.geom, self.spec
        db = g.get("depth_breakdown", {})
        floor = db.get("floor_thickness_mm", g.get("floor_thickness_mm", 2.5))
        standoff = db.get("standoff_height_mm", 3.0)
        host = db.get("host_pcb_thickness_mm", 1.6)
        gap = db.get("gpio_header_mated_gap_mm", 11.5)
        hat = db.get("hat_pcb_thickness_mm", 1.6)
        above = db.get("above_hat_pcb_mm", 10.0)
        lid = db.get("lid_thickness_mm", 1.8)
        total = db.get("total_mm", g.get("shell_depth_mm", 32.0))
        tallest = float(sp.get("tallest_component_mm") or 8.0)
        has_socket = bool(sp.get("gpio_cols", 20))
        top_label = "Display module PCB" if not has_socket else "Display HAT PCB"

        layers = [  # bottom -> top: (label, thickness, kind)
            ("Printed bottom shell - floor", floor, "shell"),
            ("Brass standoffs / heat-set inserts", standoff, "standoff"),
            ("Raspberry Pi board", host, "host"),
            ("Header stack gap" if has_socket else "Spacer gap (module is cabled)", gap, "gap"),
            (top_label, hat, "hat"),
            ("Components above the PCB (display, keys, joystick)", above, "parts"),
            ("Printed lid", lid, "shell"),
        ]
        n = len(layers)
        usable = self.height - 6 * mm
        s = usable / (total + self.GAP * (n - 1))
        cx0 = 38 * mm                       # block left edge
        bw = 52 * mm                        # block width
        y = 3 * mm
        c.setLineWidth(0.5)
        boxes = []
        for label, th, kind in layers:
            h = th * s
            boxes.append((label, th, kind, y, h))
            y += h + self.GAP * s

        for i, (label, th, kind, y0, h) in enumerate(boxes):
            # ---- artwork per layer
            if kind == "shell":
                c.setFillColor(HexColor("#e9e6dc")); c.setStrokeColor(T.MUTED)
                c.rect(cx0 - 4 * mm, y0, bw + 8 * mm, h, fill=1, stroke=1)
            elif kind == "standoff":
                c.setFillColor(T.GOLD); c.setStrokeColor(T.COPPER)
                for xx in (cx0, cx0 + bw - 5 * mm):
                    c.rect(xx, y0, 5 * mm, h, fill=1, stroke=1)
            elif kind == "host":
                c.setFillColor(HexColor("#1b4a1b")); c.setStrokeColor(T.PCB_DK)
                c.rect(cx0 - 2 * mm, y0, bw + 4 * mm, h, fill=1, stroke=1)
            elif kind == "gap":
                if has_socket:
                    c.setFillColor(HexColor("#0d0d14")); c.setStrokeColor(T.INK)
                    c.rect(cx0 + 6 * mm, y0, bw - 12 * mm, h, fill=1, stroke=1)
                    c.setFillColor(T.GOLD)
                    for k in range(8):
                        c.rect(cx0 + 8 * mm + k * 5.2 * mm, y0 + 0.4 * mm, 1.1 * mm, h - 0.8 * mm, fill=1, stroke=0)
                else:
                    c.setStrokeColor(T.MUTED); c.setDash(2, 2)
                    c.line(cx0, y0, cx0, y0 + h); c.line(cx0 + bw, y0, cx0 + bw, y0 + h); c.setDash()
            elif kind == "hat":
                c.setFillColor(_hex(sp.get("pcb_color_hex"), T.PCB)); c.setStrokeColor(T.PCB_DK)
                c.rect(cx0 - 2 * mm, y0, bw + 4 * mm, h, fill=1, stroke=1)
            elif kind == "parts":
                disp_h = min(3.0, tallest) * s
                c.setFillColor(HexColor("#9a9a9f")); c.setStrokeColor(T.INK)
                c.rect(cx0 + 4 * mm, y0, 22 * mm, disp_h, fill=1, stroke=1)
                c.setFillColor(HexColor("#04040a"))
                c.rect(cx0 + 5.5 * mm, y0 + disp_h * 0.55, 19 * mm, disp_h * 0.45, fill=1, stroke=0)
                if sp.get("joystick_center_mm"):
                    c.setFillColor(T.SILVER)
                    c.rect(cx0 + 36 * mm, y0, 8 * mm, 3.2 * s, fill=1, stroke=1)
                    c.setFillColor(HexColor("#0d0d10"))
                    c.rect(cx0 + 38.8 * mm, y0 + 3.2 * s, 2.4 * mm, (tallest - 3.2) * s, fill=1, stroke=0)
                c.setStrokeColor(T.BERRY); c.setDash(2, 2)
                c.rect(cx0 - 2 * mm, y0, bw + 4 * mm, h, fill=0, stroke=1); c.setDash()

            # ---- guide lines to the next layer
            if i < n - 1:
                nxt = boxes[i + 1]
                c.setStrokeColor(T.RULE); c.setDash(1, 2)
                for xx in (cx0, cx0 + bw):
                    c.line(xx, y0 + h, xx, nxt[3])
                c.setDash()

            # ---- label + dimension
            mid = y0 + h / 2
            c.setFillColor(T.INK); c.setFont(T.BOLD, 7.5)
            c.drawString(cx0 + bw + 8 * mm, mid - 2.5, label)
            c.setFillColor(T.BERRY); c.setFont(T.BOLD, 8)
            c.drawRightString(cx0 - 8 * mm, mid - 2.8, f"{th:g} mm")
            c.setStrokeColor(T.BERRY); c.setLineWidth(0.6)
            c.line(cx0 - 6 * mm, y0, cx0 - 6 * mm, y0 + h)
            c.line(cx0 - 7.5 * mm, y0, cx0 - 4.5 * mm, y0)
            c.line(cx0 - 7.5 * mm, y0 + h, cx0 - 4.5 * mm, y0 + h)
            c.setLineWidth(0.5)

        c.setFillColor(T.MUTED); c.setFont(T.ITALIC, 7)
        c.drawString(0, 0, f"Assembled height {total:g} mm  -  layers are pulled apart for clarity")


# ═══════════════════════════════════════════════════════════════
#  40-pin header, pinout.xyz style
# ═══════════════════════════════════════════════════════════════
class PinoutDiagram(Flowable):
    """Raspberry Pi 40-pin header with this design's wires and signals called out."""

    ROW = 5.5 * mm
    PIN = 4.2 * mm

    def __init__(self, gpio_map, signals, width):
        """
        gpio_map : pinout['gpio_map'] (40 dicts: phys, name, voltage, caps, claimed_by)
        signals  : {phys_pin: (signal_label, detail_text, colour_hex or None)}
        """
        super().__init__()
        self.pins = {p["phys"]: p for p in gpio_map}
        self.signals = signals
        self.width = width
        self.height = 20 * self.ROW + 12 * mm

    def wrap(self, aw, ah):
        return self.width, self.height

    @staticmethod
    def _dark(col):
        return (0.299 * col.red + 0.587 * col.green + 0.114 * col.blue) < 0.55

    def _pin_fill(self, p):
        ph = p["phys"]
        sig = self.signals.get(ph)
        if sig and sig[2]:
            return _hex(sig[2], T.PIGREEN)
        if sig:
            return T.PIGREEN
        if p.get("voltage") == 3.3 and "PWR" in p.get("caps", []):
            return T.PIN_3V3
        if p.get("voltage") == 5.0:
            return T.PIN_5V
        if "GND" in p.get("caps", []):
            return T.PIN_GND
        return T.PIN_FREE

    def draw(self):
        c = self.canv
        cx = self.width / 2
        left_x = cx - self.PIN - 1 * mm
        right_x = cx + 1 * mm
        top = self.height - 8 * mm

        c.setFillColor(T.MUTED); c.setFont(T.BOLD, 7)
        c.drawCentredString(cx, self.height - 3.5 * mm, "Pi 40-pin header, top view, pin 1 at top-left")

        # header body
        c.setFillColor(HexColor("#0d0d14"))
        c.roundRect(left_x - 1.6 * mm, top - 20 * self.ROW - 0.3 * mm,
                    2 * self.PIN + 2 * mm + 3.2 * mm, 20 * self.ROW + 0.6 * mm, 1.2 * mm, fill=1, stroke=0)

        for ph in range(1, 41):
            p = self.pins.get(ph)
            if not p:
                continue
            row = (ph - 1) // 2
            left = (ph % 2 == 1)
            px = left_x if left else right_x
            py = top - (row + 1) * self.ROW + (self.ROW - self.PIN) / 2
            sig = self.signals.get(ph)

            fill = self._pin_fill(p)
            c.setFillColor(fill)
            c.setStrokeColor(T.WHITE if fill != T.PIN_GND else T.MUTED); c.setLineWidth(0.5)
            c.rect(px, py, self.PIN, self.PIN, fill=1, stroke=1)
            c.setFillColor(T.WHITE if self._dark(fill) else T.INK)
            c.setFont(T.BOLD, 6.5)
            c.drawCentredString(px + self.PIN / 2, py + 1.3 * mm, str(ph))

            ymid = py + self.PIN / 2
            name = p["name"]
            if left:
                if sig:
                    wl = self._label(c, 0, ymid, sig, fill, "l")
                    c.setStrokeColor(fill); c.setLineWidth(1.6)
                    c.line(wl + 2 * mm, ymid, left_x - 0.2 * mm, ymid)
                else:
                    c.setFillColor(T.MUTED); c.setFont(T.SANS, 6.5)
                    c.drawRightString(left_x - 2 * mm, ymid - 2.2, name)
            else:
                if sig:
                    wl = self._label(c, self.width, ymid, sig, fill, "r")
                    c.setStrokeColor(fill); c.setLineWidth(1.6)
                    c.line(right_x + self.PIN + 0.2 * mm, ymid, self.width - wl - 2 * mm, ymid)
                else:
                    c.setFillColor(T.MUTED); c.setFont(T.SANS, 6.5)
                    c.drawString(right_x + self.PIN + 2 * mm, ymid - 2.2, name)

    @staticmethod
    def _label(c, x, ymid, sig, fill, side):
        """Signal name over its GPIO/wire detail; returns the text width used."""
        from reportlab.pdfbase.pdfmetrics import stringWidth
        w = max(stringWidth(sig[0], T.BOLD, 7.5), stringWidth(sig[1], T.SANS, 6.2))
        put = c.drawString if side == "l" else c.drawRightString
        c.setFillColor(T.BERRY); c.setFont(T.BOLD, 7.5)
        put(x, ymid + 0.8, sig[0])
        c.setFillColor(T.MUTED); c.setFont(T.SANS, 6.2)
        put(x, ymid - 6.0, sig[1])
        return w
