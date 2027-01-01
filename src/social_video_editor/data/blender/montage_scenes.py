"""Blender side of the 3D montage styles. Run by adapters/blender/films.py as:

    blender --background --factory-startup --python montage_scenes.py -- spec.json

spec: {"style", "W", "H", "fps", "frames", "first", "last", "photos": [{"path", "w", "h"}], "words": [{"text", "at", "end"}],
"font", "ink", "accent", "colors", "beats", "seed", "samples", "out"}. Writes <out>/00000.jpg… and prints
"FRAME k" after each one. Only bpy and the standard library are used here (this file runs in Blender's Python).
"""
import json
import math
import random
import sys

import bpy

spec = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
FPS, N, W, H = spec["fps"], spec["frames"], spec["W"], spec["H"]
DUR = N / FPS
rnd = random.Random(spec.get("seed", 7))


def linear(rgb):
    return tuple(((c / 255) / 12.92 if c <= 10 else (((c / 255) + 0.055) / 1.055) ** 2.4) for c in rgb)


COLORS = [linear(c) for c in spec["colors"]]
INK, ACCENT = linear(spec["ink"]), linear(spec["accent"])

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = W, H, 100
scene.render.fps = int(FPS)
scene.frame_start, scene.frame_end = 1, N
scene.eevee.taa_render_samples = int(spec.get("samples", 24))
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = 0.45
scene.view_settings.view_transform = "Standard"
scene.render.image_settings.file_format = "JPEG"
scene.render.image_settings.quality = 96
world = scene.world = bpy.data.worlds.new("night")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.004, 0.001, 0.012, 1)


