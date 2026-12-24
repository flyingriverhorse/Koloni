"""The website's scene, the hive at work, as numbered frames, with Blender (5.3.1) beside bee.py:

    blender -b --factory-startup -P scripts/brand/hive.py -- --out pages/assets/hive

Makes FOLDER/000.webp ... and FOLDER/anchors.json: where in each picture, 0 to 1, the things stand
that pages/scene.js pins words to. A frame that is there already is not made again, so a run that
was cut off goes on. Ten frames, then a short rest for the machine.

The story goes from 0 to 5, a stop at each whole number: 0 the comb at rest, 1 a message lights the
bee's cell, 2 light runs to four cells and they open, 3 one of them at work on its branch, 4 its
work waits, 5 everything is back in one comb. Blue goes out, honey comes back.
"""

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).parent))
from bee import bee, lamp, linear, material, render, scene, solid, surroundings

ask = argparse.ArgumentParser()
ask.add_argument("--out", type=Path, required=True)
ask.add_argument("--frames", type=int, default=51, help="how many from the first stop to the last")
ask.add_argument("--only", help="these frames, by number: 0,10,20")
ask.add_argument("--size", default="960x540")
ask.add_argument("--samples", type=int, default=32)
ask.add_argument("--quality", type=int, default=74)
ask.add_argument("--shift", type=float, default=0.17, help="how far right of the middle it stands")
ask.add_argument("--look", choices=("charcoal", "night"), default="night")
A = ask.parse_args(sys.argv[sys.argv.index("--") + 1 :])

SIDE = 1.1  # from the middle of a cell to its corner, with the seam the light runs in
BLUE, HONEY = "12B4FF", "FFA412"
WAX, DEEP, SKY = {
    "charcoal": ("1B1F25", "111317", ("6E3000", "D2CCC2")),
    "night": ("14203F", "0A1024", ("0A2A7A", "B9CCF2")),
}[A.look]


def middle(column, row):
    return SIDE * math.sqrt(3) * (column + row / 2), SIDE * 1.5 * row


def corner(x, y, degrees):
    a = math.radians(degrees)
    return x + SIDE * math.cos(a), y + SIDE * math.sin(a)


def hexagon(size, bevel, r):
    """A cell's outline, its corners round, `bevel` further in: the soft edge grows out of it."""
    out, size = [], size - (bevel + r) / math.cos(math.pi / 6)
    for i in range(6):
        turn = math.pi / 2 + i * math.pi / 3
        for k in range(9):
            a = turn + math.pi / 3 * (k / 8 - 0.5)
            x, y = size * math.cos(turn) + r * math.cos(a), size * math.sin(turn) + r * math.sin(a)
            out.append((x, y))
    return out


def lit(name, dark, glow, rough, **more):
    """`dark` until the object's own colour is turned up (its alpha), then that colour, glowing."""
    m = material(name, dark, dark, -1, 1, rough, Specular_Tint=(1, 1, 1, 1), **more)
    t = m.node_tree
    node = t.nodes["Principled BSDF"]
    own, mix, strength = (t.nodes.new(f"ShaderNode{k}") for k in ("ObjectInfo", "Mix", "Math"))
    mix.data_type, strength.operation = "RGBA", "MULTIPLY"
    a, b = (s for s in mix.inputs if s.type == "RGBA")
    a.default_value, strength.inputs[1].default_value = linear(dark), glow
    t.links.new(own.outputs["Alpha"], mix.inputs[0])
    t.links.new(own.outputs["Color"], b)
    t.links.new(next(s for s in mix.outputs if s.type == "RGBA"), node.inputs["Base Color"])
    t.links.new(own.outputs["Color"], node.inputs["Emission Color"])
    t.links.new(own.outputs["Alpha"], strength.inputs[0])
    t.links.new(strength.outputs[0], node.inputs["Emission Strength"])
    return m


def tint(body, code, much):
    body.color = (*linear(code)[:3], much)


