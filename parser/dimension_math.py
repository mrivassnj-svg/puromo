"""
dimension_math.py
-----------------
Mathematical engine for computing all 3D shell dimensions from a DeviceSpec.

Covers:
  - Board envelope with tolerance/clearance
  - Display cutout geometry (Waveshare LCD HAT specific math included)
  - GPIO / connector clearance channels
  - Mounting boss positions and dimensions
  - Shell wall thickness calculations
  - Button / joystick aperture math
  - PCB standoff pillar geometry
  - Frame rib placement for structural integrity
"""

import math
from dataclasses import dataclass, field
from typing import List, Tuple


# ---------------------------------------------------------------------------
# Tolerance constants (all in mm unless noted)
# ---------------------------------------------------------------------------
PCB_CLEARANCE          = 0.5    # air gap around PCB inside shell
WALL_THICKNESS         = 2.0    # default shell outer wall
BOTTOM_FLOOR           = 2.5    # floor thickness beneath PCB
LID_THICKNESS          = 1.8    # top lid plate thickness
STANDOFF_HEIGHT        = 3.0    # PCB standoff pillar height above floor
STANDOFF_OD            = 5.0    # standoff outer diameter
STANDOFF_HOLE_D        = 2.9    # M2.5-ish clearance through standoff
SNAP_FIT_DEPTH         = 1.2    # snap-fit ledge depth
SNAP_FIT_HEIGHT        = 2.5    # snap-fit tab height
BUTTON_APERTURE_CLEAR  = 0.4    # clearance around button cap in aperture
DISPLAY_BEZEL          = 0.8    # bezel lip around display cutout
DISPLAY_RECESS_DEPTH   = 1.2    # how deep display window is recessed into lid
CORNER_RADIUS          = 3.0    # outer shell corner radius
HINGE_DIAMETER         = 4.0    # hinge barrel diameter (if clamshell)
RIB_THICKNESS          = 1.2    # internal structural rib thickness
RIB_SPACING            = 20.0   # max mm between ribs
PORT_CLEARANCE         = 1.0    # extra clearance around USB/HDMI cutouts

# Waveshare HAT-specific tolerances
# WS_HAT_STACK_HEIGHT_MM is a FALLBACK only — the math engine reads
# gpio_header_mated_gap_mm directly from DeviceSpec when available.
WS_HAT_STACK_HEIGHT_MM = 11.5   # fallback: standard 11mm header mated gap
WS_HAT_DISPLAY_BEZEL_X = 1.5   # Waveshare side bezel on 1.3"/2" hats
WS_HAT_DISPLAY_BEZEL_Y = 1.5
COMPONENT_CLEARANCE    = 1.5    # safety margin above tallest component


# ---------------------------------------------------------------------------
# Result dataclasses
# ---------------------------------------------------------------------------

@dataclass
class Point2D:
    x: float
    y: float

    def __iter__(self):
        return iter((self.x, self.y))

    def translate(self, dx: float, dy: float) -> "Point2D":
        return Point2D(self.x + dx, self.y + dy)


@dataclass
class Rect:
    x: float = 0.0    # bottom-left X
    y: float = 0.0    # bottom-left Y
    w: float = 0.0    # width
    h: float = 0.0    # height
    depth: float = 0  # optional Z depth for cutouts

    @property
    def center(self) -> Point2D:
        return Point2D(self.x + self.w / 2, self.y + self.h / 2)

    @property
    def corners(self) -> List[Point2D]:
        return [
            Point2D(self.x,          self.y),
            Point2D(self.x + self.w, self.y),
            Point2D(self.x + self.w, self.y + self.h),
            Point2D(self.x,          self.y + self.h),
        ]


@dataclass
class Circle:
    cx: float = 0.0
    cy: float = 0.0
    r: float = 0.0
    depth: float = 0
    w: float = 0.0  # rect aperture width (0 = round)
    h: float = 0.0


