"""Blender side of the synthetic trip (run by _trip.py): low-poly places that never existed, one picture each.

    blender --background --factory-startup --python _trip_scene.py -- pictures.json

pictures.json: {"width", "height", "pictures": [{"path", "kind", "mood", "turn", "seed"}]}. Kinds: lighthouse, palm,
windmill, balloon, boat, traveler. Moods: day, sunset, night. Only bpy and the standard library (Blender's own Python).
"""
import json
import math
import random
import sys

import bpy
from mathutils import Vector

job = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))

SKIES = {  # horizon, middle, top, sun color, sun strength, sky strength, sun height (degrees), sea
    "day": ((0.78, 0.93, 1.0), (0.30, 0.66, 0.95), (0.06, 0.30, 0.78), (1.0, 0.95, 0.84), 4.2, 0.85, 46, (0.02, 0.36, 0.46)),
    "sunset": ((1.0, 0.50, 0.16), (0.92, 0.25, 0.27), (0.20, 0.09, 0.36), (1.0, 0.56, 0.26), 3.6, 0.62, 13, (0.20, 0.09, 0.20)),
    "night": ((0.10, 0.10, 0.34), (0.025, 0.03, 0.15), (0.005, 0.007, 0.05), (0.45, 0.58, 1.0), 1.5, 0.55, 38, (0.01, 0.03, 0.10)),
}
RED, WHITE, CREAM = (0.78, 0.05, 0.05), (0.92, 0.90, 0.86), (0.90, 0.74, 0.50)
SAND, ROCK, GREEN = (0.88, 0.66, 0.38), (0.20, 0.17, 0.18), (0.07, 0.36, 0.11)
WOOD, NAVY, YELLOW = (0.30, 0.14, 0.06), (0.03, 0.09, 0.30), (1.0, 0.56, 0.04)
WARM = (1.0, 0.62, 0.20)
LIT = 1.5                              # more than this burns a warm light to white


def material(color, rough=0.6, light=0.0, metal=0.0):
    m = bpy.data.materials.new("m")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if light:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = light
    return m


def dress(o, mat, smooth=False, bevel=0.0):
    o.data.materials.clear()
    o.data.materials.append(mat)
    if smooth:
        o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
    if bevel:
        b = o.modifiers.new("b", "BEVEL")
        b.width, b.segments = bevel, 3
    return o


def cone(r1, r2, h, at, mat, sides=48, smooth=True, turn=(0, 0, 0)):
    bpy.ops.mesh.primitive_cone_add(vertices=sides, radius1=r1, radius2=r2, depth=h, location=at, rotation=turn)
    o = dress(bpy.context.object, mat)
    if smooth:
        for p in o.data.polygons:
            p.use_smooth = abs(p.normal.z) < 0.95
    return o


def ball(r, at, mat, scale=(1, 1, 1), detail=3, smooth=True):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=detail, radius=r, location=at)
    bpy.context.object.scale = scale
    return dress(bpy.context.object, mat, smooth)


def box(size, at, mat, turn=(0, 0, 0), bevel=0.03):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at, rotation=turn)
    o = bpy.context.object
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return dress(o, mat, bevel=bevel)


def rod(a, b, r, mat, r2=None):
    a, b = Vector(a), Vector(b)
    o = cone(r, r if r2 is None else r2, (b - a).length, (a + b) / 2, mat, 16)
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = (b - a).to_track_quat("Z", "Y")
    return o


def sheet(verts, faces, mat, thick=0.03):
    d = bpy.data.meshes.new("s")
    d.from_pydata(verts, [], faces)
    o = bpy.data.objects.new("s", d)
    bpy.context.scene.collection.objects.link(o)
    o.modifiers.new("t", "SOLIDIFY").thickness = thick
    return dress(o, mat, True)


def rocks(rnd, n, spread, color, size=(0.35, 0.75)):
    mat = material(color, 0.9)
    for k in range(n):
        a = k / n * math.tau + rnd.uniform(-0.3, 0.3)
        r = rnd.uniform(*size)
        o = ball(r, (math.cos(a) * spread, math.sin(a) * spread, rnd.uniform(-0.1, 0.12)), mat, (1, rnd.uniform(0.7, 1.1), rnd.uniform(0.5, 0.8)), 2, False)
        for v in o.data.vertices:
            v.co *= rnd.uniform(0.88, 1.1)