def blend(a, b, f):
    return "".join(
        f"{round(x + (y - x) * f):02X}"
        for x, y in zip(bytes.fromhex(a), bytes.fromhex(b), strict=True)
    )


wax = lit("wax", WAX, 0.10, 0.42, Coat_Weight=0.25, Coat_Roughness=0.2)
floor = lit("floor", DEEP, 0.55, 0.5, Coat_Weight=0.2, Coat_Roughness=0.3)
light = lit("light", "05070C", 2.6, 0.4)
ink = material("ink", "0B1020", "0B1020", -1, 1, 0.25, Coat_Weight=0.5, Coat_Roughness=0.15)
bead = lit("bead", WAX, 0.7, 0.3, Coat_Weight=0.4, Coat_Roughness=0.08)

RING = solid("ring", [hexagon(1.0, 0.06, 0.12), hexagon(0.76, -0.06, 0.12)], 0.42, 0.06, 0, wax)
FLOOR = solid("floor", [hexagon(0.82, 0.03, 0.09)], 0.1, 0.03, 0, floor)


def twin(body, x, y, z):
    one = bpy.data.objects.new(body.name, body.data)
    one.location = (x, y, z)
    tint(one, HONEY, 0)
    scene.collection.objects.link(one)
    return one


def strokes(name, lines, width, mat):
    """Round strokes, each a line through its points, as one object standing on 0, 0, 0."""
    c = bpy.data.curves.new(name, "CURVE")
    c.dimensions, c.bevel_depth, c.bevel_resolution, c.use_fill_caps = "3D", width, 8, True
    c.bevel_factor_mapping_start = c.bevel_factor_mapping_end = "SPLINE"
    c.materials.append(mat)
    for line in lines:
        s = c.splines.new("POLY")
        s.points.add(len(line) - 1)
        for p, at in zip(s.points, line, strict=True):
            p.co = (*at, 0, 1) if len(at) == 2 else (*at, 1)
    b = bpy.data.objects.new(name, c)
    scene.collection.objects.link(b)
    return b


def round_line(x, y, r, start=0, end=360):
    turns = (math.radians(start + (end - start) * k / 40) for k in range(41))
    return [(x + r * math.cos(t), y + r * math.sin(t)) for t in turns]


# The four agents: where, the way from the bee, and the sign of what they do.
AGENTS = {
    "coder": (
        (2, -1),
        -30,
        [[(-0.36, 0.24), (-0.1, 0), (-0.36, -0.24)], [(0.06, -0.24), (0.36, -0.24)]],
    ),
    "tester": ((1, 1), 30, [[(-0.34, 0.0), (-0.1, -0.24), (0.36, 0.26)]]),
    "reviewer": ((-1, 2), 90, [round_line(-0.08, 0.08, 0.25), [(0.1, -0.1), (0.34, -0.34)]]),
    "researcher": (
        (-2, 1),
        150,
        [[(-0.32, 0.22), (0.32, 0.22)], [(-0.32, 0), (0.32, 0)], [(-0.32, -0.22), (0.08, -0.22)]],
    ),
}
PLACES = {place: name for name, (place, _, _) in AGENTS.items()}

random.seed(11)
comb, rings, floors = [], {}, {}
for row in range(-7, 17):
    for column in range(-20, 21):
        x, y = middle(column, row)
        if abs(x) > 17 + y / 3:
            continue
        name = "bee" if (column, row) == (0, 0) else PLACES.get((column, row))
        z = 0 if name else random.uniform(-0.26, 0.08) - 0.008 * math.hypot(x, y)
        low = -0.34 if random.random() < 0.6 else 0.16  # open, or closed with a lid
        ring, inside = twin(RING, x, y, z), twin(FLOOR, x, y, z + low)
        if name:
            rings[name], floors[name] = ring, inside
        else:
            comb.append((math.hypot(x, y), random.random(), inside))