@dataclass
class ShellGeometry:
    """
    Complete computed shell geometry — the SINGLE SOURCE OF TRUTH for
    geometry. Both the Three.js viewer (via /api/compute-geometry) and
    blender_shell_gen.py (via a geometry JSON file written by main.py)
    consume this dict; neither re-derives shell dimensions itself.
    """

    # Outer shell envelope
    shell_width_mm:  float = 0.0
    shell_height_mm: float = 0.0
    shell_depth_mm:  float = 0.0
    corner_radius:   float = CORNER_RADIUS

    # Shell construction constants (from the module constants above —
    # emitted here so consumers never hardcode their own copies)
    wall_thickness_mm: float = WALL_THICKNESS
    floor_thickness_mm: float = BOTTOM_FLOOR       # bottom floor thickness
    bottom_floor_thickness_mm: float = BOTTOM_FLOOR  # alias, same value
    lid_thickness_mm: float = LID_THICKNESS
    board_thickness_mm: float = 1.6
    standoff_height_mm: float = STANDOFF_HEIGHT
    standoff_od_mm: float = STANDOFF_OD
    standoff_hole_diameter_mm: float = STANDOFF_HOLE_D
    pcb_clearance_mm: float = PCB_CLEARANCE
    snap_fit_depth_mm: float = SNAP_FIT_DEPTH
    snap_fit_height_mm: float = SNAP_FIT_HEIGHT
    rib_thickness_mm: float = RIB_THICKNESS
    display_bezel_mm: float = DISPLAY_BEZEL
    display_recess_depth_mm: float = DISPLAY_RECESS_DEPTH
    component_clearance_mm: float = COMPONENT_CLEARANCE
    button_aperture_clearance_mm: float = BUTTON_APERTURE_CLEAR

    # GPIO header geometry (from the spec / header variant)
    gpio_header_above_mm: float = 0.0
    gpio_header_mated_gap_mm: float = 0.0
    gpio_header_pitch_mm: float = 2.54
    gpio_rows: int = 0
    gpio_cols: int = 0
    # Board-local (x, y) of the header's pin-1 corner. This is the existing
    # RPi HAT convention both old consumers already used (7.1, 3.5); it now
    # lives here so neither consumer hardcodes it.
    gpio_header_position_mm: List[float] = field(default_factory=lambda: [7.1, 3.5])
    tallest_component_mm: float = 0.0

    # Depth stack that produced shell_depth_mm (named terms, in mm)
    depth_breakdown: dict = field(default_factory=dict)

    # Fit / tolerance warnings derived from the geometry (see
    # DimensionMath._compute_warnings for the rules)
    warnings: List[str] = field(default_factory=list)

    # PCB placement inside shell
    pcb_offset_x:    float = 0.0  # offset from inner-left wall
    pcb_offset_y:    float = 0.0  # offset from inner-bottom wall
    pcb_z_from_floor: float = STANDOFF_HEIGHT

    # Display cutout (in lid)
    display_cutout:  Rect = field(default_factory=Rect)

    # Mounting bosses (circles in XY, height = standoff height)
    mounting_bosses: List[Circle] = field(default_factory=list)

    # Button apertures
    button_apertures: List[Circle] = field(default_factory=list)

    # Joystick aperture
    joystick_aperture: Circle = field(default_factory=lambda: Circle(0, 0, 0))
    port_apertures: List[Rect] = field(default_factory=list)
    screw_holes: List[Circle] = field(default_factory=list)
    board_width_mm: float = 0.0
    board_height_mm: float = 0.0
    display_width_mm: float = 0.0
    display_height_mm: float = 0.0
    joystick_center_mm: list = field(default_factory=list)
    joystick_diameter_mm: float = 0.0
    button_positions_mm: list = field(default_factory=list)
    gpio_window: Rect = field(default_factory=Rect)

    # Snap-fit features
    snap_fit_positions: List[Point2D] = field(default_factory=list)

    # Structural ribs (each is a Rect in XY cross-section)
    ribs: List[Rect] = field(default_factory=list)

    # Port cutouts on edges
    port_cutouts: List[Rect] = field(default_factory=list)

    # Computed display math
    pixel_pitch_mm:  float = 0.0
    ppi:             float = 0.0
    display_diagonal_mm: float = 0.0

    # Assembly notes
    assembly_notes: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Core math engine
# ---------------------------------------------------------------------------