def lighthouse(rnd, night):
    rocks(rnd, 9, 1.0, ROCK)
    ball(1.05, (0, 0, -0.1), material(ROCK, 0.9), (1, 1, 0.55), 2, False)
    bands, z, r = 6, 0.35, 0.82
    for k in range(bands):
        cone(r, r - 0.07, 0.62, (0, 0, z + 0.31), material(RED if k % 2 else WHITE, 0.45))
        z, r = z + 0.62, r - 0.07
    for h in (1.3, 2.5, 3.5):
        box((0.20, 0.12, 0.32), (0, -0.84 + 0.113 * (h - 0.35), h), material(WARM if night else NAVY, 0.3, LIT if night else 0), bevel=0.02)
    cone(0.66, 0.66, 0.10, (0, 0, z + 0.05), material(NAVY, 0.4))
    for k in range(14):
        a = k / 14 * math.tau
        rod((math.cos(a) * 0.61, math.sin(a) * 0.61, z + 0.1), (math.cos(a) * 0.61, math.sin(a) * 0.61, z + 0.34), 0.014, material(WHITE))
    bpy.ops.mesh.primitive_torus_add(major_radius=0.61, minor_radius=0.02, location=(0, 0, z + 0.34))
    dress(bpy.context.object, material(WHITE), True)
    cone(0.32, 0.32, 0.56, (0, 0, z + 0.38), material(WARM, 0.2, LIT if night else 0.8))
    for k in range(8):
        a = k / 8 * math.tau
        rod((math.cos(a) * 0.33, math.sin(a) * 0.33, z + 0.1), (math.cos(a) * 0.33, math.sin(a) * 0.33, z + 0.66), 0.018, material(NAVY))
    cone(0.46, 0.03, 0.42, (0, 0, z + 0.87), material(RED, 0.4))
    ball(0.07, (0, 0, z + 1.11), material(YELLOW, 0.3))


def palm(rnd, night):
    ball(1.5, (0, 0, -0.42), material(SAND, 0.95), (1, 1, 0.42), 4)
    trunk, leaf = [material(c, 0.85) for c in ((0.42, 0.22, 0.10), (0.33, 0.16, 0.07))], material(GREEN, 0.5)
    spine = [Vector((0.30 * math.sin(k / 12 * 1.7) - 0.05, 0, 0.1 + k * 0.33)) for k in range(13)]
    for k in range(12):
        rod(spine[k], spine[k + 1] + Vector((0, 0, 0.03)), 0.20 - 0.008 * k, trunk[k % 2], 0.155 - 0.008 * k)
    top = spine[-1]
    for k in range(11):
        a, fall = k / 11 * math.tau + 0.2, rnd.uniform(0.55, 1.05)
        verts, faces, n = [], [], 12
        side = Vector((-math.sin(a), math.cos(a), 0))
        for i in range(n + 1):
            u = i / n
            mid = top + Vector((math.cos(a), math.sin(a), 0)) * (1.75 * u) + Vector((0, 0, 0.62 * math.sin(u * 2.0) - fall * 1.5 * u * u))
            w = 0.27 * math.sin(math.pi * min(u * 0.93 + 0.07, 1)) ** 0.7 * (1.0 if i % 2 else 0.72)
            verts += [mid - side * w - Vector((0, 0, 0.10 * w / 0.27)), mid, mid + side * w - Vector((0, 0, 0.10 * w / 0.27))]
        for i in range(n):
            q = 3 * i
            faces += [(q, q + 1, q + 4, q + 3), (q + 1, q + 2, q + 5, q + 4)]
        sheet(verts, faces, leaf, 0.02)
    for k in range(4):
        ball(0.13, top + Vector((math.cos(k * 1.6) * 0.17, math.sin(k * 1.6) * 0.17, -0.14)), material(WOOD, 0.5))
    beach = ball(0.28, (0.72, -0.72, 0.34), material(RED, 0.3), detail=4)                     # a beach ball in slices
    for c in (WHITE, YELLOW, (0.02, 0.48, 0.52)):
        beach.data.materials.append(material(c, 0.3))
    for f in beach.data.polygons:
        f.material_index = int((math.atan2(f.center.z, f.center.x) / math.tau + 0.5) * 8) % 4
    if night:
        for k in range(13):
            u = k / 12
            ball(0.055, (-1.0 + 2.0 * u, -0.9, 1.35 - 0.5 * math.sin(math.pi * u)), material(WARM, 0.3, LIT))
        for x in (-1.0, 1.0):
            rod((x, -0.9, -0.1), (x, -0.9, 1.42), 0.03, material(WOOD))


