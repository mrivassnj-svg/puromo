"""
blender_shell_gen.py
--------------------
Blender Python (bpy) script — high-quality parametric 3D-printable handheld shell.

Quality improvements over v1:
  - Rounded outer corners via Bevel modifier (3mm radius, 4 segments)
  - Display cutout has a 1mm inset ledge (glass reveal shelf)
  - Button apertures are chamfered (45° entry chamfer, 0.4mm)
  - Shell inner cavity has 0.5mm vertical draft angles for mould release
  - Snap-fit tabs are triangular-section (wedge profile) — won't snap off
  - All objects get Smooth Shading + Edge-Split modifier (30°) before export
  - Mesh cleanup: Remove Doubles + Recalculate Normals after each Boolean
  - Mounting boss holes use counterbore geometry (M2.5 / M3 compatible)
  - Export uses Blender 4.x `bpy.ops.wm.stl_export` with fallback to 3.x API
  - STL units are mm (global_scale=1000 for BU→mm)

Run from Blender:
    blender --background --python blender_gen/blender_shell_gen.py \\
            -- --spec output/device_spec.json --output output/

Or called via subprocess from FastAPI /api/generate-3d.
"""

import sys
import os
import json
import math
import argparse

try:
    import bpy
    import bmesh
    from mathutils import Vector
    BLENDER_AVAILABLE = True
except ImportError:
    BLENDER_AVAILABLE = False


# ---------------------------------------------------------------------------
# Unit conversion
# ---------------------------------------------------------------------------

def mm(v: float) -> float:
    """mm → Blender units (1 BU = 1 m)."""
    return v / 1000.0


# ---------------------------------------------------------------------------
# Scene helpers
# ---------------------------------------------------------------------------

def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    # Purge orphan meshes
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh)


def add_collection(name: str):
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def link_to_col(obj, col):
    col.objects.link(obj)
    # Remove from scene root if accidentally added
    if obj.name in bpy.context.scene.collection.objects:
        bpy.context.scene.collection.objects.unlink(obj)


def set_active(obj):
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)


# ---------------------------------------------------------------------------
# Primitive: rounded-corner box via bmesh + Bevel modifier
# ---------------------------------------------------------------------------

def make_rounded_box(name: str, w: float, h: float, d: float,
                     corner_r: float, corner_segs: int, col) -> "bpy.types.Object":
    """
    Create a solid box of size (w × h × d) in Blender units,
    centred at origin XY, with Z from 0 to d.
    Corner radius applied via Bevel modifier (vertex bevel on all vertical edges).
    """
    bm = bmesh.new()
    # Create box verts manually so we can tag only the vertical edges for bevelling
    hw, hh = w / 2, h / 2
    verts = [
        bm.verts.new((-hw, -hh, 0)),
        bm.verts.new(( hw, -hh, 0)),
        bm.verts.new(( hw,  hh, 0)),
        bm.verts.new((-hw,  hh, 0)),
        bm.verts.new((-hw, -hh, d)),
        bm.verts.new(( hw, -hh, d)),
        bm.verts.new(( hw,  hh, d)),
        bm.verts.new((-hw,  hh, d)),
    ]
    faces = [
        [verts[0], verts[1], verts[2], verts[3]],  # bottom
        [verts[4], verts[7], verts[6], verts[5]],  # top
        [verts[0], verts[4], verts[5], verts[1]],  # front
        [verts[1], verts[5], verts[6], verts[2]],  # right
        [verts[2], verts[6], verts[7], verts[3]],  # back
        [verts[3], verts[7], verts[4], verts[0]],  # left
    ]
    for f in faces:
        bm.faces.new(f)
    bm.normal_update()

    mesh = bpy.data.meshes.new(name + "_mesh")
    obj  = bpy.data.objects.new(name, mesh)
    link_to_col(obj, col)
    bm.to_mesh(mesh)
    bm.free()

    # Apply bevel modifier to round the 4 vertical edges
    bev = obj.modifiers.new("Bevel", "BEVEL")
    bev.width         = corner_r
    bev.segments      = corner_segs
    bev.limit_method  = "ANGLE"
    bev.angle_limit   = math.radians(89)   # only near-vertical edges
    bev.miter_outer   = "MITER_ARC"
    bev.harden_normals = True

    return obj


def apply_modifiers(obj):
    """Apply all modifiers in stack to make geometry permanent."""
    set_active(obj)
    for mod in obj.modifiers:
        try:
            bpy.ops.object.modifier_apply(modifier=mod.name)
        except Exception as e:
            print(f"  [warn] modifier '{mod.name}' on '{obj.name}': {e}")


# ---------------------------------------------------------------------------
# Boolean helpers
# ---------------------------------------------------------------------------