class DimensionMath:
    """
    Computes ShellGeometry from a DeviceSpec dict (or DeviceSpec dataclass).
    All math is deterministic and unit-tested.
    """

    def __init__(self, spec: dict):
        self.s = spec if isinstance(spec, dict) else vars(spec)

    # -----------------------------------------------------------------------
    # Public
    # -----------------------------------------------------------------------

    def compute(self) -> ShellGeometry:
        g = ShellGeometry()
        self._compute_envelope(g)
        self._compute_pcb_placement(g)
        g.board_width_mm = self._f('board_width_mm')
        g.board_height_mm = self._f('board_height_mm')
        g.display_width_mm = self._f('display_width_mm')
        g.display_height_mm = self._f('display_height_mm')
        g.joystick_center_mm = list(self.s.get('joystick_center_mm') or [])
        g.joystick_diameter_mm = self._f('joystick_diameter_mm')
        g.button_positions_mm = [list(b) for b in (self.s.get('button_positions_mm') or [])]
        self._compute_display_cutout(g)
        self._compute_display_optics(g)
        self._compute_mounting_bosses(g)
        self._compute_button_apertures(g)
        self._compute_joystick_aperture(g)
        self._compute_port_apertures(g)
        g.screw_holes=[Circle(cx=b.cx,cy=b.cy,r=1.4,depth=1.8) for b in g.mounting_bosses]
        self._compute_snap_fits(g)
        self._compute_ribs(g)
        self._generate_assembly_notes(g)
        self._compute_warnings(g)
        return g

    # -----------------------------------------------------------------------
    # Step 1: outer shell envelope
    # -----------------------------------------------------------------------

    def _compute_envelope(self, g: ShellGeometry):
        bw = self._f("board_width_mm")
        bh = self._f("board_height_mm")
        bt = self._f("board_thickness_mm", 1.6)

        # Width and height: PCB + bilateral clearance + 2× wall
        g.shell_width_mm  = round(bw + 2 * PCB_CLEARANCE + 2 * WALL_THICKNESS, 3)
        g.shell_height_mm = round(bh + 2 * PCB_CLEARANCE + 2 * WALL_THICKNESS, 3)

        # ---------------------------------------------------------------
        # Shell DEPTH — derived from actual installed header geometry:
        #
        #   floor_t + standoff_h + host_pcb_t + header_mated_gap + hat_pcb_t
        #           + max(hat_component_h, hat_header_above) + clearance + lid_t
        #
        # gpio_header_mated_gap_mm is the board-to-board gap created by the
        # specific header variant (5.5mm low-profile → 11.5mm standard → 15mm tall).
        # tallest_component_mm is the highest part above the HAT PCB surface
        # (e.g. joystick nub at 8mm, tactile button at 5mm).
        # We take whichever is taller as the cavity we must clear.
        # ---------------------------------------------------------------
        mated_gap   = self._f("gpio_header_mated_gap_mm", WS_HAT_STACK_HEIGHT_MM)
        hat_above   = self._f("gpio_header_above_mm", 8.5)   # header housing on HAT side
        tallest_comp= self._f("tallest_component_mm", 0.0)

        # Height above the HAT PCB that the lid must clear
        above_hat_pcb = max(hat_above, tallest_comp) + COMPONENT_CLEARANCE

        # Total depth stack:
        #  floor → standoff → host PCB → mated gap → HAT PCB → tallest above HAT → lid
        g.shell_depth_mm = round(
            BOTTOM_FLOOR
            + STANDOFF_HEIGHT          # printed standoff pillar
            + bt                        # host PCB thickness (RPi etc.)
            + mated_gap                 # board-to-board gap (header-dependent)
            + bt                        # HAT PCB thickness (same default 1.6mm)
            + above_hat_pcb             # tallest component/header above HAT surface
            + LID_THICKNESS,
            3
        )

        # Emit every construction / header value consumers need, so the
        # geometry dict alone is sufficient to build the shell.
        g.board_thickness_mm       = bt
        g.gpio_header_above_mm     = hat_above
        g.gpio_header_mated_gap_mm = mated_gap
        g.gpio_header_pitch_mm     = self._f("gpio_header_pitch_mm", 2.54)
        g.gpio_rows                = self._i("gpio_rows")
        g.gpio_cols                = self._i("gpio_cols")
        hdr_pos = self.s.get("gpio_header_position_mm") or [7.1, 3.5]
        g.gpio_header_position_mm  = [float(hdr_pos[0]), float(hdr_pos[1])]
        g.tallest_component_mm     = tallest_comp
        g.depth_breakdown = {
            "floor_thickness_mm": BOTTOM_FLOOR,
            "standoff_height_mm": STANDOFF_HEIGHT,
            "host_pcb_thickness_mm": bt,
            "gpio_header_mated_gap_mm": mated_gap,
            "hat_pcb_thickness_mm": bt,
            "above_hat_pcb_mm": above_hat_pcb,
            "above_hat_terms": {
                "gpio_header_above_mm": hat_above,
                "tallest_component_mm": tallest_comp,
                "component_clearance_mm": COMPONENT_CLEARANCE,
                "rule": "max(header_above, tallest_component) + clearance",
            },
            "lid_thickness_mm": LID_THICKNESS,
            "total_mm": g.shell_depth_mm,
        }

        header_variant = self.s.get("gpio_header_variant", "standard_11mm")
        g.assembly_notes.append(
            f"Shell envelope: {g.shell_width_mm} × {g.shell_height_mm} × {g.shell_depth_mm} mm"
        )
        g.assembly_notes.append(
            f"Header variant: '{header_variant}'  "
            f"mated gap={mated_gap} mm  "
            f"tallest above HAT={round(above_hat_pcb - COMPONENT_CLEARANCE, 1)} mm  "
            f"(+{COMPONENT_CLEARANCE} mm clearance)"
        )

    # -----------------------------------------------------------------------
    # Step 2: PCB placement offset
    # -----------------------------------------------------------------------

    def _compute_pcb_placement(self, g: ShellGeometry):
        g.pcb_offset_x     = WALL_THICKNESS + PCB_CLEARANCE
        g.pcb_offset_y     = WALL_THICKNESS + PCB_CLEARANCE
        g.pcb_z_from_floor = BOTTOM_FLOOR + STANDOFF_HEIGHT

    # -----------------------------------------------------------------------
    # Step 3: display cutout in lid
    # -----------------------------------------------------------------------

    def _compute_display_cutout(self, g: ShellGeometry):
        dw = self._f("display_width_mm")
        dh = self._f("display_height_mm")
        bw = self._f("board_width_mm")
        bh = self._f("board_height_mm")

        if dw == 0 or dh == 0:
            return  # no display

        # Display is typically centred on board (Waveshare HATs: adjust for joystick side)
        # Waveshare 1.3" HAT: display is offset toward the GPIO header side
        vendor = self.s.get("vendor", "").lower()
        dc_mm = self.s.get("display_center_mm")
        if dc_mm:
            # Measured layout (photo, 2026-12-25): joystick left, screen center, keys right
            disp_cx_on_board, disp_cy_on_board = dc_mm[0], dc_mm[1]
        elif "waveshare" in vendor or self.s.get("controller_ic", "") in ("ST7789", "ST7735"):
            disp_cx_on_board = bw * 0.33
            disp_cy_on_board = bh / 2.0
        else:
            disp_cx_on_board = bw / 2.0
            disp_cy_on_board = bh / 2.0

        # Map board coord → shell inner coord → shell outer coord
        inner_cx = g.pcb_offset_x + disp_cx_on_board
        inner_cy = g.pcb_offset_y + disp_cy_on_board

        # Cutout = display active area minus bezel
        cutout_w = dw - 2 * DISPLAY_BEZEL
        cutout_h = dh - 2 * DISPLAY_BEZEL

        g.display_cutout = Rect(
            x=round(inner_cx - cutout_w / 2, 3),
            y=round(inner_cy - cutout_h / 2, 3),
            w=round(cutout_w, 3),
            h=round(cutout_h, 3),
            depth=round(LID_THICKNESS + DISPLAY_RECESS_DEPTH, 3),
        )

        g.assembly_notes.append(
            f"Display cutout: {g.display_cutout.w}×{g.display_cutout.h} mm "
            f"at ({g.display_cutout.x},{g.display_cutout.y}) recess {g.display_cutout.depth} mm"
        )

    # -----------------------------------------------------------------------
    # Step 4: display optics math (pixel pitch, PPI, diagonal)
    # -----------------------------------------------------------------------

    def _compute_display_optics(self, g: ShellGeometry):
        rw  = self._i("resolution_w")
        rh  = self._i("resolution_h")
        dw  = self._f("display_width_mm")
        dh  = self._f("display_height_mm")
        dia = self._f("display_diagonal_inch")

        if dw and dh:
            g.display_diagonal_mm = round(math.sqrt(dw**2 + dh**2), 4)

        if dw and rw:
            g.pixel_pitch_mm = round(dw / rw, 6)

        if dia and rw and rh:
            diag_px = math.sqrt(rw**2 + rh**2)
            g.ppi   = round(diag_px / dia, 2)
        elif g.display_diagonal_mm and rw and rh:
            diag_px = math.sqrt(rw**2 + rh**2)
            g.ppi   = round(diag_px / (g.display_diagonal_mm / 25.4), 2)

        if g.ppi:
            g.assembly_notes.append(
                f"Display optics: {rw}×{rh}px  |  pitch={g.pixel_pitch_mm} mm  |  {g.ppi} PPI"
            )

    # -----------------------------------------------------------------------
    # Step 5: mounting boss geometry
    # -----------------------------------------------------------------------

    def _compute_mounting_bosses(self, g: ShellGeometry):
        hole_d   = self._f("mounting_hole_diameter_mm", STANDOFF_HOLE_D)
        positions = self.s.get("mounting_hole_positions_mm", [])

        if not positions:
            # Autogenerate corners
            bw = self._f("board_width_mm")
            bh = self._f("board_height_mm")
            margin = 3.5
            positions = [
                (margin, margin),
                (bw - margin, margin),
                (margin, bh - margin),
                (bw - margin, bh - margin),
            ]

        for px, py in positions:
            # Map PCB-local coord → shell coord
            sx = round(g.pcb_offset_x + px, 3)
            sy = round(g.pcb_offset_y + py, 3)
            g.mounting_bosses.append(
                Circle(cx=sx, cy=sy, r=round(STANDOFF_OD / 2, 3), depth=STANDOFF_HEIGHT)
            )

        g.assembly_notes.append(
            f"{len(g.mounting_bosses)} mounting bosses, Ø{STANDOFF_OD} mm OD, "
            f"Ø{hole_d} mm through-hole, H={STANDOFF_HEIGHT} mm"
        )

    # -----------------------------------------------------------------------
    # Step 6: button apertures
    # -----------------------------------------------------------------------

    def _compute_button_apertures(self, g: ShellGeometry):
        buttons = self.s.get("button_positions_mm", [])
        # Standard tactile button cap diameter ~4 mm + clearance
        btn_cap_r = 2.0 + BUTTON_APERTURE_CLEAR

        for entry in buttons:
            bx, by = entry[0], entry[1]
            label   = entry[2] if len(entry) > 2 else ""
            sx = round(g.pcb_offset_x + bx, 3)
            sy = round(g.pcb_offset_y + by, 3)
            c = Circle(cx=sx, cy=sy, r=btn_cap_r, depth=LID_THICKNESS)
            c.w, c.h = 7.0, 4.0  # rectangular tact switch (photo), not round cap
            g.button_apertures.append(c)

        if g.button_apertures:
            g.assembly_notes.append(
                f"{len(g.button_apertures)} button apertures, Ø{btn_cap_r*2:.1f} mm each"
            )

    # -----------------------------------------------------------------------
    # Step 7: joystick aperture
    # -----------------------------------------------------------------------

    def _compute_joystick_aperture(self, g: ShellGeometry):
        jc = self.s.get("joystick_center_mm")
        jd = self._f("joystick_diameter_mm", 0.0)

        if jc and jd:
            jx, jy = jc[0], jc[1]
            # Map to shell coord
            sx = round(g.pcb_offset_x + jx, 3)
            sy = round(g.pcb_offset_y + jy, 3)
            g.joystick_aperture = Circle(
                cx=sx, cy=sy,
                r=round(jd / 2 + BUTTON_APERTURE_CLEAR, 3),
                depth=LID_THICKNESS
            )
            g.assembly_notes.append(
                f"Joystick aperture: Ø{jd + 2*BUTTON_APERTURE_CLEAR:.1f} mm "
                f"at ({sx},{sy})"
            )

    def _compute_port_apertures(self, g: ShellGeometry):
        # Boards without a display (Pi/Pico) still need visible cutouts:
        # front-wall port slots + lid GPIO access window.
        if g.display_cutout.w > 0:
            # HAT build: Pi underneath still needs port access
            # top edge (y=shell height): micro-USB x2 left, mini-HDMI right of them
            # right edge (key side): microSD slot
            g.port_apertures.append(Rect(x=6.0,y=g.shell_height_mm-2.0,w=9.0,h=5.0,depth=5.0))
            g.port_apertures.append(Rect(x=17.0,y=g.shell_height_mm-2.0,w=9.0,h=5.0,depth=5.0))
            g.port_apertures.append(Rect(x=28.0,y=g.shell_height_mm-2.0,w=12.0,h=5.0,depth=5.0))
            g.port_apertures.append(Rect(x=g.shell_width_mm-2.0,y=g.shell_height_mm/2-6.5,w=13.0,h=3.0,depth=3.0))
            g.assembly_notes.append("Pi port access: micro-USB x2 + mini-HDMI top, microSD key side")
            return
        bw = self._f("board_width_mm")
        slots = [("ethernet",16,14),("usb-a",14,8),("usb-a",14,8),("hdmi",16,7),("power",10,6)] if bw>=80 else \
                [("micro-usb",9,5),("micro-usb",9,5),("mini-hdmi",12,5),("microsd",13,3)] if bw>=60 else \
                [("micro-usb",9,5)]
        x = g.pcb_offset_x + 4
        for name,w,h in slots:
            if x + w > g.shell_width_mm - 4: break
            g.port_apertures.append(Rect(x=round(x,2), y=0, w=w, h=h, depth=h))
            x += w + 4
        cols = int(self.s.get("gpio_cols",20) or 20)
        gw = cols*2.54+4
        g.gpio_window = Rect(x=round(g.pcb_offset_x+5,2), y=round(g.pcb_offset_y+1,2),
                             w=round(gw,2), h=9.0, depth=9.0)
        g.assembly_notes.append(f"{len(g.port_apertures)} front port cutouts + GPIO lid window {gw:.0f}x9 mm")

    # -----------------------------------------------------------------------
    # Step 8: snap-fit ledge positions
    # -----------------------------------------------------------------------

    def _compute_snap_fits(self, g: ShellGeometry):
        # 1 snap per long side, 2 per short side for rectangular shells
        sw = g.shell_width_mm
        sh = g.shell_height_mm

        positions = [
            Point2D(sw / 2,            0),             # bottom midpoint
            Point2D(sw / 2,            sh),             # top midpoint
            Point2D(0,                 sh / 3),         # left lower
            Point2D(0,                 2 * sh / 3),     # left upper
            Point2D(sw,                sh / 3),         # right lower
            Point2D(sw,                2 * sh / 3),     # right upper
        ]
        g.snap_fit_positions = [
            Point2D(round(p.x, 3), round(p.y, 3)) for p in positions
        ]
        g.assembly_notes.append(
            f"{len(g.snap_fit_positions)} snap-fit tabs  "
            f"(depth={SNAP_FIT_DEPTH} mm, height={SNAP_FIT_HEIGHT} mm)"
        )

    # -----------------------------------------------------------------------
    # Step 9: structural ribs
    # -----------------------------------------------------------------------

    def _compute_ribs(self, g: ShellGeometry):
        sw = g.shell_width_mm
        sh = g.shell_height_mm
        sd = g.shell_depth_mm

        # Horizontal ribs (span X axis)
        y = WALL_THICKNESS + RIB_SPACING
        while y < sh - WALL_THICKNESS:
            g.ribs.append(Rect(
                x=WALL_THICKNESS,
                y=round(y, 3),
                w=round(sw - 2 * WALL_THICKNESS, 3),
                h=RIB_THICKNESS,
                depth=round(sd * 0.6, 3),  # ribs go 60% of internal depth
            ))
            y += RIB_SPACING

        # Vertical ribs (span Y axis)
        x = WALL_THICKNESS + RIB_SPACING
        while x < sw - WALL_THICKNESS:
            g.ribs.append(Rect(
                x=round(x, 3),
                y=WALL_THICKNESS,
                w=RIB_THICKNESS,
                h=round(sh - 2 * WALL_THICKNESS, 3),
                depth=round(sd * 0.6, 3),
            ))
            x += RIB_SPACING

        if g.ribs:
            g.assembly_notes.append(
                f"{len(g.ribs)} internal ribs (t={RIB_THICKNESS} mm, spacing≤{RIB_SPACING} mm)"
            )

    # -----------------------------------------------------------------------
    # Step 10: compile all assembly notes into geometry
    # -----------------------------------------------------------------------

    def _generate_assembly_notes(self, g: ShellGeometry):
        # Notes are already appended inline by each step above.
        # This method serves as a final hook for any cross-step notes.
        vendor = self.s.get("vendor", "")
        ic     = self.s.get("controller_ic", "")
        if "waveshare" in str(vendor).lower() or ic in ("ST7789", "ST7735"):
            g.assembly_notes.append(
                "Waveshare HAT: GPIO 2×20 header forces 2.54 mm pitch constraint — "
                "do not reduce standoff height below GPIO header stack."
            )

    # -----------------------------------------------------------------------
    # Step 11: fit / tolerance warnings
    #
    # Every rule below is derived only from geometry/spec numbers and the
    # existing module constants (WALL_THICKNESS, STANDOFF_OD, PCB_CLEARANCE,
    # COMPONENT_CLEARANCE) — no new thresholds are invented:
    #  1. Display present but cutout width/height <= 0 (display no larger
    #     than twice the bezel lip).
    #  2. A button aperture circle overlaps the display cutout rectangle.
    #  3. The joystick aperture circle overlaps the display cutout rectangle.
    #  4. A button or joystick aperture extends outside the shell envelope.
    #  5. A mounting boss is closer to a shell edge than boss radius +
    #     WALL_THICKNESS (the boss would break through the wall).
    #  6. The header mated gap accounts for more than half the total shell
    #     depth (depth is header-dominated; a lower-profile header would
    #     shrink the shell more than any other change).
    #  7. The tallest component is taller than the header housing above the
    #     HAT PCB, so the component — not the header — sets lid clearance.
    # -----------------------------------------------------------------------

    @staticmethod
    def _circle_rect_overlap(cx, cy, r, rect) -> bool:
        if not rect or rect.w <= 0 or rect.h <= 0:
            return False
        nearest_x = max(rect.x, min(cx, rect.x + rect.w))
        nearest_y = max(rect.y, min(cy, rect.y + rect.h))
        return (cx - nearest_x) ** 2 + (cy - nearest_y) ** 2 < r ** 2

    def _compute_warnings(self, g: ShellGeometry):
        w = []
        dw = self._f("display_width_mm")
        dh = self._f("display_height_mm")
        if (dw or dh) and (g.display_cutout.w <= 0 or g.display_cutout.h <= 0):
            w.append(
                "Display cutout is not positive: display "
                f"{dw}×{dh} mm minus 2×{DISPLAY_BEZEL} mm bezel gives "
                f"{g.display_cutout.w}×{g.display_cutout.h} mm."
            )
        for i, b in enumerate(g.button_apertures):
            if self._circle_rect_overlap(b.cx, b.cy, b.r, g.display_cutout):
                w.append(f"Button aperture {i + 1} at ({b.cx},{b.cy}) overlaps the display cutout.")
            if b.cx - b.r < 0 or b.cy - b.r < 0 or b.cx + b.r > g.shell_width_mm or b.cy + b.r > g.shell_height_mm:
                w.append(f"Button aperture {i + 1} at ({b.cx},{b.cy}) extends outside the shell envelope.")
        joy = g.joystick_aperture
        if joy and joy.r > 0:
            if self._circle_rect_overlap(joy.cx, joy.cy, joy.r, g.display_cutout):
                w.append(f"Joystick aperture at ({joy.cx},{joy.cy}) overlaps the display cutout.")
            if joy.cx - joy.r < 0 or joy.cy - joy.r < 0 or joy.cx + joy.r > g.shell_width_mm or joy.cy + joy.r > g.shell_height_mm:
                w.append(f"Joystick aperture at ({joy.cx},{joy.cy}) extends outside the shell envelope.")
        boss_r = STANDOFF_OD / 2
        for boss in g.mounting_bosses:
            edge = min(boss.cx, boss.cy, g.shell_width_mm - boss.cx, g.shell_height_mm - boss.cy)
            if edge < boss_r + WALL_THICKNESS:
                w.append(
                    f"Mounting boss at ({boss.cx},{boss.cy}) is {round(edge, 2)} mm from a shell edge, "
                    f"less than boss radius + wall thickness ({boss_r + WALL_THICKNESS} mm)."
                )
        if g.shell_depth_mm and g.gpio_header_mated_gap_mm > 0.5 * g.shell_depth_mm:
            w.append(
                f"Shell depth is header-dominated: mated gap {g.gpio_header_mated_gap_mm} mm is "
                f"more than half of the {g.shell_depth_mm} mm total depth."
            )
        if g.tallest_component_mm > g.gpio_header_above_mm:
            w.append(
                f"Tallest component ({g.tallest_component_mm} mm) is taller than the header above the "
                f"HAT PCB ({g.gpio_header_above_mm} mm), so the component sets lid clearance "
                f"(+{COMPONENT_CLEARANCE} mm clearance)."
            )
        g.warnings = w

    # -----------------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------------

    def _f(self, key: str, default: float = 0.0) -> float:
        return float(self.s.get(key, default) or default)

    def _i(self, key: str, default: int = 0) -> int:
        return int(self.s.get(key, default) or default)


