"""
blender_report_images.py
------------------------
Renders the three pictures used in the PDF build guide from a <model>_shell.blend:

    <prefix>_hero.png      the display PCB on its own, 3/4 view      (cover)
    <prefix>_closed.png    printed shell closed, 3/4 view            (section 2)
    <prefix>_exploded.png  lid / PCB / bottom pulled apart           (section 7)

Transparent background with a shadow-catcher floor, Standard view transform and
sun lighting, so colours match the real board (no tone-mapping shift).

    blender <model>_shell.blend --background --python blender_gen/blender_report_images.py \
        -- --out OUTPUT_DIR --prefix NAME
"""
import argparse
import math
import os
import sys

import bpy
import mathutils

RES_X, RES_Y = 900, 675
SAMPLES = 32
SHELL_HEX = "#e9e6dc"      # light PETG, same as the stack diagram in the report


def _args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--prefix", required=True)
    return p.parse_args(argv)


def _srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _shell_material():
    mat = bpy.data.materials.new("Report_PETG")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    h = SHELL_HEX.lstrip("#")
    rgb = [_srgb_to_linear(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.45     # PETG spec value
    return mat


def _bounds(objs):
    pts = [o.matrix_world @ mathutils.Vector(c) for o in objs for c in o.bound_box]
    lo = mathutils.Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = mathutils.Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def _setup_scene():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.render.film_transparent = True
    sc.render.resolution_x, sc.render.resolution_y = RES_X, RES_Y
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    w = bpy.data.worlds.new("ReportWorld")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (1, 1, 1, 1)
    bg.inputs[1].default_value = 0.8
    sc.world = w
    for rot, energy in (((32, 0, -35), 2.5), ((45, 0, 120), 1.0)):
        light = bpy.data.lights.new("Sun", "SUN")
        light.energy = energy
        light.angle = math.radians(8)
        o = bpy.data.objects.new("Sun", light)
        sc.collection.objects.link(o)
        o.rotation_euler = [math.radians(a) for a in rot]
    cam_data = bpy.data.cameras.new("ReportCam")
    cam_data.lens = 55
    cam_data.clip_start, cam_data.clip_end = 0.001, 5
    cam = bpy.data.objects.new("ReportCam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam
    floor_mesh = bpy.data.meshes.new("CatcherMesh")
    floor = bpy.data.objects.new("Catcher", floor_mesh)
    sc.collection.objects.link(floor)
    floor_mesh.from_pydata([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [], [(0, 1, 2, 3)])
    floor.is_shadow_catcher = True
    return sc, cam, floor


def _frame(cam, objs, azimuth_deg, elevation_deg, margin=0.80):
    """Aim the camera at the objects' bounding sphere from the given direction."""
    lo, hi = _bounds(objs)
    centre = (lo + hi) / 2
    radius = (hi - lo).length / 2
    fov_y = 2 * math.atan((cam.data.sensor_width * RES_Y / RES_X / 2) / cam.data.lens)
    dist = radius * margin / math.sin(fov_y / 2)
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    direction = mathutils.Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    cam.location = centre + direction * dist
    cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
    return lo.z


def _render(sc, cam, floor, objs, path, az, el, margin=0.80):
    for o in bpy.data.objects:
        if o.type == "MESH" and o is not floor:
            o.hide_render = o not in objs
    z = _frame(cam, objs, az, el, margin)
    floor.location.z = z - 0.0005
    floor.scale = (0.5, 0.5, 1)
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print(f"[Report] wrote {path}")


def main():
    a = _args()
    os.makedirs(a.out, exist_ok=True)
    pcb = next(o for o in bpy.data.objects if o.name.endswith("_PCB"))
    bottom = bpy.data.objects.get("Shell_Bottom")
    lid = bpy.data.objects.get("Shell_Lid")
    shell = [o for o in (bottom, lid) if o]
    mat = _shell_material()
    for o in shell:
        o.data.materials.clear()
        o.data.materials.append(mat)

    sc, cam, floor = _setup_scene()
    p = lambda name: os.path.join(a.out, f"{a.prefix}_{name}.png")

    _render(sc, cam, floor, [pcb], p("hero"), az=25, el=38, margin=0.92)
    _render(sc, cam, floor, shell + [pcb], p("closed"), az=30, el=35, margin=0.72)

    # exploded: bottom stays, PCB lifts 35 mm, lid lifts 70 mm (blend units are metres)
    if bottom and lid:
        pcb.location.z += 0.035
        lid.location.z += 0.070
        bpy.context.view_layer.update()
        _render(sc, cam, floor, shell + [pcb], p("exploded"), az=30, el=22, margin=0.92)


main()