def glow(name, color=None, image=None, strength=1.0, far=0.0, near=0.0):
    """An emission material; far > 0: it fades to nothing between `near` and `far` units from the camera."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    out, em = t.nodes.new("ShaderNodeOutputMaterial"), t.nodes.new("ShaderNodeEmission")
    if image is not None:
        tex = t.nodes.new("ShaderNodeTexImage")
        tex.image, tex.extension = image, "EXTEND"
        t.links.new(tex.outputs[0], em.inputs[0])
    else:
        em.inputs[0].default_value = (*color, 1)
    em.inputs[1].default_value = strength
    if far > 0:
        cam, ramp = t.nodes.new("ShaderNodeCameraData"), t.nodes.new("ShaderNodeMapRange")
        ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = near, far
        ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = strength, 0.0
        t.links.new(cam.outputs["View Distance"], ramp.inputs[0])
        t.links.new(ramp.outputs[0], em.inputs[1])
    t.links.new(em.outputs[0], out.inputs[0])
    return m


def mesh(name, verts, faces, material, uv=False, parent=None):
    d = bpy.data.meshes.new(name)
    d.from_pydata(verts, [], faces)
    if uv:
        layer = d.uv_layers.new()
        for loop, c in zip(layer.data, [(0, 0), (1, 0), (1, 1), (0, 1)]):
            loop.uv = c
    d.materials.append(material)
    o = bpy.data.objects.new(name, d)
    scene.collection.objects.link(o)
    o.parent = parent
    return o


def plane(name, w, h, material, z=0.0, parent=None):
    return mesh(name, [(-w / 2, -h / 2, z), (w / 2, -h / 2, z), (w / 2, h / 2, z), (-w / 2, h / 2, z)], [(0, 1, 2, 3)],
                material, uv=True, parent=parent)


def edge(name, w, h, line, material, parent):
    """A thin frame around a w×h photo."""
    a, b, c, d = w / 2, h / 2, w / 2 + line, h / 2 + line
    v = [(-a, -b, 0), (a, -b, 0), (a, b, 0), (-a, b, 0), (-c, -d, 0), (c, -d, 0), (c, d, 0), (-c, d, 0)]
    return mesh(name, v, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], material, parent=parent)


_photo_materials = {}


def photo(k, area, **fade):
    """Photo k (they repeat when there are not enough) as an empty holding its picture and its neon edge."""
    p = spec["photos"][k % len(spec["photos"])]
    w = math.sqrt(area * p["w"] / p["h"])
    h = area / w
    if p["path"] not in _photo_materials:
        _photo_materials[p["path"]] = glow(f"photo{k}", image=bpy.data.images.load(p["path"]), **fade)
    hold = bpy.data.objects.new(f"hold{k}", None)
    scene.collection.objects.link(hold)
    plane(f"pic{k}", w, h, _photo_materials[p["path"]], parent=hold)
    edge(f"edge{k}", w, h, 0.035, EDGES[k % len(EDGES)], hold)
    return hold, w, h


def text(body, size, material, extrude=0.06):
    d = bpy.data.curves.new(body, "FONT")
    d.body, d.align_x, d.align_y, d.extrude = body, "CENTER", "CENTER", extrude
    if spec.get("font"):
        d.font = bpy.data.fonts.load(spec["font"], check_existing=True)
    d.size = 1.0
    d.materials.append(material)
    o = bpy.data.objects.new(body, d)
    scene.collection.objects.link(o)
    bpy.context.view_layer.update()
    s = size / max(o.dimensions.x, 1e-3)
    return o, s


def key(o, path, frame, value, constant=False):
    setattr(o, path, value)
    o.keyframe_insert(path, frame=frame)
    if constant:
        KEPT.append(o)


KEPT = []


def hold_keys():
    """Values that jump (a word that appears) do not slide from one key to the next."""
    for o in KEPT:
        act = o.animation_data.action
        curves = act.fcurves if hasattr(act, "fcurves") else [c for la in act.layers for st in la.strips
                                                              for bag in st.channelbags for c in bag.fcurves]
        for c in curves:
            if c.data_path != "hide_render":
                continue
            for p in c.keyframe_points:
                p.interpolation = "CONSTANT"


def diamonds(n, place, size, fade):
    mats = [glow(f"spark{i}", color=c, strength=2.2, **fade) for i, c in enumerate(COLORS)]
    for i in range(n):
        s = rnd.uniform(*size)
        o = mesh(f"d{i}", [(0, -s, 0), (s, 0, 0), (0, s, 0), (-s, 0, 0)], [(0, 1, 2, 3)], mats[i % len(mats)])
        o.location = place(i)
        turn = rnd.uniform(-1, 1)
        for f, r in ((1, 0.0), (N, turn * DUR * 2)):
            key(o, "rotation_euler", f, (r, r * 0.7, turn))


def beat_kick(t, decay=0.14):
    past = [t - b for b in spec["beats"] if b <= t]
    return math.exp(-min(past) / decay) if past else 0.0


camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
scene.collection.objects.link(camera)
scene.camera = camera


def tunnel():
    speed, kick = spec.get("speed", 9.0), 5.0
    z, path = 0.0, []
    for f in range(N + 2):                                        # the camera pushes forward on every beat
        path.append(z)
        z -= (speed + kick * beat_kick(f / FPS, 0.18)) / FPS
    length = -path[-1] + 34
    step = spec.get("step", 0.62)
    fade = {"near": 7.0, "far": 30.0}
    for k in range(int(length / step)):
        hold, w, h = photo(k, rnd.uniform(3.0, 4.6), **fade)
        a = k * 2.399963 + rnd.uniform(-0.2, 0.2)                 # golden angle: no two neighbors overlap
        rx, ry = 1.15 + w / 2, 1.95 + h / 2
        hold.location = (rx * math.cos(a), ry * math.sin(a), -4.0 - k * step)
        hold.rotation_euler = (0.42 * math.sin(a), -0.55 * math.cos(a), rnd.uniform(-0.16, 0.16))
    diamonds(260, lambda i: (rnd.uniform(-3.4, 3.4), rnd.uniform(-5, 5), -rnd.uniform(0, length)), (0.02, 0.075), fade)
    for i, w in enumerate(spec["words"]):
        o, s = text(w["text"], 2.9, glow(f"word{i}", color=(INK, ACCENT)[i % 2], strength=2.4))
        f0, f1 = int(w["at"] * FPS), int(min(w.get("end") or DUR, DUR) * FPS)
        for f in range(f0, f1 + 1):                               # it goes ahead of the camera, which gains on it
            near = (f - f0) / max(f1 - f0, 1)                     # but never passes it: at 2.9 it is as wide as the frame
            key(o, "location", f + 1, (0, 0.1, path[min(f, N)] - 9.0 + 6.1 * near ** 1.6))
        for j, tall in enumerate((1.0, 0.7, 0.4, 0.15, 0.03)):    # and it shuts like an eye
            key(o, "scale", max(f1 - 4, f0) + 1 + j, (s, s * 1.5 * tall, s), True)
        key(o, "hide_render", 1, f0 > 0, True)
        key(o, "hide_render", f0 + 1, False, True)
        key(o, "hide_render", max(f1 - 4, f0) + 6, True, True)
    camera.data.lens_unit, camera.data.angle = "FOV", math.radians(88)
    camera.data.dof.use_dof, camera.data.dof.aperture_fstop, camera.data.dof.focus_distance = True, 2.2, 7.0
    for f in range(N + 1):
        t = f / FPS
        key(camera, "location", f + 1, (0.28 * math.sin(t * 1.1), 0.22 * math.sin(t * 0.8 + 1), path[f]))
        key(camera, "rotation_euler", f + 1, (0.03 * math.sin(t * 0.9), 0.04 * math.sin(t * 0.7), 0.20 * math.sin(t * 0.55)))


HUB = 4.5


def fireworks():
    """Bursts of diamonds behind the wheel, one every other beat."""
    for i, b in enumerate([b for b in spec["beats"] if b < DUR][::2]):
        cx, cz, r = rnd.uniform(-4.0, 4.0), rnd.uniform(7.5, 11.0), rnd.uniform(2.6, 4.2)
        m = glow(f"fire{i}", color=COLORS[i % len(COLORS)], strength=4.0)
        f0 = int(b * FPS) + 1
        for j in range(60):
            a, far = rnd.uniform(0, 2 * math.pi), r * rnd.uniform(0.35, 1.0)
            o = mesh(f"f{i}_{j}", [(0, 0, -0.10), (0.05, 0, 0), (0, 0, 0.26), (-0.05, 0, 0)], [(0, 1, 2, 3)], m)
            o.rotation_euler = (0, math.pi / 2 - a, 0)
            for k in range(0, 31, 5):
                p = k / 30
                d = far * (1 - (1 - p) ** 3)
                key(o, "location", f0 + k, (cx + d * math.cos(a), 5.5, cz + d * math.sin(a) - 0.9 * p * p))
                key(o, "scale", f0 + k, (1 - p,) * 3)
            key(o, "hide_render", 1, f0 > 1, True)
            key(o, "hide_render", f0, False, True)


def wheel():
    cabins, R = int(spec.get("cabins", 12)), 3.15
    scene.eevee.use_raytracing = True
    hub = bpy.data.objects.new("hub", None)
    scene.collection.objects.link(hub)
    hub.location = (0, 0, HUB)
    ring = [glow(f"ring{i}", color=c, strength=3.2) for i, c in enumerate((INK, ACCENT))]
    for r, m, thick in ((R, ring[0], 0.030), (R - 0.55, ring[1], 0.018), (0.55, ring[0], 0.03)):
        bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=thick, major_segments=160, minor_segments=8,
                                         rotation=(math.pi / 2, 0, 0))
        o = bpy.context.object
        o.data.materials.append(m)
        o.parent = hub
    for k in range(cabins * 2):
        a = k * math.pi / cabins
        bpy.ops.mesh.primitive_cylinder_add(radius=0.011, depth=R - 0.55, vertices=6,
                                            location=((R + 0.55) / 2 * math.cos(a), 0, (R + 0.55) / 2 * math.sin(a)),
                                            rotation=(0, math.pi / 2 - a, 0))
        o = bpy.context.object
        o.data.materials.append(ring[k % 2])
        o.parent = hub
    turn = spec.get("turn", 0.55)
    for k in range(cabins):
        hold, w, h = photo(k, 2.35)
        for f in range(0, N + 1, 2):                              # cabins hang: they go round without turning over
            a = k * 2 * math.pi / cabins + turn * f / FPS
            key(hold, "location", f + 1, (R * math.cos(a), -0.12 - 0.02 * k, HUB + R * math.sin(a)))
        hold.rotation_euler = (math.pi / 2, 0, 0)
    for f in (1, N + 1):
        key(hub, "rotation_euler", f, (0, -turn * (f - 1) / FPS, 0))
    for c in _curves(hub):
        for p in c.keyframe_points:
            p.interpolation = "LINEAR"
    water = bpy.data.materials.new("water")
    water.use_nodes = True
    t = water.node_tree
    b = t.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value, b.inputs["Metallic"].default_value = (0.35, 0.3, 0.5, 1), 1.0
    b.inputs["Roughness"].default_value = 0.10
    noise, bump, place, coord = (t.nodes.new(n) for n in ("ShaderNodeTexNoise", "ShaderNodeBump", "ShaderNodeMapping", "ShaderNodeTexCoord"))
    noise.inputs["Scale"].default_value, bump.inputs["Strength"].default_value = 2.2, 0.16
    place.inputs["Scale"].default_value = (0.7, 2.6, 1)
    t.links.new(coord.outputs["Object"], place.inputs[0])
    t.links.new(place.outputs[0], noise.inputs["Vector"])
    t.links.new(noise.outputs[0], bump.inputs["Height"])
    t.links.new(bump.outputs[0], b.inputs["Normal"])
    for f, y in ((1, 0.0), (N + 1, -0.35 * DUR)):
        place.inputs["Location"].default_value = (0, y, 0)
        place.inputs["Location"].keyframe_insert("default_value", frame=f)
    mesh("water", [(-40, -30, 0), (40, -30, 0), (40, 40, 0), (-40, 40, 0)], [(0, 1, 2, 3)], water)
    fireworks()
    diamonds(170, lambda i: (rnd.uniform(-9, 9), rnd.uniform(3, 16), rnd.uniform(0.5, 17)), (0.02, 0.07), {})
    for i, w in enumerate(spec["words"]):
        o, s = text(w["text"], 3.9, glow(f"word{i}", color=(ACCENT, INK)[i % 2], strength=2.6))
        o.location, o.rotation_euler, o.scale = (0, -0.75, HUB), (math.pi / 2, 0, 0), (s, s * 1.3, s)
        f0, f1 = int(w["at"] * FPS), int((w.get("end") or DUR + 1) * FPS)
        key(o, "hide_render", 1, f0 > 0, True)
        key(o, "hide_render", f0 + 1, False, True)
        key(o, "hide_render", f1 + 1, True, True)
    camera.data.lens_unit, camera.data.angle = "FOV", math.radians(62)
    for f in range(N + 1):
        p = f / max(N, 1)
        out = 1 - (1 - p) ** 2.6                                  # it pulls away fast and settles
        y, z = -4.4 - 5.0 * out, 5.4 - 2.3 * out
        x = 1.5 * (1 - out)
        key(camera, "location", f + 1, (x, y, z))
        key(camera, "rotation_euler", f + 1, (math.pi / 2 + math.atan2(4.0 - z, -y), 0, math.atan2(x, -y)))


def _curves(o):
    act = o.animation_data.action
    return act.fcurves if hasattr(act, "fcurves") else [c for la in act.layers for st in la.strips
                                                        for bag in st.channelbags for c in bag.fcurves]


EDGES = [glow(f"neon{i}", color=c, strength=2.8, **({"near": 7.0, "far": 30.0} if spec["style"] == "tunnel" else {}))
         for i, c in enumerate(COLORS)]
{"tunnel": tunnel, "wheel": wheel}[spec["style"]]()
hold_keys()
for f in spec.get("only") or range(spec.get("first", 0), spec.get("last", N)):
    scene.frame_set(f + 1)
    scene.render.filepath = f"{spec['out']}/{f:05d}.jpg"
    bpy.ops.render.render(write_still=True)
    print(f"FRAME {f}", flush=True)
