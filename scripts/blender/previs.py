"""previs.py: a grey-box previs of one shot, rendered by Blender, for a video model's camera and blocking reference.

    /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P previs.py -- SPEC.json OUT_DIR

Writes OUT_DIR/<shot>.mp4 (H.264, the spec's size and fps) and OUT_DIR/<shot>.first.png (frame 1: a layout guide for
the plate). The spec (JSON):

    {"shot": "s077", "duration": 5, "fps": 24, "size": [1280, 720],
     "set": {"kind": "archive", "length": 40},                  street | corridor | archive | city | room | empty
     "actors": [{"path": [[0, 3, 0], [0, 9, 0]], "carry": "box", "walk": true, "height": 1.85}],
                                                               (a run: "cadence": 2.8 steps/s, "swing": 0.8 rad)
     "camera": {"lens": 28, "keys": [{"t": 0, "pos": [0, 0.5, 1.6], "look": [0, 12, 1.4]},
                                     {"t": 5, "pos": [0, 4.5, 1.6], "look": [0, 14, 1.4]}]},
     "lights": [{"pos": [0, 6, 3.2], "swing": 0.35, "period": 2.4}]}

Units are metres; y runs away from the camera, z is up. Plain grey shapes, a dark world, outlines on: the model reads
the camera and the blocking from it, and the look from the plate. No text anywhere in the frame.
"""
import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

GREY, LIGHT, DARK = (0.42, 0.42, 0.42, 1), (0.85, 0.85, 0.85, 1), (0.16, 0.16, 0.16, 1)


def mat(name, rgba):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.diffuse_color = rgba
    return m


def box(loc, size, m, name="box"):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.active_object
    o.name, o.scale = name, size
    o.data.materials.append(m)
    return o


def build_set(s: dict, rnd: random.Random) -> None:
    kind, L = s.get("kind", "empty"), float(s.get("length", 40))
    floor = mat("floor", DARK)
    wall = mat("wall", GREY)
    box((0, L / 2 - 5, -0.05), (60, L + 20, 0.1), floor, "floor")
    if kind == "street":                                   # two rows of buildings, lamp posts, a wet road
        for side in (-1, 1):
            y = -4.0
            while y < L:
                w = rnd.uniform(5, 9)
                h = rnd.uniform(8, 22)
                box((side * (s.get("width", 12) / 2 + 4), y + w / 2, h / 2), (8, w - 0.3, h), wall, "building")
                y += w
            for y in range(0, int(L), 12):
                box((side * (s.get("width", 12) / 2 - 0.6), y, 2.5), (0.12, 0.12, 5), wall, "lamp-post")
    elif kind == "corridor":                               # walls, a ceiling, a door at the end
        W, H = s.get("width", 2.2), s.get("height", 2.8)
        for side in (-1, 1):
            box((side * (W / 2 + 0.1), L / 2, H / 2), (0.2, L, H), wall, "wall")
        box((0, L / 2, H + 0.1), (W + 0.4, L, 0.2), wall, "ceiling")
        box((0, L, 1.05), (0.95, 0.08, 2.1), mat("door", LIGHT), "door")
    elif kind == "archive":                                # long rows of tall shelves packed with boxes
        aisle, H = s.get("aisle", 2.0), s.get("height", 4.5)
        for side in (-1, 1):
            for row in range(3):
                x = side * (aisle / 2 + 0.5 + row * 2.4)
                box((x, L / 2, H / 2), (1.0, L, 0.06), wall, "shelf-back")
                for lvl in range(5):
                    z = 0.35 + lvl * H / 5
                    box((x, L / 2, z), (1.0, L, 0.05), wall, "shelf")
                    y = 0.0
                    while y < L:
                        w = rnd.uniform(0.35, 0.6)
                        box((x - side * 0.05, y + w / 2, z + 0.22), (0.8, w - 0.04, rnd.uniform(0.3, 0.4)),
                            mat("carton", (0.55, 0.55, 0.55, 1)), "carton")
                        y += w
    elif kind == "city":                                   # a grid of blocks seen from above
        n, step = int(s.get("blocks", 14)), 14
        for i in range(-n, n):
            for j in range(-n, n):
                h = rnd.choice([6, 10, 14, 20, 30, 45]) * rnd.uniform(0.7, 1.2)
                box((i * step, j * step, h / 2), (10, 10, h), wall, "block")
    elif kind == "room":                                   # a back wall with a window, a desk
        box((0, 4, 1.5), (8, 0.2, 3), wall, "back-wall")
        box((0, 3.85, 1.7), (1.6, 0.05, 1.4), mat("window", LIGHT), "window")
        box((0, 2.6, 0.38), (1.6, 0.8, 0.76), wall, "desk")