RING.hide_render = FLOOR.hide_render = True

before = set(scene.objects)
bee()
stand = bpy.data.objects.new("stand", None)
scene.collection.objects.link(stand)
for part in set(scene.objects) - before - {stand}:
    part.parent = stand
stand.scale = (0.74, 0.74, 0.74)
stand.rotation_euler = (math.radians(24), 0, math.radians(-8))

SEAM = 0.2  # how high in the seam the light runs
zigzag = [(-0.5 * math.sqrt(3) * SIDE * k, -SIDE * (0.5 if k % 2 else 1)) for k in range(17, 0, -1)]
message = strokes("message", [[(x, y, SEAM) for x, y in zigzag]], 0.05, light)
halo = strokes(
    "halo",
    [[(*corner(0, 0, 210 + 60 * k * s), SEAM) for k in range(4)] for s in (1, -1)],
    0.05,
    light,
)
out, back, signs = {}, {}, {}
for name, (place, turn, lines) in AGENTS.items():
    x, y = middle(*place)
    ways = [
        [
            (*corner(0, 0, turn), SEAM),
            *((*corner(x, y, turn + 180 + 60 * k * s), SEAM) for k in range(4)),
        ]
        for s in (1, -1)
    ]
    out[name] = strokes("out", ways, 0.05, light)
    back[name] = strokes("back", ways, 0.062, light)
    signs[name] = strokes("sign", lines, 0.062, ink)
    signs[name].location = (x, y, 0)
    for at in {at for line in lines for at in line}:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=0.062)
        bpy.ops.object.shade_smooth()
        bpy.context.object.data.materials.append(ink)
        bpy.context.object.parent = signs[name]
        bpy.context.object.location = (*at, 0)

# The coder's branch: it leaves the seam, runs beside it over the cell and carries three commits.
cx, cy = middle(2, -1)
start, first, last = (
    Vector((cx - 0.95, cy + 0.55, SEAM)),
    Vector((cx - 0.62, cy + 0.35, 1.0)),
    Vector((cx + 0.75, cy + 0.35, 1.2)),
)
curve = [
    (1 - f) ** 3 * start
    + 3 * f * (1 - f) ** 2 * (start + Vector((0, 0, 0.7)))
    + 3 * f * f * (1 - f) * (first - Vector((0.3, 0, 0.05)))
    + f**3 * first
    for f in (k / 24 for k in range(25))
]
branch = strokes("branch", [[tuple(p) for p in (*curve, last)]], 0.03, light)
BEAD = solid("bead", [hexagon(0.17, 0.03, 0.03)], 0.06, 0.03, 0, bead)
COMMITS = [first.lerp(last, f) for f in (0.12, 0.5, 0.88)]
beads = [twin(BEAD, *at) for at in COMMITS]
BEAD.hide_render = True

bpy.ops.mesh.primitive_plane_add(size=120, location=(0, 0, -1))
bpy.context.object.data.materials.append(ink)

if A.look == "charcoal":
    lamp("key", (-5, 6, 7), 3.5, 800, "FFF4E2")
    lamp("rim", (7, 5, 3), 3, 700, "FFB650")
    lamp("low", (0, -6, 3), 3, 160, "FFD9A0")
else:
    lamp("key", (-5, 6, 7), 3.5, 900, "DCE8FF")
    lamp("rim", (8, 6, 3), 3, 600, "4E8CFF")
    lamp("low", (1, -7, 3), 3, 130, "FFC98A")
lamp("bee", (-1.5, -3, 5), 1.5, 170)
surroundings(*SKY, 0.12)
LAMPS = {o.name: (o.data, o.data.energy) for o in scene.objects if o.type == "LIGHT"}

camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
camera.data.lens, camera.data.shift_x = 43, -A.shift
camera.data.dof.use_dof = True
scene.collection.objects.link(camera)
scene.camera = camera

