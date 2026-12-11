"""Builds Claude's dandelion self-portrait in Blender and renders it.

Run headless:
  blender -b --factory-startup --python art/render_dandelion.py -- <mode>
mode: frames  -> transparent idle loop for the companion window (assets/frames)
      portrait -> one large still on a night background (assets/portrait.png)
"""
import math
import os
import random
import sys

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODE = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "frames"

random.seed(7)

CORE_R = 0.34
STALK_LEN = 1.05
N_SEEDS = 150
LOOP = 96

PALETTE = {
    "core": (0.851, 0.467, 0.341),
    "core_hot": (0.965, 0.824, 0.706),
    "thread": (0.953, 0.788, 0.659),
    "gold": (0.949, 0.835, 0.541),
    "coral": (0.914, 0.541, 0.416),
    "teal": (0.624, 0.827, 0.780),
    "lilac": (0.780, 0.722, 0.941),
    "stem": (0.490, 0.612, 0.471),
    "night": (0.110, 0.102, 0.169),
}


def srgb_to_linear(c):
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


def emission(name, color, strength):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*srgb_to_linear(color), 1)
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    return mat


def tube(verts, faces, a, b, r, sides=5):
    """Append a thin open tube from a to b."""
    axis = (b - a).normalized()
    helper = Vector((0, 0, 1)) if abs(axis.z) < 0.9 else Vector((1, 0, 0))
    u = axis.cross(helper).normalized()
    v = axis.cross(u).normalized()
    base = len(verts)
    for end in (a, b):
        for i in range(sides):
            t = 2 * math.pi * i / sides
            verts.append(end + (u * math.cos(t) + v * math.sin(t)) * r)
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((base + i, base + j, base + sides + j, base + sides + i))


def seed_mesh(name, length):
    """One seed along +Z: stalk from the core out, then a pappus umbrella."""
    verts, faces = [], []
    tip = Vector((0, 0, length))
    tube(verts, faces, Vector((0, 0, 0)), tip, 0.0055)
    n = 16
    for i in range(n):
        t = 2 * math.pi * (i + random.random() * 0.3) / n
        spread = math.radians(52 + random.uniform(-8, 8))
        d = Vector((math.sin(spread) * math.cos(t), math.sin(spread) * math.sin(t), math.cos(spread)))
        tube(verts, faces, tip, tip + d * random.uniform(0.22, 0.3), 0.0028, sides=4)
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    return me


def bead_mesh(name, r):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, segments=12, ring_count=8)
    ob = bpy.context.active_object
    me = ob.data
    me.name = name
    bpy.data.objects.remove(ob)
    return me


def fibonacci(n):
    golden = math.pi * (3 - math.sqrt(5))
    for i in range(n):
        z = 1 - 2 * (i + 0.5) / n
        r = math.sqrt(1 - z * z)
        th = golden * i
        yield Vector((r * math.cos(th), r * math.sin(th), z))


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    head = bpy.data.objects.new("Head", None)
    scene.collection.objects.link(head)

    thread_mat = emission("Thread", PALETTE["thread"], 0.95)
    bead_mats = [emission(k, PALETTE[k], 1.35) for k in ("gold", "coral", "teal", "lilac")]

    # The core: layered glow, hot in the middle.
    for r, col, s in ((CORE_R, "core", 1.1), (CORE_R * 0.8, "core_hot", 1.3)):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r, segments=48, ring_count=24)
        core = bpy.context.active_object
        core.data.materials.append(emission("Core_" + col, PALETTE[col], s))
        core.parent = head
    # Little florets dotting the core surface.
    floret = bead_mesh("Floret", 0.035)
    floret.materials.append(emission("Floret", PALETTE["core_hot"], 1.25))
    for d in fibonacci(90):
        ob = bpy.data.objects.new("Floret", floret)
        ob.location = d * CORE_R
        ob.parent = head
        scene.collection.objects.link(ob)

    seed_variants = [seed_mesh(f"Seed{i}", STALK_LEN * f) for i, f in enumerate((0.92, 1.0, 1.06))]
    for m in seed_variants:
        m.materials.append(thread_mat)
    bead = bead_mesh("Bead", 0.032)

    for i, d in enumerate(fibonacci(N_SEEDS)):
        if d.z < -0.72:
            continue  # leave room for the stem
        variant = random.choice(seed_variants)
        ob = bpy.data.objects.new("Seed", variant)
        ob.location = d * CORE_R
        ob.rotation_mode = "QUATERNION"
        jitter = Vector((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-1, 1))) * 0.05
        ob.rotation_quaternion = (d + jitter).normalized().to_track_quat("Z", "Y")
        ob.parent = head
        scene.collection.objects.link(ob)

        b = bpy.data.objects.new("Bead", bead.copy())
        b.data.materials.append(bead_mats[i % 4])
        length = variant.vertices[5].co.z
        b.location = d * CORE_R + (d + jitter).normalized() * length
        b.parent = head
        scene.collection.objects.link(b)

    # Stem: a gentle curve down and out of frame.
    curve = bpy.data.curves.new("Stem", "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = 0.045
    curve.bevel_resolution = 4
    sp = curve.splines.new("BEZIER")
    sp.bezier_points.add(1)
    p0, p1 = sp.bezier_points
    p0.co = (0, 0, -CORE_R * 0.9)
    p0.handle_left = (0, 0, -CORE_R * 0.5)
    p0.handle_right = (0.02, 0, -1.2)
    p1.co = (-0.35, 0.05, -3.2)
    p1.handle_left = (-0.2, 0, -2.4)
    p1.handle_right = (-0.45, 0, -3.8)
    stem = bpy.data.objects.new("Stem", curve)
    stem.data.materials.append(emission("Stem", PALETTE["stem"], 0.9))
    stem.parent = head
    scene.collection.objects.link(stem)
    return scene, head, seed_variants, bead_mats, thread_mat, bead


def setup_render(scene, size, samples, transparent):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            if any(d.type == kind for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == kind
                scene.cycles.device = "GPU"
                print("Rendering on", kind)
                break
        except Exception as e:  # noqa: BLE001
            print("device", kind, "unavailable:", e)
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.film_transparent = transparent
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.view_settings.view_transform = "Standard"

    world = bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (*srgb_to_linear(PALETTE["night"]), 1)
    bg.inputs["Strength"].default_value = 1.0


def add_camera(scene, distance, lens, target_z=0.0):
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = lens
    cam = bpy.data.objects.new("Cam", cam_data)
    cam.location = (0, -distance, target_z + distance * 0.18)
    direction = Vector((0, 0, target_z)) - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam)
    scene.camera = cam


def add_halo(scene, parent, radius, color, strength):
    """A soft glowing atmosphere: emissive volume inside a sphere."""
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, segments=48, ring_count=24)
    ob = bpy.context.active_object
    mat = bpy.data.materials.new("Halo")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*srgb_to_linear(color), 1)
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs[0], out.inputs["Volume"])
    ob.data.materials.append(mat)
    ob.parent = parent
    return ob