def windmill(rnd, night):
    ball(2.0, (0, 0, -0.85), material((0.16, 0.44, 0.12), 0.95), (1, 1, 0.5), 4)
    face = (0, 0, math.pi / 8)                                       # a flat side to the front, for the door and the windows
    cone(0.92, 0.55, 2.7, (0, 0, 1.45), material(WHITE, 0.8), 8, False, face)
    cone(0.98, 0.94, 0.30, (0, 0, 0.25), material(NAVY, 0.7), 8, False, face)
    cone(0.66, 0.06, 0.78, (0, 0, 3.18), material(RED, 0.6), 8, False, face)
    box((0.42, 0.16, 0.78), (0, -0.82, 0.62), material(WOOD, 0.6))
    for h in (1.55, 2.35):
        box((0.26, 0.12, 0.34), (0, -0.87 + 0.127 * h, h), material(WARM if night else NAVY, 0.3, LIT if night else 0))
    hub, tilt = Vector((0, -0.95, 2.85)), rnd.uniform(0.3, 1.1)
    rod((0, -0.3, 2.85), hub, 0.08, material(WOOD))
    ball(0.15, hub, material(YELLOW, 0.4))
    for k in range(4):
        a = tilt + k * math.pi / 2
        out, across = Vector((math.cos(a), 0, math.sin(a))), Vector((-math.sin(a), 0, math.cos(a)))
        rod(hub, hub + out * 1.75, 0.035, material(WOOD))
        c = [hub + out * 0.35, hub + out * 1.72, hub + out * 1.72 + across * 0.40, hub + out * 0.35 + across * 0.40]
        sheet([tuple(v) for v in c], [(0, 1, 2, 3)], material(CREAM, 0.8), 0.02)
        for i in range(5):
            p = hub + out * (0.42 + 0.31 * i) + Vector((0, -0.03, 0))
            rod(p, p + across * 0.40, 0.014, material(WOOD))
    for k in range(16):
        a = rnd.uniform(0, math.tau)
        x, y = math.cos(a) * rnd.uniform(1.05, 1.6), math.sin(a) * rnd.uniform(1.05, 1.6)
        ball(0.07, (x, y, 0.16 - 0.28 * ((x * x + y * y) / 2.6) ** 1.5), material(rnd.choice((RED, YELLOW, (0.9, 0.25, 0.5))), 0.5))