# ---------------------------------------------------------------------------
# Standalone utility: Waveshare HAT math summary
# ---------------------------------------------------------------------------

def waveshare_hat_math_summary(hat_key: str = "1.3inch_lcd_hat") -> dict:
    """
    Returns a full mathematical breakdown of a Waveshare LCD HAT's
    critical dimensions for 3D shell design.

    Delegates ALL geometry to DimensionMath.compute() — this function used
    to carry a third, simplified depth formula (20.4 mm for the 1.3" HAT);
    the canonical DimensionMath total (32.0 mm for the standard header)
    is the only depth now reported anywhere.
    """
    from crawler.device_crawler import WAVESHARE_LCD_HATS
    data = WAVESHARE_LCD_HATS.get(hat_key, {})
    if not data:
        return {"error": f"Unknown HAT key: {hat_key}"}

    spec = dict(data)
    spec["vendor"] = "waveshare"
    geom = DimensionMath(spec).compute()
    import dataclasses
    gd = dataclasses.asdict(geom)

    rw  = data.get("resolution_w", 0)
    rh  = data.get("resolution_h", 0)
    dw  = data.get("display_width_mm", 0)
    dh  = data.get("display_height_mm", 0)
    dia = data.get("display_diagonal_inch", 0)
    bw  = data.get("board_width_mm", 0)
    bh  = data.get("board_height_mm", 0)

    dc = geom.display_cutout
    return {
        "model": data.get("model"),
        "geometry": gd,
        "pcb": {
            "width_mm":       bw,
            "height_mm":      bh,
            "thickness_mm":   data.get("board_thickness_mm", 1.6),
        },
        "display": {
            "diagonal_inch":   dia,
            "diagonal_mm":     geom.display_diagonal_mm,
            "active_area_mm":  f"{dw} × {dh}",
            "resolution_px":   f"{rw} × {rh}",
            "pixel_pitch_mm":  geom.pixel_pitch_mm,
            "ppi":             geom.ppi,
        },
        "shell_envelope": {
            "width_mm":  geom.shell_width_mm,
            "height_mm": geom.shell_height_mm,
            "depth_mm":  geom.shell_depth_mm,
            "depth_breakdown": geom.depth_breakdown,
        },
        "lid_display_cutout": {
            "width_mm":          dc.w,
            "height_mm":         dc.h,
            "center_on_shell_mm": (round(dc.x + dc.w / 2, 3), round(dc.y + dc.h / 2, 3)),
            "recess_depth_mm":   DISPLAY_RECESS_DEPTH,
        },
        "mounting": {
            "standoff_od_mm":     STANDOFF_OD,
            "standoff_hole_mm":   STANDOFF_HOLE_D,
            "standoff_height_mm": STANDOFF_HEIGHT,
            "count":              len(data.get("mounting_hole_positions_mm", [])),
        },
        "gpio": {
            "pitch_mm":  data.get("gpio_header_pitch_mm", 2.54),
            "rows":      data.get("gpio_rows", 2),
            "cols":      data.get("gpio_cols", 20),
            "total_pins": data.get("gpio_rows", 2) * data.get("gpio_cols", 20),
        },
        "warnings": geom.warnings,
        "formulas_used": {
            "pixel_pitch":  "display_width_mm / resolution_w",
            "ppi":          "sqrt(res_w^2 + res_h^2) / display_diagonal_inch (canonical PPI definition)",
            "diag_mm":      "sqrt(display_width_mm^2 + display_height_mm^2)",
            "shell_width":  "board_width + 2*PCB_CLEARANCE + 2*WALL_THICKNESS",
            "shell_height": "board_height + 2*PCB_CLEARANCE + 2*WALL_THICKNESS",
            "shell_depth":  "floor + standoff + host_pcb + header_mated_gap + hat_pcb + max(header_above, tallest_component) + component_clearance + lid (see depth_breakdown)",
            "cutout_w":     "display_width_mm - 2*DISPLAY_BEZEL",
            "cutout_h":     "display_height_mm - 2*DISPLAY_BEZEL",
        },
    }