def render_frames():
    scene, head, *_ = build()
    setup_render(scene, 320, 48, transparent=True)
    add_camera(scene, 7.4, 50, target_z=-0.05)
    out = os.path.join(ROOT, "assets", "frames")
    os.makedirs(out, exist_ok=True)
    for f in range(LOOP):
        t = 2 * math.pi * f / LOOP
        head.rotation_euler = (math.radians(4) * math.sin(t + math.pi / 2), math.radians(3) * math.sin(t), math.radians(14) * math.sin(t))
        scene.render.filepath = os.path.join(out, f"idle_{f:03d}.png")
        bpy.ops.render.render(write_still=True)


def render_portrait():
    scene, head, seed_variants, bead_mats, thread_mat, bead = build()
    head.rotation_euler = (math.radians(-6), 0, math.radians(20))
    head.location = (-0.55, 0, 0)
    # A few seeds that have let go, drifting up and away.
    for i, (pos, tilt) in enumerate((((1.55, 0.2, 1.25), 35), ((2.05, -0.1, 0.55), 55), ((1.9, 0.3, 1.75), 20))):
        ob = bpy.data.objects.new("Drift", seed_variants[1])
        ob.scale = (0.75, 0.75, 0.75)
        ob.location = Vector(pos) - Vector((0, 0, 0.6))
        ob.rotation_euler = (0, math.radians(tilt), 0)
        scene.collection.objects.link(ob)
        b = bpy.data.objects.new("DriftBead", bead.copy())
        b.data.materials.append(bead_mats[(i + 1) % 4])
        b.location = ob.location + ob.rotation_euler.to_matrix() @ Vector((0, 0, STALK_LEN * 0.75))
        scene.collection.objects.link(b)
    # Stars.
    star = bead_mesh("Star", 0.012)
    star_mat = emission("Star", (0.95, 0.92, 0.85), 1.4)
    star.materials.append(star_mat)
    for _ in range(140):
        s = bpy.data.objects.new("Star", star)
        s.location = (random.uniform(-6, 6), random.uniform(3, 6), random.uniform(-3.5, 4.5))
        s.scale = [random.uniform(0.6, 2.0)] * 3
        scene.collection.objects.link(s)
    add_halo(scene, head, 0.75, PALETTE["coral"], 0.22)
    for r in (1.1, 1.35, 1.6, 1.85, 2.1, 2.4):  # nested shells fake a soft falloff
        add_halo(scene, head, r, PALETTE["lilac"], 0.006)
    setup_render(scene, 1400, 256, transparent=False)
    add_camera(scene, 8.2, 50, target_z=0.05)
    scene.render.filepath = os.path.join(ROOT, "assets", "portrait.png")
    bpy.ops.render.render(write_still=True)


if MODE == "portrait":
    render_portrait()
else:
    render_frames()