def balloon(rnd, night):
    colors = [RED, YELLOW, (0.02, 0.48, 0.52), WHITE]
    r, n, rings, center = 1.55, 24, 22, Vector((0, 0, 3.2))
    for side in range(n):
        verts, faces = [], []
        for i in range(rings + 1):
            p = math.pi * (0.02 + 0.90 * i / rings)
            pull = 1.0 if p < math.pi / 2 else 1.0 - 0.22 * ((p - math.pi / 2) / (math.pi / 2)) ** 1.5
            z = math.cos(p) * r * (1.08 if p < math.pi / 2 else 1.38)
            for s in range(4):
                a, puff = (side + s / 3) / n * math.tau, 1 + 0.035 * math.sin(math.pi * s / 3)
                verts.append((center.x + math.cos(a) * math.sin(p) * r * pull * puff, center.y + math.sin(a) * math.sin(p) * r * pull * puff, center.z + z))
        for i in range(rings):
            for s in range(3):
                q = i * 4 + s
                faces.append((q, q + 1, q + 5, q + 4))
        sheet(verts, faces, material(colors[side // 2 % 4], 0.5, 0.45 if night else 0.0), 0.01)
    box((0.62, 0.62, 0.48), (0, 0, 0.35), material(WOOD, 0.9), bevel=0.07)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.33, minor_radius=0.045, location=(0, 0, 0.60))
    dress(bpy.context.object, material(YELLOW, 0.5), True)
    for x in (-1, 1):
        for y in (-1, 1):
            rod((0.28 * x, 0.28 * y, 0.58), (0.36 * x, 0.36 * y, 1.28), 0.018, material(WOOD))
    ball(0.11, (0, 0, 1.02), material(WARM, 0.3, LIT), (1, 1, 1.7))


def boat(rnd, night):
    n, verts, faces = 14, [], []
    for i in range(n + 1):
        u = i / n
        w = 0.52 * math.sin(math.pi * (0.16 + 0.84 * u) ** 0.85) ** 0.75 if u < 1 else 0.0
        x, top = -1.35 + 2.85 * u, 0.50 + 0.24 * (2 * u - 0.9) ** 2
        verts += [(x, -w, top), (x * 0.93, -w * 0.55, 0.0), (x * 0.90, 0, -0.14), (x * 0.93, w * 0.55, 0.0), (x, w, top)]
    for i in range(n):
        q = 5 * i
        faces += [(q + s, q + s + 1, q + s + 6, q + s + 5) for s in range(4)] + [(q + 4, q, q + 5, q + 9)]
    faces.append((0, 4, 3, 2, 1))
    sheet(verts, faces, material(RED, 0.35), 0.03)
    box((0.95, 0.46, 0.34), (-0.25, 0, 0.72), material(WHITE, 0.5), bevel=0.06)
    for x in (-0.5, -0.1):
        box((0.20, 0.50, 0.15), (x, 0, 0.75), material(WARM if night else NAVY, 0.3, LIT if night else 0), bevel=0.02)
    rod((0.18, 0, 0.4), (0.18, 0, 4.3), 0.045, material(WOOD))
    rod((0.18, 0, 0.98), (-1.30, 0, 1.05), 0.035, material(WOOD))
    def sail(a, b, c, mat, belly):
        a, b, c, k, verts, faces, row = Vector(a), Vector(b), Vector(c), 10, [], [], []
        for i in range(k + 1):
            row.append(len(verts))
            for j in range(i + 1):
                u, v = i / k, j / max(i, 1)
                p = a.lerp(b.lerp(c, v), u)
                p.y -= belly * math.sin(math.pi * u) * math.sin(math.pi * v)
                verts.append(tuple(p))
        for i in range(k):
            for j in range(i + 1):
                faces.append((row[i] + j, row[i + 1] + j, row[i + 1] + j + 1))
                if j < i:
                    faces.append((row[i] + j, row[i + 1] + j + 1, row[i] + j + 1))
        sheet(verts, faces, mat, 0.015)
    sail((0.14, 0, 4.2), (0.14, 0, 1.08), (-1.24, 0, 1.12), material(WHITE, 0.8, 0.25 if night else 0), 0.42)
    sail((0.24, 0, 3.9), (1.42, 0, 0.80), (0.28, 0, 0.95), material(YELLOW, 0.8, 0.25 if night else 0), 0.36)
    sheet([(0.18, 0, 4.3), (0.18, 0, 4.05), (-0.25, 0.05, 4.18)], [(0, 1, 2)], material(RED, 0.6), 0.01)


def traveler(rnd, night):
    ball(1.35, (0, 0, -0.50), material(SAND, 0.95), (1, 1, 0.42), 4)
    skin, coat, pants = material((0.55, 0.28, 0.16), 0.6), material(YELLOW, 0.55), material(NAVY, 0.7)
    for x in (-1, 1):
        rod((0.24 * x, 0, 0.18), (0.17 * x, 0, 1.45), 0.17, pants, 0.20)
        ball(0.20, (0.26 * x, -0.10, 0.16), material(RED, 0.5), (0.9, 1.45, 0.72))
        shoulder, elbow, hand = (0.34 * x, 0, 2.55), (0.82 * x, -0.06, 3.02), (0.98 * x, -0.10, 3.72)
        rod(shoulder, elbow, 0.145, coat, 0.125)
        ball(0.13, elbow, coat)
        rod(elbow, hand, 0.125, coat, 0.105)
        ball(0.145, hand, skin)
    cone(0.36, 0.43, 1.10, (0, 0, 2.02), coat)
    ball(0.43, (0, 0, 2.56), coat, (1, 0.9, 0.55))
    ball(0.36, (0, 0, 1.48), pants, (1, 0.95, 0.6))
    box((0.62, 0.34, 0.90), (0, 0.48, 2.12), material(RED, 0.7), bevel=0.12)
    rod((-0.34, 0.48, 2.70), (0.34, 0.48, 2.70), 0.12, material((0.02, 0.48, 0.52), 0.7))
    for x in (-1, 1):
        rod((0.22 * x, -0.34, 2.62), (0.24 * x, -0.40, 1.80), 0.045, material(RED, 0.7))
    rod((0, 0, 2.6), (0, 0, 2.95), 0.12, skin)
    ball(0.36, (0, -0.02, 3.14), skin, (0.95, 0.95, 1.06), 4)
    for x in (-1, 1):
        ball(0.042, (0.12 * x, -0.345, 3.18), material((0.02, 0.01, 0.01), 0.2))
    smile = [Vector((0.15 * math.cos(a), -0.350 + 0.02 * abs(math.cos(a)), 3.07 + 0.09 * math.sin(a))) for a in [math.pi * (1.12 + 0.76 * k / 8) for k in range(9)]]
    for a, b in zip(smile, smile[1:]):
        rod(a, b, 0.014, material((0.25, 0.03, 0.03)))
    cone(0.62, 0.60, 0.05, (0, 0.02, 3.34), material(CREAM, 0.8))
    cone(0.37, 0.30, 0.32, (0, 0.02, 3.50), material(CREAM, 0.8))
    cone(0.375, 0.36, 0.08, (0, 0.02, 3.40), material(RED, 0.8))


KINDS = {"lighthouse": (lighthouse, 2.45, 13.0), "palm": (palm, 2.35, 12.8), "windmill": (windmill, 2.15, 12.0), "balloon": (balloon, 2.55, 13.2),
         "boat": (boat, 2.15, 12.0), "traveler": (traveler, 1.95, 11.0)}


def surroundings(mood, rnd, kind):
    low, mid, high, sun_color, sun_power, sky_power, height, sea = SKIES[mood]
    world = bpy.context.scene.world = bpy.data.worlds.new("sky")
    world.use_nodes = True
    t = world.node_tree
    where, split, ramp = (t.nodes.new(f"ShaderNode{n}") for n in ("TexCoord", "SeparateXYZ", "ValToRGB"))
    t.links.new(where.outputs["Generated"], split.inputs[0])
    t.links.new(split.outputs["Z"], ramp.inputs[0])
    marks = ramp.color_ramp.elements
    marks[0].position, marks[0].color = 0.0, (*low, 1)
    marks[1].position, marks[1].color = 0.55, (*high, 1)
    marks.new(0.17).color = (*mid, 1)
    t.links.new(ramp.outputs[0], t.nodes["Background"].inputs[0])
    t.nodes["Background"].inputs[1].default_value = sky_power
    bpy.ops.object.light_add(type="SUN", rotation=(math.radians(90 - height), 0, math.radians(-38)))
    bpy.context.object.data.energy, bpy.context.object.data.color, bpy.context.object.data.angle = sun_power, sun_color, 0.03
    bpy.ops.object.light_add(type="AREA", location=(-4, -7, 4))                   # a soft fill, so the subject is never in the dark
    fill = bpy.context.object
    fill.data.energy, fill.data.size, fill.data.color = {"day": 120, "sunset": 260, "night": 620}[mood], 6, (1, 0.86, 0.72)
    fill.rotation_euler = (Vector((0, 0, 2)) - fill.location).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 120, -0.12))
    water = material(sea, 0.16)
    wt, b = water.node_tree, water.node_tree.nodes["Principled BSDF"]
    noise, bump, co, scale = (wt.nodes.new(f"ShaderNode{n}") for n in ("TexNoise", "Bump", "TexCoord", "Mapping"))
    scale.inputs["Scale"].default_value = (0.7, 2.2, 1)
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value, bump.inputs["Strength"].default_value = 1.3, 4, 0.32
    wt.links.new(co.outputs["Object"], scale.inputs[0])
    wt.links.new(scale.outputs[0], noise.inputs["Vector"])
    wt.links.new(noise.outputs[0], bump.inputs["Height"])
    wt.links.new(bump.outputs[0], b.inputs["Normal"])
    dress(bpy.context.object, water)
    far = material(tuple(0.55 * a + 0.45 * c for a, c in zip(mid, (0.05, 0.12, 0.16))), 1.0)
    for k in range(7):                                                            # islands on the horizon
        x = -58 + 19 * k + rnd.uniform(-5, 5)
        ball(1, (x, 78 + rnd.uniform(0, 14), -0.6), far, (rnd.uniform(8, 15), 5, rnd.uniform(3, 8)), 3)
    if mood == "sunset":
        ball(4.2, (-15, 96, 9.0), material((1.0, 0.70, 0.28), 1, 1.7), detail=4)
    elif mood == "day":
        cloud = material((1, 1, 1), 1, 0.35)
        for _ in range(6):
            x, z = rnd.uniform(-34, 34), rnd.uniform(15, 40)
            for k in range(5):
                ball(rnd.uniform(1.6, 3.2), (x + 2.6 * k, 84, z + rnd.uniform(-0.6, 0.9)), cloud, (1.25, 0.8, 0.72))
    else:
        star = material((0.9, 0.94, 1), 1, 7.0)
        for _ in range(130):
            ball(rnd.uniform(0.05, 0.17), (rnd.uniform(-44, 44), 92, rnd.uniform(8, 58)), star, detail=1)
        ball(3.4, (13, 94, 30), material((1.0, 0.90, 0.66), 1, 1.05), detail=4)
        lamp = material(WARM, 1, LIT)
        for _ in range(46):                                                       # the lights of a town far away
            ball(rnd.uniform(0.10, 0.22), (rnd.uniform(-36, 36), 72, rnd.uniform(0.3, 2.6)), lamp, detail=1)
    if kind in ("windmill", "traveler", "palm"):
        for k in range(3):
            ball(1, (rnd.choice((-1, 1)) * rnd.uniform(5, 10), rnd.uniform(9, 24), -0.5), material(GREEN, 0.9), (2.4, 2.0, rnd.uniform(0.8, 1.6)), 3)


def take(p):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene, rnd = bpy.context.scene, random.Random(p["seed"])
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 48
    scene.eevee.use_raytracing = True
    scene.render.resolution_x, scene.render.resolution_y = job["width"], job["height"]
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.file_format, scene.render.image_settings.quality = "JPEG", 94
    build, middle, far = KINDS[p["kind"]]
    surroundings(p["mood"], rnd, p["kind"])
    before = set(bpy.data.objects)
    build(rnd, p["mood"] == "night")
    bpy.ops.object.empty_add()
    stand = bpy.context.object
    for o in set(bpy.data.objects) - before - {stand}:
        o.parent = stand
    stand.rotation_euler.z = math.radians(p["turn"])
    bpy.ops.object.camera_add(location=(0, -far, middle * 0.62))
    cam = scene.camera = bpy.context.object
    cam.data.lens, cam.data.sensor_width = 50, 27
    cam.rotation_euler = (Vector((0, 0, middle)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = p["path"]
    bpy.ops.render.render(write_still=True)
    print("TAKEN", p["path"], flush=True)


for picture in job["pictures"]:
    take(picture)