#        what it looks at, how far, degrees around, degrees up, f-stop
POSES = [
    (0.1, 0.35, 0.4, 7.0, -20, 36, 1.4),
    (0.0, 0.1, 0.3, 7.6, -8, 47, 1.8),
    (0.0, 0.75, 0.0, 16.0, 0, 54, 2.8),
    (cx + 0.05, cy + 0.1, 0.75, 4.4, 26, 33, 1.8),
    (cx - 0.1, cy + 0.3, 0.45, 7.8, 22, 37, 1.8),
    (-0.6, 0.9, 0.0, 19.0, -10, 50, 4.0),
]


def pose(t):
    """Between two stops, through them without a corner (Catmull-Rom)."""
    i = min(int(t), len(POSES) - 2)
    f = t - i
    a, b, c, d = (POSES[min(max(i + k, 0), len(POSES) - 1)] for k in (-1, 0, 1, 2))
    return [
        q + 0.5 * f * (r - p + f * (2 * p - 5 * q + 4 * r - s + f * (3 * (q - r) + s - p)))
        for p, q, r, s in zip(a, b, c, d, strict=True)
    ]


def set_scene(t):
    def when(a, b):
        f = min(1, max(0, (t - a) / (b - a)))
        return f * f * (3 - 2 * f)

    awake, wait, home = when(0.5, 0.95), when(3.2, 3.8), when(4.3, 5)
    message.hide_render, halo.hide_render = not 0 < t < 1, t <= 0.5
    branch.hide_render = not 2.15 < t < 4.4
    message.data.bevel_factor_end = max(1e-4, when(0.05, 0.62))
    message.data.bevel_factor_start = when(0.55, 1.0) * 0.999
    tint(message, "8FE0FF", 1)
    halo.data.bevel_factor_end = max(1e-4, when(0.5, 0.95))
    tint(halo, blend("8FE0FF", HONEY, when(4.3, 4.6)), 1 - 0.6 * wait * (1 - home))
    tint(rings["bee"], HONEY, awake)
    tint(floors["bee"], "0A3FB0", 0.35 * awake)
    rings["bee"].location.z = 0.32 * awake
    floors["bee"].location.z = -0.25 + 0.3 * awake
    stand.location = (0, -0.03, 0.62 + 0.36 * awake)

    for k, name in enumerate(AGENTS):
        called = when(1.05 + 0.08 * k, 1.6 + 0.08 * k)
        opened = when(1.4 + 0.08 * k, 1.85 + 0.08 * k)
        done = when(2.25, 3.0) if name == "coder" else when(2.4 + 0.1 * k, 3.1 + 0.1 * k)
        merged = when(4.1, 4.55)
        rest = 1 - 0.55 * wait * (1 - merged) * (name != "coder")
        out[name].data.bevel_factor_end = max(1e-4, called)
        tint(out[name], BLUE, rest)
        out[name].hide_render = merged > 0.995 or called == 0
        back[name].data.bevel_factor_start = min(0.9999, 1 - merged)
        back[name].hide_render = merged == 0
        tint(back[name], HONEY, 1)
        up = 0.38 * opened + 0.3 * wait * (name == "coder") * (1 - home)
        ring, inside = rings[name], floors[name]
        ring.location.z = up
        inside.location.z = up + 0.16 - 0.5 * opened + 0.36 * done
        tint(inside, blend(BLUE, HONEY, done), opened * rest)
        tint(ring, HONEY, (0.9 * wait * (1 - home) if name == "coder" else 0) + 0.25 * home)
        signs[name].location.z = inside.location.z + 0.17
        signs[name].scale = [max(1e-3, when(1.65 + 0.08 * k, 1.95 + 0.08 * k))] * 3

    branch.data.bevel_factor_end = max(1e-4, when(2.15, 2.75) * (1 - when(4.05, 4.4)))
    tint(branch, BLUE, 1)
    branch.location.z = (up := 0.3 * wait)
    for k, one in enumerate(beads):
        one.location.z = COMMITS[k].z + up
        one.scale = [max(1e-3, when(2.4 + 0.12 * k, 2.65 + 0.12 * k) * (1 - when(4.0, 4.3)))] * 3
        one.rotation_euler.x = math.radians(35)
        tint(one, HONEY, 1)

    for far, luck, inside in comb:
        glow = when(4.35 + far * 0.03, 4.55 + far * 0.03)
        tint(inside, HONEY, glow * (0.25 + 0.75 * luck) * max(0.2, 1 - far / 22))
    for name, (one, power) in LAMPS.items():
        dim = 0.5 + 0.5 * awake if name != "bee" else 0.75 + 0.25 * awake
        one.energy = power * dim * (1 - 0.45 * wait * (1 - home))

    *at, away, around, up, stop = pose(t)
    around, up = math.radians(around), math.radians(up)
    at = Vector(at)
    side = Vector((math.sin(around) * math.cos(up), -math.cos(around) * math.cos(up), math.sin(up)))
    camera.location = at + side * away
    camera.rotation_euler = (-side).to_track_quat("-Z", "Y").to_euler()
    camera.data.dof.focus_distance, camera.data.dof.aperture_fstop = away, stop