def actor(a: dict, fps: int, n: int) -> None:
    """A plain mannequin: coat, head, two legs that swing while it walks along its path."""
    h = float(a.get("height", 1.85))
    m = mat("actor", LIGHT)
    root = bpy.data.objects.new("actor", None)
    bpy.context.scene.collection.objects.link(root)
    parts = []
    bpy.ops.mesh.primitive_cylinder_add(radius=0.26, depth=h * 0.5, location=(0, 0, h * 0.6))
    parts.append(bpy.context.active_object)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.12, location=(0, 0, h * 0.93))
    parts.append(bpy.context.active_object)
    legs = []
    for side in (-1, 1):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.08, depth=h * 0.45, location=(side * 0.11, 0, h * 0.22))
        legs.append(bpy.context.active_object)
    if a.get("carry") == "box":
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.32, h * 0.62))   # held in front (+y is ahead)
        bpy.context.active_object.scale = (0.45, 0.3, 0.32)
        parts.append(bpy.context.active_object)
    for o in parts + legs:
        o.data.materials.append(m)
        o.parent = root
    for leg in legs:                                       # pivot at the hip
        leg.location.z = h * 0.45
        leg.data.transform(Matrix.Translation((0, 0, -h * 0.225)))
    path = [Vector(p) for p in a["path"]]
    for f in range(n):
        u = f / max(1, n - 1)
        seg = u * (len(path) - 1)
        k = min(int(seg), len(path) - 2)
        pos = path[k].lerp(path[k + 1], seg - k)
        root.location = pos
        d = path[k + 1] - path[k]
        root.rotation_euler = (0, 0, math.atan2(-d.x, d.y) + math.pi * (a.get("facing") == "camera"))
        root.keyframe_insert("location", frame=f + 1)
        root.keyframe_insert("rotation_euler", frame=f + 1)
        if a.get("walk", True) and d.length > 1e-3:
            ph = 2 * math.pi * f / fps * float(a.get("cadence", 1.8)) / 2
            for i, leg in enumerate(legs):
                leg.rotation_euler = (float(a.get("swing", 0.45)) * math.sin(ph + i * math.pi), 0, 0)
                leg.keyframe_insert("rotation_euler", frame=f + 1)


def camera(c: dict, fps: int, n: int) -> None:
    sc = bpy.context.scene
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.lens = float(c.get("lens", 35))
    target = bpy.data.objects.new("look", None)
    sc.collection.objects.link(target)
    tr = cam.constraints.new("TRACK_TO")
    tr.target, tr.track_axis, tr.up_axis = target, "TRACK_NEGATIVE_Z", "UP_Y"
    keys = sorted(c["keys"], key=lambda k: k["t"])
    for k in keys:
        f = 1 + round(float(k["t"]) * fps)
        cam.location, target.location = k["pos"], k["look"]
        cam.keyframe_insert("location", frame=f)
        target.keyframe_insert("location", frame=f)
    ease = c.get("ease", "smooth")
    for o in (cam, target):
        for fc in _fcurves(o):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR" if ease == "linear" else "BEZIER"
                kp.easing = "EASE_IN_OUT"


def _fcurves(o):
    ad = o.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "fcurves") and len(getattr(act, "fcurves", [])):
        return list(act.fcurves)
    out = []                                               # layered actions (Blender 4.4+)
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                out += list(bag.fcurves)
    return out


def lights(ls: list, fps: int, n: int) -> None:
    """A swinging bulb is drawn as a small bright sphere on a cord; Workbench has no real lights."""
    for i, l in enumerate(ls):
        top = Vector(l["pos"]) + Vector((0, 0, 1.2))
        pivot = bpy.data.objects.new(f"bulb-pivot-{i}", None)
        bpy.context.scene.collection.objects.link(pivot)
        pivot.location = top
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.09, location=(0, 0, -1.2))
        bulb = bpy.context.active_object
        bulb.data.materials.append(mat("bulb", (1, 1, 1, 1)))
        bulb.parent = pivot
        bpy.ops.mesh.primitive_cylinder_add(radius=0.006, depth=1.2, location=(0, 0, -0.6))
        cord = bpy.context.active_object
        cord.data.materials.append(mat("cord", DARK))
        cord.parent = pivot
        for f in range(n):
            pivot.rotation_euler = (float(l.get("swing", 0)) * math.sin(2 * math.pi * f / fps / float(l.get("period", 2.4))), 0, 0)
            pivot.keyframe_insert("rotation_euler", frame=f + 1)


def main() -> None:
    spec_path, out = sys.argv[sys.argv.index("--") + 1:][:2]
    spec = json.loads(Path(spec_path).read_text())
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    fps, dur = int(spec.get("fps", 24)), float(spec["duration"])
    n = round(dur * fps)
    rnd = random.Random(spec.get("seed", 7))
    build_set(spec.get("set", {}), rnd)
    for a in spec.get("actors", []):
        actor(a, fps, n)
    lights(spec.get("lights", []), fps, n)
    camera(spec["camera"], fps, n)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, n
    sc.render.fps = fps
    sc.render.resolution_x, sc.render.resolution_y = spec.get("size", [1280, 720])
    sc.render.resolution_percentage = 100
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light, sh.color_type = "STUDIO", "MATERIAL"
    sh.show_cavity, sh.show_object_outline, sh.show_shadows = True, True, True
    sh.object_outline_color = (0, 0, 0)
    sc.world = sc.world or bpy.data.worlds.new("world")
    sc.world.color = (0.02, 0.02, 0.02)
    sh.background_type = "WORLD"
    sc.view_settings.view_transform = "Standard"
    im = sc.render.image_settings
    sc.frame_set(1)                                        # frame 1 as a still: the plate's layout guide
    if hasattr(im, "media_type"):
        im.media_type = "IMAGE"
    im.file_format = "PNG"
    sc.render.filepath = str(out / f"{spec['shot']}.first.png")
    bpy.ops.render.render(write_still=True)
    if hasattr(im, "media_type"):
        im.media_type = "VIDEO"
    im.file_format = "FFMPEG"
    sc.render.ffmpeg.format, sc.render.ffmpeg.codec = "MPEG4", "H264"
    sc.render.ffmpeg.constant_rate_factor = "HIGH"
    sc.render.filepath = str(out / f"{spec['shot']}.mp4")
    bpy.ops.render.render(animation=True)
    print("PREVIS", json.dumps({"mp4": sc.render.filepath, "frames": n, "fps": fps}))


main()