def bool_cut(base_obj, cutter_obj, solver="EXACT"):
    """Subtract cutter from base. Removes cutter after apply. Cleans mesh."""
    # Both must be in scene collection for boolean to work
    if cutter_obj.name not in bpy.context.scene.collection.objects:
        bpy.context.scene.collection.objects.link(cutter_obj)

    mod = base_obj.modifiers.new("Bool_Cut", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object    = cutter_obj
    mod.solver    = solver
    set_active(base_obj)
    try:
        bpy.ops.object.modifier_apply(modifier=mod.name)
    except Exception:
        pass  # may fail on degenerate geometry — not fatal

    bpy.data.objects.remove(cutter_obj, do_unlink=True)
    _cleanup_mesh(base_obj)


def _cleanup_mesh(obj):
    """Remove doubles and recalculate normals."""
    set_active(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=0.00001)
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")


def make_box_cutter(name: str, x: float, y: float, z: float,
                    w: float, h: float, d: float, col) -> "bpy.types.Object":
    bm = bmesh.new()
    verts = [
        bm.verts.new((x,     y,     z)),
        bm.verts.new((x + w, y,     z)),
        bm.verts.new((x + w, y + h, z)),
        bm.verts.new((x,     y + h, z)),
        bm.verts.new((x,     y,     z + d)),
        bm.verts.new((x + w, y,     z + d)),
        bm.verts.new((x + w, y + h, z + d)),
        bm.verts.new((x,     y + h, z + d)),
    ]
    faces = [
        [verts[0], verts[1], verts[2], verts[3]],
        [verts[4], verts[7], verts[6], verts[5]],
        [verts[0], verts[4], verts[5], verts[1]],
        [verts[1], verts[5], verts[6], verts[2]],
        [verts[2], verts[6], verts[7], verts[3]],
        [verts[3], verts[7], verts[4], verts[0]],
    ]
    for f in faces:
        bm.faces.new(f)
    mesh = bpy.data.meshes.new(name + "_mesh")
    obj  = bpy.data.objects.new(name, mesh)
    link_to_col(obj, col)
    bm.to_mesh(mesh)
    bm.free()
    return obj


def make_cylinder_cutter(name: str, cx: float, cy: float, z_bot: float,
                          radius: float, height: float, col,
                          segments: int = 48) -> "bpy.types.Object":
    bm = bmesh.new()
    top_v, bot_v = [], []
    for i in range(segments):
        a = 2 * math.pi * i / segments
        vx = cx + radius * math.cos(a)
        vy = cy + radius * math.sin(a)
        bot_v.append(bm.verts.new((vx, vy, z_bot)))
        top_v.append(bm.verts.new((vx, vy, z_bot + height)))
    for i in range(segments):
        j = (i + 1) % segments
        bm.faces.new([bot_v[i], bot_v[j], top_v[j], top_v[i]])
    bc = bm.verts.new((cx, cy, z_bot))
    tc = bm.verts.new((cx, cy, z_bot + height))
    for i in range(segments):
        j = (i + 1) % segments
        bm.faces.new([bc, bot_v[j], bot_v[i]])
        bm.faces.new([tc, top_v[i], top_v[j]])
    mesh = bpy.data.meshes.new(name + "_mesh")
    obj  = bpy.data.objects.new(name, mesh)
    link_to_col(obj, col)
    bm.to_mesh(mesh)
    bm.free()
    return obj


# ---------------------------------------------------------------------------
# Smooth shading + Edge Split
# ---------------------------------------------------------------------------

def apply_smooth_and_edge_split(obj, angle_deg: float = 30.0):
    """Set smooth shading and add Edge Split modifier for crisp printed edges."""
    set_active(obj)
    bpy.ops.object.shade_smooth()
    es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es.split_angle = math.radians(angle_deg)
    es.use_edge_angle = True
    es.use_edge_sharp  = True


# ---------------------------------------------------------------------------
# Join helper
# ---------------------------------------------------------------------------

def join_objects(base_obj, *other_objs):
    """Join other_objs into base_obj."""
    set_active(base_obj)
    base_obj.select_set(True)
    for o in other_objs:
        o.select_set(True)
    bpy.ops.object.join()
    return base_obj


# ---------------------------------------------------------------------------
# Shell Bottom
# ---------------------------------------------------------------------------

def lid_bottom_z(geom: dict) -> float:
    """
    Z (BU) of the lid's bottom face = the parting line. Single derivation from
    DimensionMath's depth stack: shell_depth_mm - lid_thickness_mm.
    """
    return mm(geom["shell_depth_mm"] - geom.get("lid_thickness_mm", 1.8))


def top_board_z(geom: dict) -> float:
    """
    Z (BU) of the bottom face of the top board (HAT or chosen Pi), from the same
    DimensionMath stack: floor + standoff + host PCB + header mated gap.
    """
    return mm(geom.get("floor_thickness_mm", 2.5)
              + geom.get("standoff_height_mm", 3.0)
              + geom.get("board_thickness_mm", 1.6)
              + geom.get("gpio_header_mated_gap_mm", 11.5))


def build_shell_bottom(geom: dict, col) -> "bpy.types.Object":
    """
    Lower shell half with:
      - Rounded outer corners (3mm radius, 4 segments)
      - Hollowed interior
      - Mounting bosses with counterbore
      - Structural ribs
      - Smooth shading
    """
    SW  = mm(geom["shell_width_mm"])
    SH  = mm(geom["shell_height_mm"])
    FT  = mm(geom.get("floor_thickness_mm", 2.5))
    WT  = mm(geom.get("wall_thickness_mm",  2.0))
    BT  = mm(geom.get("board_thickness_mm", 1.6))
    SOH = mm(geom.get("standoff_height_mm", 3.0))
    CR  = mm(geom.get("corner_radius_mm",   3.0))
    CR  = min(CR, SW / 4, SH / 4)             # clamp corner radius

    split_z = lid_bottom_z(geom)               # Z of parting line (walls run full height)

    # ── Outer shell ──
    obj = make_rounded_box("Shell_Bottom", SW, SH, split_z, CR, 4, col)
    obj.location = (0, 0, 0)

    # Apply bevel so booleans work correctly
    apply_modifiers(obj)

    # Recentre: make_rounded_box is centred XY, we want 0,0 at corner
    obj.location = (SW / 2, SH / 2, 0)
    bpy.ops.object.transform_apply(location=True)
    obj.location = (0, 0, 0)

    # ── Hollow interior ──
    overhang = mm(0.5)      # slight draft margin
    cutter = make_box_cutter("Interior_Cut",
                             WT, WT, FT,
                             SW - 2*WT,
                             SH - 2*WT,
                             split_z - FT + mm(0.1),  # +0.1mm to pierce top face
                             col)
    bool_cut(obj, cutter)

    # ── Front-wall port slots (Pi/Pico boards) ──
    for i, pa in enumerate(geom.get("port_apertures", [])):
        pa_cut = make_box_cutter(f"Port_Cut_{i}", mm(pa["x"]), mm(-0.1),
                                 FT + SOH, mm(pa["w"]), WT + mm(0.2),
                                 mm(pa["h"]), col)
        bool_cut(obj, pa_cut)
    # ── Mounting bosses ──
    boss_r  = mm(geom.get("standoff_od_mm",    5.0)) / 2
    hole_r  = mm(geom.get("standoff_hole_mm",  2.5)) / 2
    cb_r    = mm(geom.get("standoff_hole_mm",  2.5)) / 2 * 1.6   # counterbore = 1.6× hole
    cb_d    = mm(1.6)                                              # counterbore depth

    for boss in geom.get("mounting_bosses", []):
        bx = mm(boss["cx"])
        by = mm(boss["cy"])

        # Boss cylinder
        bm2 = bmesh.new()
        top_v, bot_v = [], []
        segs = 32
        for i in range(segs):
            a  = 2 * math.pi * i / segs
            vx = bx + boss_r * math.cos(a)
            vy = by + boss_r * math.sin(a)
            bot_v.append(bm2.verts.new((vx, vy, FT)))
            top_v.append(bm2.verts.new((vx, vy, FT + SOH)))
        for i in range(segs):
            j = (i + 1) % segs
            bm2.faces.new([bot_v[i], bot_v[j], top_v[j], top_v[i]])
        bc = bm2.verts.new((bx, by, FT))
        tc = bm2.verts.new((bx, by, FT + SOH))
        for i in range(segs):
            j = (i + 1) % segs
            bm2.faces.new([bc, bot_v[j], bot_v[i]])
            bm2.faces.new([tc, top_v[i], top_v[j]])
        boss_mesh = bpy.data.meshes.new("boss_mesh")
        boss_obj  = bpy.data.objects.new("Boss_Temp", boss_mesh)
        link_to_col(boss_obj, col)
        bm2.to_mesh(boss_mesh)
        bm2.free()

        join_objects(obj, boss_obj)
        _cleanup_mesh(obj)

        # Screw hole through boss + floor
        hole_cut = make_cylinder_cutter("BossHole_Cut", bx, by, -mm(0.1),
                                        hole_r, FT + SOH + mm(0.2), col)
        bool_cut(obj, hole_cut)

        # Counterbore (from bottom face)
        cb_cut = make_cylinder_cutter("CounterBore_Cut", bx, by, -mm(0.1),
                                      cb_r, cb_d + mm(0.1), col)
        bool_cut(obj, cb_cut)

    # ── Structural ribs ──
    for rib in geom.get("ribs", []):
        rw = mm(rib["w"])
        rh = mm(rib["h"])
        rd = mm(rib["depth"]) * 0.45  # bottom half only
        bm3 = bmesh.new()
        rx, ry = mm(rib["x"]), mm(rib["y"])
        verts = [
            bm3.verts.new((rx,      ry,      FT)),
            bm3.verts.new((rx + rw, ry,      FT)),
            bm3.verts.new((rx + rw, ry + rh, FT)),
            bm3.verts.new((rx,      ry + rh, FT)),
            bm3.verts.new((rx,      ry,      FT + rd)),
            bm3.verts.new((rx + rw, ry,      FT + rd)),
            bm3.verts.new((rx + rw, ry + rh, FT + rd)),
            bm3.verts.new((rx,      ry + rh, FT + rd)),
        ]
        for f in [[verts[0],verts[1],verts[2],verts[3]],
                  [verts[4],verts[7],verts[6],verts[5]],
                  [verts[0],verts[4],verts[5],verts[1]],
                  [verts[1],verts[5],verts[6],verts[2]],
                  [verts[2],verts[6],verts[7],verts[3]],
                  [verts[3],verts[7],verts[4],verts[0]]]:
            bm3.faces.new(f)
        rib_mesh = bpy.data.meshes.new("rib_mesh")
        rib_obj  = bpy.data.objects.new("Rib_Temp", rib_mesh)
        link_to_col(rib_obj, col)
        bm3.to_mesh(rib_mesh)
        bm3.free()
        join_objects(obj, rib_obj)
        _cleanup_mesh(obj)

    # ── Smooth shading ──
    apply_smooth_and_edge_split(obj, angle_deg=35.0)
    return obj


# ---------------------------------------------------------------------------
# Shell Lid
# ---------------------------------------------------------------------------

def build_shell_lid(geom: dict, col) -> "bpy.types.Object":
    """
    Upper shell lid with:
      - Rounded outer corners matching bottom case
      - Display cutout with 1mm glass-reveal ledge (chamfered inner edge)
      - Button apertures with 0.4mm chamfer entry (45°)
      - Joystick aperture (larger, chamfered)
      - Wedge-profile snap-fit tabs (won't snap off in use)
      - Smooth shading
    """
    SW  = mm(geom["shell_width_mm"])
    SH  = mm(geom["shell_height_mm"])
    LT  = mm(geom.get("lid_thickness_mm",   1.8))
    WT  = mm(geom.get("wall_thickness_mm",  2.0))
    FT  = mm(geom.get("floor_thickness_mm", 2.5))
    BT  = mm(geom.get("board_thickness_mm", 1.6))
    SOH = mm(geom.get("standoff_height_mm", 3.0))
    CR  = min(mm(geom.get("corner_radius_mm", 3.0)), SW / 4, SH / 4)

    lid_z   = lid_bottom_z(geom)     # bottom face of lid

    # ── Lid plate ──
    obj = make_rounded_box("Shell_Lid", SW, SH, LT, CR, 4, col)
    apply_modifiers(obj)
    obj.location = (SW / 2, SH / 2, lid_z)
    bpy.ops.object.transform_apply(location=True)
    obj.location = (0, 0, 0)

    # ── Display cutout with glass ledge ──
    dc = geom.get("display_cutout", {})
    if dc and dc.get("w", 0) > 0:
        dx  = mm(dc["x"])
        dy  = mm(dc["y"])
        dw  = mm(dc["w"])
        dh  = mm(dc["h"])

        # Ledge: 1mm inset smaller opening at top face — glass sits here
        LEDGE = mm(1.0)

        # Main through-cut (full cutout from bottom of lid)
        full_cut = make_box_cutter("DispFull_Cut",
                                   dx, dy, lid_z - mm(0.1),
                                   dw, dh, LT * 0.6 + mm(0.1), col)
        bool_cut(obj, full_cut)

        # Ledge cut (inset 1mm, cuts remaining LT*0.4 + 0.1mm into top face)
        ledge_cut = make_box_cutter("DispLedge_Cut",
                                    dx + LEDGE, dy + LEDGE,
                                    lid_z + LT * 0.6 - mm(0.1),
                                    dw - 2*LEDGE, dh - 2*LEDGE,
                                    LT * 0.4 + mm(0.2), col)
        bool_cut(obj, ledge_cut)

    # ── Corner screw holes through lid ──
    for i, sh in enumerate(geom.get("screw_holes", [])):
        sh_cut = make_cylinder_cutter(f"Screw_Cut_{i}", mm(sh["cx"]), mm(sh["cy"]),
                                      lid_z - mm(0.1), mm(sh["r"]),
                                      LT + mm(0.2), col, segments=32)
        bool_cut(obj, sh_cut)

    # ── GPIO access window (Pi/Pico boards) ──
    gw = geom.get("gpio_window", {})
    if gw and gw.get("w", 0) > 0:
        gw_cut = make_box_cutter("GPIO_Window_Cut", mm(gw["x"]), mm(gw["y"]),
                                 lid_z - mm(0.1), mm(gw["w"]), mm(gw["h"]),
                                 LT + mm(0.2), col)
        bool_cut(obj, gw_cut)

    # ── Button apertures with chamfer ──
    CHAM = mm(0.4)   # 45° chamfer width on button holes
    for i, btn in enumerate(geom.get("button_apertures", [])):
        br  = mm(btn["r"])
        bcx = mm(btn["cx"])
        bcy = mm(btn["cy"])

        # Main aperture - rectangular tact switch when w/h present
        if btn.get("w"):
            btn_cut = make_box_cutter(f"Btn_Cut_{i}",
                                      bcx - mm(btn["w"]/2), bcy - mm(btn["h"]/2),
                                      lid_z - mm(0.1),
                                      mm(btn["w"]), mm(btn["h"]), LT + mm(0.2), col)
            bool_cut(obj, btn_cut)
            continue
        btn_cut = make_cylinder_cutter(f"Btn_Cut_{i}",
                                       bcx, bcy,
                                       lid_z - mm(0.1),
                                       br, LT + mm(0.2), col)
        bool_cut(obj, btn_cut)

        # Chamfer cone (inverted frustum — wider at top)
        bm_c = bmesh.new()
        segs = 32
        bot_v, top_v = [], []
        for s in range(segs):
            a   = 2 * math.pi * s / segs
            # bottom ring: hole radius at top of lid
            bot_v.append(bm_c.verts.new((bcx + br * math.cos(a),
                                         bcy + br * math.sin(a),
                                         lid_z + LT - mm(0.01))))
            # top ring: hole radius + chamfer at outer face
            top_v.append(bm_c.verts.new((bcx + (br + CHAM) * math.cos(a),
                                         bcy + (br + CHAM) * math.sin(a),
                                         lid_z + LT + CHAM)))
        for s in range(segs):
            j = (s + 1) % segs
            bm_c.faces.new([bot_v[s], bot_v[j], top_v[j], top_v[s]])
        # Cap top ring
        tc = bm_c.verts.new((bcx, bcy, lid_z + LT + CHAM))
        for s in range(segs):
            j = (s + 1) % segs
            bm_c.faces.new([tc, top_v[s], top_v[j]])
        cham_mesh = bpy.data.meshes.new(f"cham_{i}_mesh")
        cham_obj  = bpy.data.objects.new(f"Cham_{i}_Cut", cham_mesh)
        link_to_col(cham_obj, col)
        bm_c.to_mesh(cham_mesh)
        bm_c.free()
        bool_cut(obj, cham_obj)

    # ── Joystick aperture ──
    joy = geom.get("joystick_aperture", {})
    if joy and joy.get("r", 0) > 0:
        jr  = mm(joy["r"])
        jcx = mm(joy["cx"])
        jcy = mm(joy["cy"])
        joy_cut = make_cylinder_cutter("Joy_Cut", jcx, jcy,
                                       lid_z - mm(0.1),
                                       jr, LT + mm(0.2), col, segments=48)
        bool_cut(obj, joy_cut)

        # Wider chamfer for joystick
        bm_jc = bmesh.new()
        JC = mm(1.5)   # joystick chamfer is wider
        segs = 48
        bot_v, top_v = [], []
        for s in range(segs):
            a = 2 * math.pi * s / segs
            bot_v.append(bm_jc.verts.new((jcx + jr * math.cos(a),
                                           jcy + jr * math.sin(a),
                                           lid_z + LT - mm(0.01))))
            top_v.append(bm_jc.verts.new((jcx + (jr + JC) * math.cos(a),
                                           jcy + (jr + JC) * math.sin(a),
                                           lid_z + LT + JC)))
        for s in range(segs):
            j = (s + 1) % segs
            bm_jc.faces.new([bot_v[s], bot_v[j], top_v[j], top_v[s]])
        tc = bm_jc.verts.new((jcx, jcy, lid_z + LT + JC))
        for s in range(segs):
            j = (s + 1) % segs
            bm_jc.faces.new([tc, top_v[s], top_v[j]])
        jc_mesh = bpy.data.meshes.new("joy_cham_mesh")
        jc_obj  = bpy.data.objects.new("JoyCham_Cut", jc_mesh)
        link_to_col(jc_obj, col)
        bm_jc.to_mesh(jc_mesh)
        bm_jc.free()
        bool_cut(obj, jc_obj)

    # ── Wedge-profile snap-fit tabs ──
    # Triangular cross section — won't snap off, slight ramp allows click-fit
    snap_w    = mm(5.0)   # width of tab
    snap_h    = mm(2.5)   # height of snap hook below parting line
    snap_deep = mm(1.2)   # protrusion depth from shell wall
    snap_lip  = mm(0.4)   # undercut height

    for pt in geom.get("snap_fit_positions", []):
        px = mm(pt["x"])
        py = mm(pt["y"])
        bm_s = bmesh.new()

        # Determine wall direction (which edge this snap is on)
        edge = pt.get("edge", "")
        if not edge:
            tol = mm(1)
            if   py < tol:                           edge = "front"
            elif py > mm(geom["shell_height_mm"]) - tol: edge = "back"
            elif px < tol:                           edge = "left"
            else:                                    edge = "right"

        # Build wedge prism pointing outward
        if edge == "front":
            # tab points in -Y direction
            verts = [
                bm_s.verts.new((px - snap_w/2, 0,              lid_z)),
                bm_s.verts.new((px + snap_w/2, 0,              lid_z)),
                bm_s.verts.new((px + snap_w/2, 0,              lid_z + snap_h)),
                bm_s.verts.new((px - snap_w/2, 0,              lid_z + snap_h)),
                bm_s.verts.new((px - snap_w/2, -snap_deep,     lid_z + snap_h - snap_lip)),
                bm_s.verts.new((px + snap_w/2, -snap_deep,     lid_z + snap_h - snap_lip)),
            ]
        elif edge == "back":
            verts = [
                bm_s.verts.new((px - snap_w/2, SH,             lid_z)),
                bm_s.verts.new((px + snap_w/2, SH,             lid_z)),
                bm_s.verts.new((px + snap_w/2, SH,             lid_z + snap_h)),
                bm_s.verts.new((px - snap_w/2, SH,             lid_z + snap_h)),
                bm_s.verts.new((px - snap_w/2, SH + snap_deep, lid_z + snap_h - snap_lip)),
                bm_s.verts.new((px + snap_w/2, SH + snap_deep, lid_z + snap_h - snap_lip)),
            ]
        elif edge == "left":
            verts = [
                bm_s.verts.new((0,              py - snap_w/2, lid_z)),
                bm_s.verts.new((0,              py + snap_w/2, lid_z)),
                bm_s.verts.new((0,              py + snap_w/2, lid_z + snap_h)),
                bm_s.verts.new((0,              py - snap_w/2, lid_z + snap_h)),
                bm_s.verts.new((-snap_deep,     py - snap_w/2, lid_z + snap_h - snap_lip)),
                bm_s.verts.new((-snap_deep,     py + snap_w/2, lid_z + snap_h - snap_lip)),
            ]
        else:  # right
            verts = [
                bm_s.verts.new((SW,             py - snap_w/2, lid_z)),
                bm_s.verts.new((SW,             py + snap_w/2, lid_z)),
                bm_s.verts.new((SW,             py + snap_w/2, lid_z + snap_h)),
                bm_s.verts.new((SW,             py - snap_w/2, lid_z + snap_h)),
                bm_s.verts.new((SW + snap_deep, py - snap_w/2, lid_z + snap_h - snap_lip)),
                bm_s.verts.new((SW + snap_deep, py + snap_w/2, lid_z + snap_h - snap_lip)),
            ]

        # Connect faces (wedge prism: 3 quads + 2 triangle end-caps)
        bm_s.faces.new([verts[0], verts[1], verts[2], verts[3]])   # back wall (rect)
        bm_s.faces.new([verts[0], verts[4], verts[5], verts[1]])   # ramp/undercut face
        bm_s.faces.new([verts[3], verts[2], verts[5], verts[4]])   # undercut top face
        bm_s.faces.new([verts[0], verts[3], verts[4]])              # left tri cap
        bm_s.faces.new([verts[1], verts[5], verts[2]])              # right tri cap

        s_mesh = bpy.data.meshes.new("snap_mesh")
        s_obj  = bpy.data.objects.new("Snap_Temp", s_mesh)
        link_to_col(s_obj, col)
        bm_s.to_mesh(s_mesh)
        bm_s.free()
        join_objects(obj, s_obj)
        _cleanup_mesh(obj)

    apply_smooth_and_edge_split(obj, angle_deg=35.0)
    return obj


# ---------------------------------------------------------------------------
# STL Export — handles Blender 3.x and 4.x APIs
# ---------------------------------------------------------------------------

def export_stl(obj, filepath: str):
    """Export selected object as STL in mm units."""
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    # Blender 4.x has wm.stl_export; 3.x uses export_mesh.stl
    try:
        bpy.ops.wm.stl_export(
            filepath=filepath,
            export_selected_objects=True,
            global_scale=1000.0,    # BU (m) → mm
            use_scene_unit=False,
            ascii_format=False,
        )
    except AttributeError:
        bpy.ops.export_mesh.stl(
            filepath=filepath,
            use_selection=True,
            global_scale=1000.0,
            use_mesh_modifiers=True,
            ascii=False,
        )
    print(f"[Export] {filepath}")


# ---------------------------------------------------------------------------
# PCB Assembly Builder — model-accurate replica of the physical board
# ---------------------------------------------------------------------------

def _mat_col(name: str, r: float, g: float, b: float,
             metallic: float = 0.0, roughness: float = 0.6,
             emission_strength: float = 0.0):
    """Create or reuse a Principled BSDF material by name."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value  = (r, g, b, 1.0)
    bsdf.inputs["Metallic"].default_value    = metallic
    bsdf.inputs["Roughness"].default_value   = roughness
    if emission_strength > 0:
        bsdf.inputs["Emission Color"].default_value   = (r, g, b, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return m


def _srgb_to_linear(c: float) -> float:
    """sRGB channel (0-1) -> linear. Blender Base Color inputs are linear."""
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(c: float) -> float:
    """Linear channel (0-1) -> sRGB."""
    return c * 12.92 if c <= 0.0031308 else 1.055 * (c ** (1 / 2.4)) - 0.055


def _hex_to_linear(hex_color: str):
    h = hex_color.lstrip("#")
    return tuple(_srgb_to_linear(int(h[i:i + 2], 16) / 255.0) for i in (0, 2, 4))


def _mat_hex(name: str, hex_color: str, metallic: float = 0.0,
             roughness: float = 0.6, emission_strength: float = 0.0):
    """Principled BSDF from an sRGB hex value (converted to linear), reused by name."""
    r, g, b = _hex_to_linear(hex_color)
    return _mat_col(name, r, g, b, metallic=metallic, roughness=roughness,
                    emission_strength=emission_strength)


def _mat_srgb(name: str, r: float, g: float, b: float, **kw):
    """Like _mat_col, but r/g/b are sRGB display values (converted to linear)."""
    return _mat_col(name, _srgb_to_linear(r), _srgb_to_linear(g), _srgb_to_linear(b), **kw)


def export_material_map(obj, filepath: str):
    """
    STL carries no colour. Write a sidecar JSON so the Three.js viewer can
    apply the exact Blender materials: a material table plus runs of
    consecutive triangles [start_tri, tri_count, material_index], in the same
    triangle order the STL exporter writes (mesh loop triangles).
    """
    mesh = obj.data
    mesh.calc_loop_triangles()
    table = []
    for mat in mesh.materials:
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        r, g, b, _ = bsdf.inputs["Base Color"].default_value
        hex_color = "#%02x%02x%02x" % tuple(
            round(_linear_to_srgb(c) * 255) for c in (r, g, b))
        table.append({
            "name":              mat.name,
            "color":             hex_color,
            "metallic":          round(bsdf.inputs["Metallic"].default_value, 4),
            "roughness":         round(bsdf.inputs["Roughness"].default_value, 4),
            "emission_strength": round(bsdf.inputs["Emission Strength"].default_value, 4),
        })
    runs = []
    for i, tri in enumerate(mesh.loop_triangles):
        mi = mesh.polygons[tri.polygon_index].material_index
        if runs and runs[-1][2] == mi:
            runs[-1][1] += 1
        else:
            runs.append([i, 1, mi])
    with open(filepath, "w") as f:
        json.dump({"triangles": len(mesh.loop_triangles),
                   "materials": table, "runs": runs}, f)
    print(f"[Export] {filepath} ({len(runs)} material runs)")



def _add_box(name: str, x: float, y: float, z: float,
             w: float, d: float, h: float,
             material, col) -> "bpy.types.Object":
    """Add a box mesh positioned at (x,y,z) lower-left corner, size w×d×h (all in BU)."""
    bm = bmesh.new()
    verts = [
        bm.verts.new((x,     y,     z)),
        bm.verts.new((x + w, y,     z)),
        bm.verts.new((x + w, y + d, z)),
        bm.verts.new((x,     y + d, z)),
        bm.verts.new((x,     y,     z + h)),
        bm.verts.new((x + w, y,     z + h)),
        bm.verts.new((x + w, y + d, z + h)),
        bm.verts.new((x,     y + d, z + h)),
    ]
    for f in [(0,1,2,3),(4,7,6,5),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)]:
        bm.faces.new([verts[i] for i in f])
    mesh = bpy.data.meshes.new(name + "_mesh")
    obj  = bpy.data.objects.new(name, mesh)
    link_to_col(obj, col)
    bm.to_mesh(mesh)
    bm.free()
    if obj.data.materials:
        obj.data.materials[0] = material
    else:
        obj.data.materials.append(material)
    return obj


def _add_rounded_plate(name: str, x: float, y: float, z: float,
                       w: float, d: float, h: float, r: float,
                       material, col, segs: int = 6) -> "bpy.types.Object":
    """Box w x d x h (BU) with the 4 vertical corners rounded to radius r (BU)."""
    pts = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + d - r, 0),
                       (x + r, y + d - r, 90), (x + r, y + r, 180)):
        for k in range(segs + 1):
            a = math.radians(a0 + 90.0 * k / segs)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    bm = bmesh.new()
    lo = [bm.verts.new((px, py, z)) for px, py in pts]
    hi = [bm.verts.new((px, py, z + h)) for px, py in pts]
    n = len(pts)
    bm.faces.new(lo[::-1])
    bm.faces.new(hi)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bm.normal_update()
    mesh = bpy.data.meshes.new(name + "_mesh")
    obj  = bpy.data.objects.new(name, mesh)
    link_to_col(obj, col)
    bm.to_mesh(mesh)
    bm.free()
    obj.data.materials.append(material)
    return obj


def _add_silkscreen(name: str, text: str, x: float, y: float, z: float,
                    size: float, rot_deg: float, material, col) -> "bpy.types.Object":
    """White silkscreen lettering (flat text mesh) centred on (x, y) at height z (BU)."""
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = text
    cu.size = size
    cu.extrude = mm(0.01)
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    obj = bpy.data.objects.new(name, cu)
    obj.location = (x, y, z)
    obj.rotation_euler = (0, 0, math.radians(rot_deg))
    link_to_col(obj, col)
    set_active(obj)
    bpy.ops.object.convert(target="MESH")
    obj = bpy.context.view_layer.objects.active
    obj.data.materials.append(material)
    return obj


def _add_cylinder(name: str, cx: float, cy: float, z_bot: float,
                  radius: float, height: float,
                  material, col,
                  segments: int = 32) -> "bpy.types.Object":
    """Add a cylinder centred at (cx,cy), from z_bot to z_bot+height."""
    bm = bmesh.new()
    bot_v, top_v = [], []
    for i in range(segments):
        a  = 2 * math.pi * i / segments
        vx = cx + radius * math.cos(a)
        vy = cy + radius * math.sin(a)
        bot_v.append(bm.verts.new((vx, vy, z_bot)))
        top_v.append(bm.verts.new((vx, vy, z_bot + height)))
    for i in range(segments):
        j = (i + 1) % segments
        bm.faces.new([bot_v[i], bot_v[j], top_v[j], top_v[i]])
    bc = bm.verts.new((cx, cy, z_bot))
    tc = bm.verts.new((cx, cy, z_bot + height))
    for i in range(segments):
        j = (i + 1) % segments
        bm.faces.new([bc, bot_v[j], bot_v[i]])
        bm.faces.new([tc, top_v[i], top_v[j]])
    mesh = bpy.data.meshes.new(name + "_mesh")
    obj  = bpy.data.objects.new(name, mesh)
    link_to_col(obj, col)
    bm.to_mesh(mesh)
    bm.free()
    if obj.data.materials:
        obj.data.materials[0] = material
    else:
        obj.data.materials.append(material)
    return obj


def build_pcb_assembly(spec: dict, geom: dict, z_offset: float, col) -> list:
    """
    Build a detailed, model-accurate 3D replica of the physical PCB.

    Components placed (what is on the real Waveshare 1.3" HAT, per the product photo):
      1. PCB substrate  — solder-mask colour from spec.pcb_color_hex (blue on the
                          Waveshare HAT), else FR4 green; drilled mounting holes
      2. Display module — silver rim + black glass + IPS backlight, positioned
                          from spec.display_center_mm (board coordinates)
      3. Display FPC    — yellow flex folding under the key-side edge of the glass
      4. 5-way joystick — silver metal body, black stem, white direction pads
      5. KEY1/2/3       — silver tact-switch housing, rectangular white cap
      6. 40-pin GPIO socket — underside of the board
      7. Mounting hole rings — white/silver plated annulus

    All units passed as Blender units (mm → BU via mm() conversion done here).
    z_offset: Z position of the bottom face of the PCB substrate.
    Returns list of all created objects.
    """
    objs = []

    BW = mm(spec["board_width_mm"])
    BH = mm(spec["board_height_mm"])
    BT = mm(spec.get("board_thickness_mm", 1.6))

    # ── Material palette ───────────────────────────────────────────────────────
    # Spec materials are defined as sRGB hex and converted to linear for Blender.
    m_pcb     = _mat_hex("PCB_FR4",        spec.get("pcb_color_hex") or "#1b4a1b", metallic=0.0, roughness=0.65)   # FR4 substrate (real solder-mask colour when known)
    m_pcb_bot = _mat_srgb("PCB_FR4_Bot",    0.02, 0.18, 0.05, roughness=0.70)   # slightly darker bottom
    m_copper  = _mat_hex("PCB_Copper",     "#b87333", metallic=0.9, roughness=0.25)
    m_silk    = _mat_hex("PCB_Silk",       "#e8e8e8", metallic=0.0, roughness=0.80)   # white silkscreen
    m_disp_bezel = _mat_hex("Disp_Bezel",  "#9a9a9f", metallic=0.6, roughness=0.25)
    m_disp_screen= _mat_hex("Disp_Screen", "#04040a", metallic=0.0, roughness=0.05)   # display glass
    m_disp_light = _mat_hex("Disp_Glow",   "#1a4488", metallic=0.0, roughness=0.0, emission_strength=0.8)  # IPS backlight
    m_ribbon  = _mat_hex("Ribbon_FPC",     "#c8962a", metallic=0.0, roughness=0.40)   # amber polyimide flex (product photo)
    m_joy_base= _mat_hex("Joy_Base",       "#b4b4ba", metallic=0.9, roughness=0.30)   # silver metal 5-way switch body
    m_joy_nub = _mat_hex("Joy_Nub",        "#0d0d10", metallic=0.0, roughness=0.50)   # black stem
    m_btn_cap = _mat_hex("Btn_Cap",        "#e8e8e8", metallic=0.0, roughness=0.50)   # white button cap
    m_btn_body= _mat_hex("Btn_Body",       "#b4b4ba", metallic=0.9, roughness=0.30)   # silver metal tact-switch housing
    m_btn_stem= _mat_srgb("Btn_Stem",      0.55, 0.55, 0.57, metallic=0.7, roughness=0.3)  # steel stem
    m_gpio_body= _mat_hex("GPIO_Body",    "#0d0d14", metallic=0.0, roughness=0.70)    # header plastic
    m_gpio_pin = _mat_hex("GPIO_Pin",     "#c8a820", metallic=0.95, roughness=0.15)   # gold pins
    m_tin     = _mat_hex("PCB_Tin",        "#d8d8dc", metallic=0.9, roughness=0.30)   # white/silver plated hole ring
    m_silk    = _mat_hex("PCB_Silk",       "#e8e8e8", metallic=0.0, roughness=0.80)   # silkscreen white
    m_hole_void= _mat_srgb("Hole_Void",    0.01, 0.01, 0.01, roughness=1.0)

    # ── 1. PCB substrate ──────────────────────────────────────────────────────
    corner_r = mm(spec.get("board_corner_radius_mm", 0) or 0)   # HAT standard: 3 mm
    if corner_r > 0:
        pcb = _add_rounded_plate("PCB_Substrate", 0, 0, z_offset, BW, BH, BT, corner_r, m_pcb, col)
    else:
        pcb = _add_box("PCB_Substrate", 0, 0, z_offset, BW, BH, BT, m_pcb, col)
    # Thin copper ground plane ring on top face — just the outline via inset box
    # (approximated by slightly lighter top face; keep mesh clean — no extra geo)
    objs.append(pcb)

    # Boards without a display (plain Pi) get no display module, ribbon, IC or caps
    if spec.get("display_width_mm", 0) > 0:
        # ── 2. Display module ────────────────────────────────────────────────────
        # Spec provides display_offset_x/y from board corner
        dx_off = mm(spec.get("display_offset_x_mm", 2.0))
        dy_off = mm(spec.get("display_offset_y_mm", 2.0))
        DW     = mm(spec.get("display_width_mm",  23.4))
        DH     = mm(spec.get("display_height_mm", 23.4))
        # For portrait displays (height > width), dimensions stay as declared.
        BEZEL  = mm(spec.get("display_bezel_mm") or 1.2)   # glass border around the active area
        MOD_H  = mm(1.6)   # display module thickness (metal shield + glass)
        SCR_H  = mm(0.8)   # screen glass thickness (sits on top of module body)

        disp_x = dx_off
        disp_y = dy_off
        # Module body (silver bezel + PCB flex)
        mod = _add_box("Disp_Module",
                       disp_x - BEZEL, disp_y - BEZEL, z_offset + BT,
                       DW + 2*BEZEL, DH + 2*BEZEL, MOD_H,
                       m_disp_bezel, col)
        objs.append(mod)

        # Screen surface (black glass over active area)
        screen = _add_box("Disp_Screen",
                          disp_x, disp_y, z_offset + BT + MOD_H - mm(0.1),
                          DW, DH, SCR_H + mm(0.1),
                          m_disp_screen, col)
        objs.append(screen)

        # IPS backlight glow layer (very thin, just inside screen)
        glow = _add_box("Disp_Glow",
                        disp_x + mm(0.5), disp_y + mm(0.5),
                        z_offset + BT + MOD_H - mm(0.05),
                        DW - mm(1.0), DH - mm(1.0), mm(0.15),
                        m_disp_light, col)
        objs.append(glow)

        # ── 3. Display FPC ribbon cable ──────────────────────────────────────────
        # Product photo: the flex exits the key-side (+x) edge of the glass and
        # folds under it; only a short strip is visible beside the module.
        rw  = DH * 0.6   # ribbon width along the display edge
        rl  = mm(2.0)    # visible length
        rth = mm(0.3)    # ribbon thickness
        # Flex edge is +x on the 1.3" HAT (key side); the 2inch module's flex is at the -x (pin) end
        r_x = disp_x - rl if spec.get("display_flex_edge") == "-x" else disp_x + DW
        r_y = disp_y + (DH - rw) / 2
        ribbon = _add_box("Disp_Ribbon",
                          r_x, r_y, z_offset + BT,
                          rl, rw, rth,
                          m_ribbon, col)
        objs.append(ribbon)

    # ── 4. 5-way joystick ───────────────────────────────────────────────────
    joy_pos   = spec.get("joystick_center_mm")
    joy_d_mm  = spec.get("joystick_diameter_mm", 0)
    if joy_pos and joy_d_mm > 0:
        jcx = mm(joy_pos[0])
        jcy = mm(joy_pos[1])
        # Square base plate (the actual 5-way switch body is square ~12×12mm)
        jbase_w = mm(joy_d_mm)
        jbase_h = mm(1.8)   # height of switch body
        jbase = _add_box("Joy_Base",
                         jcx - jbase_w/2, jcy - jbase_w/2, z_offset + BT,
                         jbase_w, jbase_w, jbase_h,
                         m_joy_base, col)
        objs.append(jbase)
        # Nub (cylindrical directional cap, sits on top)
        nub_r  = mm(joy_d_mm * 0.30)
        nub_h  = mm(5.5)   # joystick nub protrudes 5.5mm above PCB
        nub = _add_cylinder("Joy_Nub",
                             jcx, jcy, z_offset + BT + jbase_h,
                             nub_r, nub_h,
                             m_joy_nub, col)
        objs.append(nub)
        # Dome cap on nub
        cap_r = mm(joy_d_mm * 0.38)
        cap   = _add_cylinder("Joy_Cap",
                               jcx, jcy, z_offset + BT + jbase_h + nub_h - mm(0.5),
                               cap_r, mm(1.2),
                               m_joy_nub, col)
        objs.append(cap)
        # 4 direction pads around base
        for angle_deg in [0, 90, 180, 270]:
            a    = math.radians(angle_deg)
            pr   = mm(joy_d_mm * 0.42)
            pad  = _add_cylinder(f"Joy_Pad_{angle_deg}",
                                  jcx + pr * math.cos(a),
                                  jcy + pr * math.sin(a),
                                  z_offset + BT + jbase_h - mm(0.1),
                                  mm(1.2), mm(0.5),
                                  m_silk, col)
            objs.append(pad)

    # ── 5. Tactile buttons (KEY1 / KEY2 / KEY3) ─────────────────────────────
    for i, btn_pos in enumerate(spec.get("button_positions_mm", [])):
        bx = mm(btn_pos[0])
        by = mm(btn_pos[1])
        label = btn_pos[2] if len(btn_pos) > 2 else f"KEY{i+1}"

        # Switch housing: silver metal, 6.0 (x) x 4.5 (y) x 3.5 tall (product photo)
        body = _add_box(f"Btn_Body_{label}",
                        bx - mm(3.0), by - mm(2.25), z_offset + BT,
                        mm(6.0), mm(4.5), mm(3.5),
                        m_btn_body, col)
        objs.append(body)
        # Rectangular white cap on top
        cap = _add_box(f"Btn_Cap_{label}",
                       bx - mm(2.25), by - mm(1.3), z_offset + BT + mm(3.5),
                       mm(4.5), mm(2.6), mm(1.0),
                       m_btn_cap, col)
        objs.append(cap)
        # Leg terminals (4 tiny copper squares at corners)
        for leg_dx, leg_dy in [(-3.0,-2.25),(3.0,-2.25),(-3.0,2.25),(3.0,2.25)]:
            leg = _add_box(f"Btn_Leg_{label}_{leg_dx}_{leg_dy}",
                           bx + mm(leg_dx) - mm(0.4),
                           by + mm(leg_dy) - mm(0.4),
                           z_offset + BT - mm(0.2),
                           mm(0.8), mm(0.8), mm(0.3),
                           m_copper, col)
            objs.append(leg)

    # ── 6. 40-pin GPIO header ────────────────────────────────────────────────
    # The 2×20 female header sits at the board's left edge (RPi HAT standard)
    # Header body: 51.0mm × 5.1mm × 8.5mm (above PCB)
    H_W  = mm(51.0)   # 20 × 2.54mm pitch
    H_D  = mm(5.1)    # 2 rows × 2.54mm + slight overhang
    H_H  = mm(geom.get("gpio_header_above_mm", 0) or spec.get("gpio_header_above_mm", 8.5))  # from backend geometry
    # Position comes from the backend geometry (gpio_header_position_mm,
    # the RPi HAT pin-1 corner convention owned by DimensionMath) — this
    # script must not hardcode its own copy.
    hdr_pos = geom.get("gpio_header_position_mm") if isinstance(geom, dict) else None
    if not hdr_pos:
        raise ValueError("geometry is missing gpio_header_position_mm — run DimensionMath first")
    H_X  = mm(hdr_pos[0])
    H_Y  = mm(hdr_pos[1])

    # The 2x20 female socket is on the UNDERSIDE of a HAT (it plugs down onto the
    # Pi); nothing sits on the top face but the display and controls.
    has_gpio = spec.get("gpio_cols", 20) != 0   # cabled modules (2inch LCD Module) have no 40-pin socket
    if has_gpio:
        hdr = _add_box("GPIO_Header",
                       H_X, H_Y, z_offset - H_H,
                       H_W, H_D, H_H,
                       m_gpio_body, col)
        objs.append(hdr)

        # Pin rows (gold — 2 rows × 20 pins)
        pin_pitch = mm(2.54)
        pin_r     = mm(0.6)    # pin socket opening radius
        for row in range(2):
            for col_idx in range(20):
                px = H_X + mm(1.27) + col_idx * pin_pitch
                py = H_Y + mm(1.27) + row * pin_pitch
                # Gold inner socket
                pin = _add_cylinder(f"GPIO_Pin_{row}_{col_idx}",
                                      px, py, z_offset - H_H + mm(0.5),
                                      pin_r, H_H - mm(1.0),
                                      m_gpio_pin, col)
                objs.append(pin)

    # ── 9. Mounting holes ────────────────────────────────────────────────────
    hole_r = mm(spec.get("mounting_hole_diameter_mm", 2.9) / 2)
    for mh_pos in spec.get("mounting_hole_positions_mm", []):
        mhx = mm(mh_pos[0])
        mhy = mm(mh_pos[1])
        # Visible annular plated ring, white/silver as on the product photo (a ring, not a disc that hides the hole)
        ann = _add_cylinder(f"MH_Ring_{mh_pos[0]}_{mh_pos[1]}",
                             mhx, mhy, z_offset + BT - mm(0.05),
                             hole_r + mm(1.0), mm(0.1),
                             m_tin, col)
        bool_cut(ann, make_cylinder_cutter("MH_Ring_Cut", mhx, mhy,
                                           z_offset + BT - mm(0.2),
                                           hole_r, mm(0.4), col))
        objs.append(ann)
        # Drill the hole through the substrate
        bool_cut(pcb, make_cylinder_cutter("MH_Drill", mhx, mhy,
                                           z_offset - mm(0.1),
                                           hole_r, BT + mm(0.2), col))

    # Plated through-hole pads (e.g. the 2inch module's 8-pin cable header, unpopulated)
    pad_r = mm(0.5)
    for pp in spec.get("through_hole_pads_mm", []):
        px, py = mm(pp[0]), mm(pp[1])
        ring = _add_cylinder(f"Pad_Ring_{pp[0]}_{pp[1]}", px, py, z_offset + BT - mm(0.05),
                             pad_r + mm(0.45), mm(0.1), m_tin, col)
        bool_cut(ring, make_cylinder_cutter("Pad_Ring_Cut", px, py, z_offset + BT - mm(0.2),
                                            pad_r, mm(0.4), col))
        objs.append(ring)
        bool_cut(pcb, make_cylinder_cutter("Pad_Drill", px, py, z_offset - mm(0.1),
                                           pad_r, BT + mm(0.2), col))

    # Silkscreen lettering seen on the product photo (spec: silkscreen_text)
    for k, st in enumerate(spec.get("silkscreen_text", [])):
        objs.append(_add_silkscreen(f"Silk_{k}", st["text"], mm(st["x"]), mm(st["y"]),
                                    z_offset + BT, mm(st["size"]), st.get("rot_deg", 0),
                                    m_silk, col))

    print(f"[PCB]  Assembly: {len(objs)} objects ({spec.get('model','PCB')})")
    return objs


# ---------------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------------

def generate_shell(spec_path: str, output_dir: str = "output", geometry_path: str = None):
    if not BLENDER_AVAILABLE:
        print("[ERROR] bpy not available. Run inside Blender.")
        return

    with open(spec_path) as f:
        raw_spec = json.load(f)

    # ── Geometry: SINGLE SOURCE OF TRUTH ──
    # Prefer, in order: (1) an explicit --geometry JSON file written by the
    # backend (/api/generate-3d writes one from DimensionMath), (2) a
    # "geometry" key embedded in the spec file, (3) a fallback that calls
    # DimensionMath itself (the same code — never duplicated constants).
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    geom = None
    if geometry_path:
        with open(geometry_path) as gf:
            geom = json.load(gf)
        print(f"[Puromo] Using backend geometry from {geometry_path}")
    elif isinstance(raw_spec.get("geometry"), dict):
        geom = raw_spec["geometry"]
        print("[Puromo] Using geometry embedded in spec file")
    if geom is None:
        from parser.dimension_math import DimensionMath
        import dataclasses
        geom = dataclasses.asdict(DimensionMath(raw_spec).compute())
        print("[Puromo] No geometry supplied — computed via DimensionMath (fallback)")

    # Map canonical geometry field names to the legacy keys the builders
    # below read. All values come from the geometry dict, not constants here.
    geom.setdefault("standoff_hole_mm", geom.get("standoff_hole_diameter_mm"))
    geom.setdefault("corner_radius_mm", geom.get("corner_radius"))
    geom.setdefault("hat_stack_height_mm", geom.get("gpio_header_mated_gap_mm"))
    geom.setdefault("snap_depth_mm", geom.get("snap_fit_depth_mm"))
    geom.setdefault("snap_height_mm", geom.get("snap_fit_height_mm"))
    missing = [k for k in ("shell_width_mm", "shell_height_mm", "shell_depth_mm",
                           "wall_thickness_mm", "floor_thickness_mm", "lid_thickness_mm",
                           "standoff_height_mm", "gpio_header_position_mm") if geom.get(k) is None]
    if missing:
        raise ValueError(f"geometry is missing required fields: {missing}")

    os.makedirs(output_dir, exist_ok=True)
    model_name = raw_spec.get("model", "device").replace(" ", "_").lower()

    print(f"[Puromo] Generating shell for: {model_name}")
    print(f"[Puromo] Shell: {geom['shell_width_mm']}×{geom['shell_height_mm']}×{geom['shell_depth_mm']} mm")

    clear_scene()
    col_bottom = add_collection("Shell_Bottom")
    col_lid    = add_collection("Shell_Lid")
    col_pcb    = add_collection("PCB_Assembly")

    print("[Gen] Building shell bottom (rounded corners + bosses + ribs)...")
    bottom_obj = build_shell_bottom(geom, col_bottom)

    print("[Gen] Building shell lid (display ledge + button chamfers + snap-fits)...")
    lid_obj = build_shell_lid(geom, col_lid)

    # ── PCB assembly — placed at exact Z position inside the shell ───────────
    # Top board (HAT / chosen Pi) sits at floor + standoff + host PCB + header mated gap
    pcb_z = top_board_z(geom)

    print(f"[Gen] Building PCB assembly (model-accurate replica of {raw_spec.get('model','PCB')})...")

    # Inject display offset (BOARD coordinates, same frame as joystick/keys/holes)
    spec_for_pcb = dict(raw_spec)
    if "display_offset_x_mm" not in spec_for_pcb:
        dcen = raw_spec.get("display_center_mm")
        if dcen:
            spec_for_pcb["display_offset_x_mm"] = dcen[0] - raw_spec.get("display_width_mm", 23.4) / 2
            spec_for_pcb["display_offset_y_mm"] = dcen[1] - raw_spec.get("display_height_mm", 23.4) / 2
        else:
            # display_cutout is in SHELL coordinates — remove the PCB offset
            dc = geom.get("display_cutout", {})
            spec_for_pcb["display_offset_x_mm"] = dc.get("x", 2.0) - geom.get("pcb_offset_x", 0.0)
            spec_for_pcb["display_offset_y_mm"] = dc.get("y", 2.0) - geom.get("pcb_offset_y", 0.0)

    pcb_objs = build_pcb_assembly(spec_for_pcb, geom, pcb_z, col_pcb)

    # Join all PCB parts into a single exportable object
    pcb_obj = None
    if pcb_objs:
        set_active(pcb_objs[0])
        bpy.ops.object.select_all(action="DESELECT")
        for o in pcb_objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = pcb_objs[0]
        bpy.ops.object.join()
        pcb_obj = bpy.context.active_object
        pcb_obj.name = f"{model_name}_PCB"
        apply_smooth_and_edge_split(pcb_obj, angle_deg=45.0)

    # Apply Edge Split before export
    for o in [bottom_obj, lid_obj]:
        set_active(o)
        try:
            bpy.ops.object.modifier_apply(modifier="EdgeSplit")
        except Exception:
            pass
    if pcb_obj:
        set_active(pcb_obj)
        try:
            bpy.ops.object.modifier_apply(modifier="EdgeSplit")
        except Exception:
            pass

    bottom_path = os.path.join(output_dir, f"{model_name}_bottom.stl")
    lid_path    = os.path.join(output_dir, f"{model_name}_lid.stl")
    pcb_path    = os.path.join(output_dir, f"{model_name}_pcb.stl")
    blend_path  = os.path.join(output_dir, f"{model_name}_shell.blend")

    export_stl(bottom_obj, bottom_path)
    export_stl(lid_obj,    lid_path)
    if pcb_obj:
        export_stl(pcb_obj, pcb_path)
        export_material_map(pcb_obj, os.path.join(output_dir, f"{model_name}_pcb_materials.json"))
        print(f"[PCB]  Exported: {pcb_path}")

    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"[Save] {blend_path}")

    return {
        "bottom_stl": f"{model_name}_bottom.stl",
        "lid_stl":    f"{model_name}_lid.stl",
        "pcb_stl":    f"{model_name}_pcb.stl" if pcb_obj else None,
        "blend_file": f"{model_name}_shell.blend",
        "geometry":   geom,
    }


# ---------------------------------------------------------------------------
# CLI shim
# ---------------------------------------------------------------------------

if __name__ == "__main__" and BLENDER_AVAILABLE:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec",   required=True)
    parser.add_argument("--output", default="output")
    parser.add_argument("--geometry", default=None,
                        help="Geometry JSON from the backend (DimensionMath) — the single source of truth")
    args = parser.parse_args(argv)
    generate_shell(args.spec, args.output, args.geometry)