def anchors():
    """Where the words stand in this picture: 0, 0 is its upper left corner."""
    bpy.context.view_layer.update()
    spots = {name: rings[name].location + Vector((0, 0, 0.42)) for name in rings}
    spots |= {f"commit{k}": one.location for k, one in enumerate(beads)}
    seen = {k: world_to_camera_view(scene, camera, Vector(v)) for k, v in spots.items()}
    return {k: [round(v.x, 4), round(1 - v.y, 4)] for k, v in seen.items()}


def bloom():
    """Light spills a little over its edges, as in a lens."""
    tree = bpy.data.node_groups.new("bloom", "CompositorNodeTree")
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    layers, glare, end = (
        tree.nodes.new(k)
        for k in ("CompositorNodeRLayers", "CompositorNodeGlare", "NodeGroupOutput")
    )
    for name, value in {"Type": "Bloom", "Threshold": 0.9, "Strength": 0.35, "Size": 0.5}.items():
        glare.inputs[name].default_value = value
    tree.links.new(layers.outputs["Image"], glare.inputs["Image"])
    tree.links.new(glare.outputs["Image"], end.inputs[0])
    scene.compositing_node_group = tree


bloom()
WIDTH, HEIGHT = map(int, A.size.split("x"))
A.out.mkdir(parents=True, exist_ok=True)
scene.render.resolution_x, scene.render.resolution_y = WIDTH, HEIGHT
scene.render.use_persistent_data = True
wanted = [int(k) for k in A.only.split(",")] if A.only else range(A.frames)
made, spots = 0, []
for k in range(A.frames):
    set_scene(5 * k / (A.frames - 1))
    spots.append(anchors())
    picture = A.out / f"{k:03}.webp"
    if k not in wanted or picture.exists():
        continue
    if made and made % 10 == 0:
        time.sleep(6)
    began, raw = time.time(), picture.with_suffix(".png").resolve()
    render(WIDTH, HEIGHT, A.samples, str(raw), clear=False)
    shot = bpy.data.images.load(str(raw))
    kind = scene.render.image_settings
    kind.file_format, kind.color_mode, kind.quality = "WEBP", "RGB", A.quality
    shot.save_render(str(picture.resolve()), scene=scene)
    bpy.data.images.remove(shot)
    raw.unlink()
    made += 1
    print(f"FRAME {k} {time.time() - began:.1f}s {picture.stat().st_size // 1024} KB", flush=True)
both = {name: [s[name] for s in spots] for name in spots[0]}
words = json.dumps({"frames": A.frames, "size": [WIDTH, HEIGHT], "at": both}, separators=(",", ":"))
(A.out / "anchors.json").write_text(words + "\n", encoding="utf-8", newline="\n")
