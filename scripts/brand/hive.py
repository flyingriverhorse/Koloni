"""The website's two scenes as numbered frames, with Blender (5.3.1) beside bee.py:

    blender -b --factory-startup -P scripts/brand/hive.py -- --out pages/assets/hive

Makes FOLDER/work and FOLDER/tour, and each once more upright for a phone, one after another; --set
makes one alone. In each: 000.webp ..., stop0.webp ... (the picture at each stop) and film.json for
pages/scene.js. The draft is 960x540; --scale 1.3333 --samples 128 is the last quality (1280x720).
A frame that is there already is not made again, so a run that was cut off goes on - and another
quality goes to an empty folder first, then in place of the old one. Ten frames, then a short rest.

work, the hive at work: 0 the comb at rest, 1 a message lights the bee's cell, 2 light runs to four
cells and they open, 3 one of them at work on its branch, 4 its work waits, 5 everything is back in
one comb. Blue goes out, honey comes back.

tour, along the comb while it works: 0 a team of several kinds, 1 what an agent did, in layers,
2 honey kept and capped, 3 a gate with a second bee, 4 a voice going through the comb, 5 the checks
turning green.
"""

import argparse
import itertools
import json
import math
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).parent))
from bee import bee, lamp, linear, material, render, scene, solid, surroundings

SETS = {  # how many frames, and their size
    "work": (140, 960, 540),
    "work-phone": (72, 480, 560),
    "tour": (132, 960, 540),
    "tour-phone": (72, 480, 560),
}
ask = argparse.ArgumentParser()
ask.add_argument("--out", type=Path, required=True)
ask.add_argument("--set", choices=SETS)
ask.add_argument("--only", help="these frames, by number: 0,10,20; or 'stops'")
ask.add_argument("--scale", type=float, default=1)
ask.add_argument("--samples", type=int, default=32)
ask.add_argument("--quality", type=int, default=72)
ask.add_argument("--look", choices=("charcoal", "night"), default="night")
A = ask.parse_args(sys.argv[sys.argv.index("--") + 1 :])
if not A.set:
    for one in SETS:
        again = [bpy.app.binary_path, "-b", "--factory-startup", "-P", __file__, "--"]
        subprocess.run([*again, *sys.argv[sys.argv.index("--") + 1 :], "--set", one], check=True)
    sys.exit()

PHONE = A.set.endswith("-phone")
FRAMES, WIDTH, HEIGHT = SETS[A.set]
SIDE = 1.1  # from the middle of a cell to its corner, with the seam the light runs in
SEAM = 0.2  # how high in the seam it runs
BLUE, HONEY, PALE, GREEN, RED = "12B4FF", "FFA412", "8FE0FF", "2FD08A", "FF4A3D"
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
BEAD = solid("bead", [hexagon(0.17, 0.03, 0.03)], 0.06, 0.03, 0, bead)
SLAB = solid("slab", [hexagon(0.88, 0.04, 0.1)], 0.1, 0.04, 0, bead)
LID = solid("lid", [hexagon(0.88, 0.04, 0.1)], 0.1, 0.04, 0, wax)
GATE = solid("gate", [hexagon(1.0, 0.05, 0.1), hexagon(0.82, -0.05, 0.1)], 0.12, 0.05, 0, bead)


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


PROMPT = [[(-0.36, 0.24), (-0.1, 0), (-0.36, -0.24)], [(0.06, -0.24), (0.36, -0.24)]]
CHECK = [[(-0.34, 0.0), (-0.1, -0.24), (0.36, 0.26)]]
LENS = [round_line(-0.08, 0.08, 0.25), [(0.1, -0.1), (0.34, -0.34)]]
LINES = [[(-0.32, 0.22), (0.32, 0.22)], [(-0.32, 0), (0.32, 0)], [(-0.32, -0.22), (0.08, -0.22)]]


def sign(lines, x, y, z=0):
    one = strokes("sign", lines, 0.062, ink)
    one.location = (x, y, z)
    for at in {at for line in lines for at in line}:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=0.062)
        bpy.ops.object.shade_smooth()
        bpy.context.object.data.materials.append(ink)
        bpy.context.object.parent = one
        bpy.context.object.location = (*at, 0)
    return one


def size(one, much):
    one.scale = [max(1e-3, much)] * 3


def rise(t, a, b):
    f = min(1, max(0, (t - a) / (b - a)))
    return f * f * (3 - 2 * f)


def grow(one, start, end):
    """Shows the part of a stroke from start to end, 0 to 1."""
    one.hide_render = end - start < 1e-3
    one.data.bevel_factor_start, one.data.bevel_factor_end = start, end


before = set(scene.objects)
bee()
BEE = [part for part in scene.objects if part not in before]
for part in BEE:
    part.hide_render = True


def a_bee(x, y, z, much, turn=-8):
    stand = bpy.data.objects.new("stand", None)
    scene.collection.objects.link(stand)
    for part in BEE:
        one = part.copy()
        one.hide_render, one.parent = False, stand
        scene.collection.objects.link(one)
    stand.location, stand.scale = (x, y, z), (much, much, much)
    stand.rotation_euler = (math.radians(24), 0, math.radians(turn))
    return stand


def around(x, y, turns=(0, 60, 120, 180, 240, 300, 360), z=SEAM):
    return [(*corner(x, y, 90 + k), z) for k in turns]


def lights(bee_power=170):
    """The lamps, on a stand that can follow the camera."""
    stand = bpy.data.objects.new("lamps", None)
    scene.collection.objects.link(stand)
    if A.look == "charcoal":
        lamp("key", (-5, 6, 7), 3.5, 800, "FFF4E2")
        lamp("rim", (7, 5, 3), 3, 700, "FFB650")
        lamp("low", (0, -6, 3), 3, 160, "FFD9A0")
    else:
        lamp("key", (-5, 6, 7), 3.5, 900, "DCE8FF")
        lamp("rim", (8, 6, 3), 3, 600, "4E8CFF")
        lamp("low", (1, -7, 3), 3, 130, "FFC98A")
    lamp("bee", (-1.5, -3, 5), 1.5, bee_power)
    for one in scene.objects:
        if one.type == "LIGHT":
            one.parent = stand
    return stand


class Work:
    """The first scene: its stops, what changes with t, and where words are pinned."""

    lead = 0
    agents = {  # where, the way from the bee, and the sign of what it does
        "coder": ((2, -1), -30, PROMPT),
        "tester": ((1, 1), 30, CHECK),
        "reviewer": ((-1, 2), 90, LENS),
        "researcher": ((-2, 1), 150, LINES),
    }

    def __init__(self):
        self.comb, self.rings, self.floors = [], {}, {}
        self.cells()
        self.stand = a_bee(0, -0.03, 0.62, 0.74)
        self.ways()
        self.commits()
        lights()
        self.lamps = {o.name: (o.data, o.data.energy) for o in scene.objects if o.type == "LIGHT"}
        cx, cy = middle(2, -1)
        self.stops = [
            (0.1, 0.35, 0.4, 7.0, -20, 36, 1.4, 0.17),
            (0.0, 0.1, 0.3, 7.6, -8, 47, 1.8, 0.17),
            (0.75, 0.75, 0.0, 16.8, 0, 54, 2.8, 0.17),
            (cx + 0.05, cy + 0.1, 0.95, 4.7, 24, 35, 1.8, 0.17),
            (cx - 0.1, cy + 0.3, 0.45, 7.8, 22, 37, 1.8, 0.17),
            (0.9, 0.9, 0.0, 19.0, -8, 50, 4.0, 0.17),
        ]
        if PHONE:
            self.stops = [
                (0.0, 0.1, 0.4, 7.0, -14, 40, 1.4, 0),
                (0.0, -0.1, 0.3, 7.4, -8, 47, 1.8, 0),
                (0.0, 0.8, 0.0, 14.2, 0, 58, 2.8, 0),
                (cx + 0.05, cy + 0.1, 0.95, 5.6, 20, 36, 1.8, 0),
                (cx, cy + 0.2, 0.5, 7.8, 18, 40, 1.8, 0),
                (0.0, 0.8, 0.0, 16.5, -6, 54, 4.0, 0),
            ]

    def cells(self):
        names = {place: name for name, (place, _, _) in self.agents.items()} | {(0, 0): "bee"}
        random.seed(11)
        for row, column in itertools.product(range(-7, 17), range(-20, 21)):
            x, y = middle(column, row)
            if abs(x) > 17 + y / 3:
                continue
            name = names.get((column, row))
            z = 0 if name else random.uniform(-0.26, 0.08) - 0.008 * math.hypot(x, y)
            low = -0.34 if random.random() < 0.6 else 0.16  # open, or closed with a lid
            ring, inside = twin(RING, x, y, z), twin(FLOOR, x, y, z + low)
            if name:
                self.rings[name], self.floors[name] = ring, inside
            else:
                self.comb.append((math.hypot(x, y), random.random(), inside))

    def ways(self):
        """The light in the seams: the message's, around the bee, to each agent and back."""
        step = 0.5 * math.sqrt(3) * SIDE
        zigzag = [(-step * k, -SIDE * (0.5 if k % 2 else 1), SEAM) for k in range(17, 0, -1)]
        self.message = strokes("message", [zigzag], 0.05, light)
        tint(self.message, PALE, 1)
        both = [[(*corner(0, 0, 210 + 60 * k * s), SEAM) for k in range(4)] for s in (1, -1)]
        self.halo = strokes("halo", both, 0.05, light)
        self.out, self.back, self.signs = {}, {}, {}
        for name, (place, turn, lines) in self.agents.items():
            x, y = middle(*place)
            begin = (*corner(0, 0, turn), SEAM)
            halves = [
                [begin, *((*corner(x, y, turn + 180 + 60 * k * s), SEAM) for k in range(4))]
                for s in (1, -1)
            ]
            self.out[name] = strokes("out", halves, 0.05, light)
            self.back[name] = strokes("back", halves, 0.062, light)
            self.signs[name] = sign(lines, x, y)

    def commits(self):
        """The coder's branch leaves the seam, runs over the cell and carries three commits."""
        cx, cy = middle(2, -1)
        start = Vector((cx - 0.95, cy + 0.55, SEAM))
        first, last = Vector((cx - 0.62, cy + 0.35, 1.0)), Vector((cx + 0.75, cy + 0.35, 1.2))
        bend, near = start + Vector((0, 0, 0.7)), first - Vector((0.3, 0, 0.05))
        curve = [last]
        for f in (k / 24 for k in range(24, -1, -1)):
            g = 1 - f
            curve.append(g**3 * start + 3 * f * g * g * bend + 3 * f * f * g * near + f**3 * first)
        self.branch = strokes("branch", [[tuple(p) for p in curve[::-1]]], 0.03, light)
        tint(self.branch, BLUE, 1)
        self.spot = [first.lerp(last, f) for f in (0.12, 0.5, 0.88)]
        self.beads = [twin(BEAD, *at) for at in self.spot]
        for one in self.beads:
            one.rotation_euler.x = math.radians(35)
            tint(one, HONEY, 1)

    def the_bee(self, t, wait, home):
        awake = rise(t, 0.5, 0.95)
        grow(self.message, rise(t, 0.55, 1.0) * 0.999, rise(t, 0.05, 0.62))
        grow(self.halo, 0, awake)
        tint(self.halo, blend(PALE, HONEY, rise(t, 4.3, 4.6)), 1 - 0.6 * wait * (1 - home))
        tint(self.rings["bee"], HONEY, awake)
        tint(self.floors["bee"], "0A3FB0", 0.35 * awake)
        self.rings["bee"].location.z = 0.32 * awake
        self.floors["bee"].location.z = -0.25 + 0.3 * awake
        self.stand.location.z = 0.62 + 0.36 * awake
        for name, (one, power) in self.lamps.items():
            dim = 0.5 + 0.5 * awake if name != "bee" else 0.75 + 0.25 * awake
            one.energy = power * dim * (1 - 0.45 * wait * (1 - home))

    def an_agent(self, t, k, name, wait, home):
        coder = name == "coder"
        opened = rise(t, 1.4 + 0.08 * k, 1.85 + 0.08 * k)
        done = rise(t, 2.25, 3.0) if coder else rise(t, 2.4 + 0.1 * k, 3.1 + 0.1 * k)
        merged = rise(t, 4.1, 4.55)
        rest = 1 - 0.55 * wait * (1 - merged) * (not coder)
        grow(self.out[name], 0, rise(t, 1.05 + 0.08 * k, 1.6 + 0.08 * k) * (merged < 0.995))
        tint(self.out[name], BLUE, rest)
        grow(self.back[name], 1 - merged, 1)
        tint(self.back[name], HONEY, 1)
        up = 0.38 * opened + 0.3 * wait * coder * (1 - home)
        ring, inside = self.rings[name], self.floors[name]
        ring.location.z = up
        inside.location.z = up + 0.16 - 0.5 * opened + 0.36 * done
        tint(inside, blend(BLUE, HONEY, done), opened * rest)
        tint(ring, HONEY, 0.9 * wait * (1 - home) * coder + 0.25 * home)
        self.signs[name].location.z = inside.location.z + 0.17
        size(self.signs[name], rise(t, 1.65 + 0.08 * k, 1.95 + 0.08 * k))

    def at(self, t):
        wait, home = rise(t, 3.2, 3.8), rise(t, 4.3, 5)
        self.the_bee(t, wait, home)
        for k, name in enumerate(self.agents):
            self.an_agent(t, k, name, wait, home)
        grow(self.branch, 0, rise(t, 2.15, 2.75) * (1 - rise(t, 4.05, 4.4)))
        self.branch.location.z = 0.3 * wait
        for k, one in enumerate(self.beads):
            one.location.z = self.spot[k].z + 0.3 * wait
            size(one, rise(t, 2.4 + 0.12 * k, 2.65 + 0.12 * k) * (1 - rise(t, 4.0, 4.3)))
        for far, luck, inside in self.comb:
            glow = rise(t, 4.35 + far * 0.03, 4.55 + far * 0.03)
            tint(inside, HONEY, glow * (0.25 + 0.75 * luck) * max(0.2, 1 - far / 22))

    def spots(self):
        top = Vector((0, 0, 0.42))
        found = {name: ring.location + top for name, ring in self.rings.items()}
        return found | {f"commit{k}": one.location for k, one in enumerate(self.beads)}


class Tour:
    """The second scene: sideways along the comb, a cell of another kind at each stop."""

    lead = 0.6
    heroes = [(0, 0), (4, 1), (9, 0), (13, 1), (18, -1), (22, 0)]
    # Three kinds: on a plan (honey), by key (blue), on your own machine (cyan)
    team = [(HONEY, "claude"), (HONEY, "codex"), (HONEY, "copilot"), (HONEY, "agy")]
    team += [("0A55FF", "api"), ("16E0FF", "local")]

    def __init__(self):
        self.places = [Vector((*middle(*at), 0)) for at in self.heroes]
        self.comb, self.rings, self.floors = [], {}, {}
        self.cells()
        self.things()
        self.lamps = lights(120)
        one, two, three, voice, checks = self.places[1:]
        far = 0.86 if PHONE else 1
        stops = [
            (-4.5, 0.6, 0.2, 14.5, -20, 58, 2.8, 0.17),
            (0.0, 0.0, 0.2, 12.2, 10, 60, 2.8, 0.17),
            (one.x + 0.9, one.y + 0.75, 1.0, 9.6, -16, 56, 2.4, -0.17),
            (two.x, two.y, 0.1, 10.6, 14, 55, 2.4, 0.17),
            (three.x + 0.1, three.y + 0.4, 0.9, 8.8, -10, 58, 2.4, -0.17),
            (voice.x, voice.y + 0.7, 0.0, 12.5, 8, 41, 2.8, 0.17),
            (checks.x, checks.y, 0.2, 10.4, -8, 60, 2.8, -0.17),
        ]
        self.stops = [(*s[:3], s[3] * far, *s[4:7], 0 if PHONE else s[7]) for s in stops]

    def cells(self):
        kind = {at: (k, "middle") for k, at in enumerate(self.heroes)}
        for k in (0, 2, 5):
            column, row = self.heroes[k]
            for n, (a, b) in enumerate(((1, 0), (0, 1), (-1, 1), (-1, 0), (0, -1), (1, -1))):
                kind[column + a, row + b] = (k, n)
        random.seed(23)
        for row, column in itertools.product(range(-6, 12), range(-12, 34)):
            x, y = middle(column, row)
            if not -12 < x < 53:
                continue
            what, luck = kind.get((column, row)), random.random()
            z = 0 if what else random.uniform(-0.3, 0.06)
            ring, inside = twin(RING, x, y, z), twin(FLOOR, x, y, z)
            self.comb.append((Vector((x, y, 0)), luck, z, ring, inside, what))
            if what:
                self.rings[what], self.floors[what] = ring, inside

    def things(self):
        a_bee(0, -0.03, 0.98, 0.74)
        self.small = [a_bee(*self.rings[0, n].location.xy, 0.5, 0.01) for n in range(6)]
        self.layers = [twin(SLAB, *self.places[1]) for _ in range(3)]
        self.faces = [sign(lines, 0, 0) for lines in (PROMPT, LINES, CHECK)]
        self.lids = [twin(LID, *self.rings[2, n].location.xy, 0) for n in range(6)]
        x, y, _ = self.places[3]
        self.gate = twin(GATE, x + 0.2, y, 1.0)
        self.gate.rotation_euler = (0, math.radians(62), 0)
        self.line = strokes("line", [[(x - 6, y, 1.0), (x + 6, y, 1.0)]], 0.022, light)
        self.passing = [twin(BEAD, x, y, 1.0) for _ in range(7)]
        self.watcher = a_bee(x + 0.25, y + 1.35, 1.35, 0.5, 4)
        self.bars = [strokes("bar", [[(0, -0.5), (0, 0.5)]], 0.075, ink) for _ in range(5)]
        x, y, _ = self.places[5]
        self.loop = strokes("loop", [around(x, y) * 2], 0.055, light)
        self.done = sign(CHECK, x, y)

    def the_team(self, t):
        tint(self.rings[0, "middle"], HONEY, 1)
        self.rings[0, "middle"].location.z = 0.32
        for n, (color, _) in enumerate(self.team):
            here = rise(t, -0.58 + 0.05 * n, -0.3 + 0.05 * n)
            self.rings[0, n].location.z = 0.12 * here
            self.floors[0, n].location.z = -0.2 + 0.16 * here
            tint(self.floors[0, n], color, 0.9 * here)
            size(self.small[n], 0.46 * here)
            self.small[n].location.z = 0.42 + 0.05 * math.sin(5 * t + n)

    def the_layers(self, t):
        """1: what an agent did, lifted out of its cell in layers."""
        tint(self.rings[1, "middle"], BLUE, 0.35)
        tint(self.floors[1, "middle"], BLUE, 0.8)
        self.floors[1, "middle"].location.z = -0.2
        for k, (one, face) in enumerate(zip(self.layers, self.faces, strict=True)):
            up = rise(t, 0.3 + 0.1 * (2 - k), 0.75 + 0.1 * (2 - k)) * (k + 0.5) / 2.5
            one.location = self.places[1] + Vector((2.3 * up, 0.85 * up, 0.1 + 2.0 * up))
            tint(one, (BLUE, "FFC72E", HONEY)[k], 1)
            size(one, 0.86)
            face.location = one.location + Vector((0, 0, 0.13))
            size(face, 0.95 * rise(t, 0.3, 0.5))

    def the_memory(self, t):
        """2: honey is kept, and full cells are capped with wax."""
        for k, n in enumerate([*range(6), "middle"]):
            full = rise(t, 1.2 + 0.05 * k, 1.6 + 0.05 * k)
            self.floors[2, n].location.z = -0.34 + 0.5 * full
            tint(self.floors[2, n], HONEY, 0.15 + 0.85 * full)
        for k, one in enumerate(self.lids):
            shut = rise(t, 1.45 + 0.06 * k, 1.68 + 0.06 * k)
            one.location.z = 1.5 - 1.15 * shut
            size(one, 0.98 * rise(t, 1.4 + 0.06 * k, 1.5 + 0.06 * k))
            tint(one, "FFCF7A", 0.75)
        tint(self.rings[2, "middle"], HONEY, 0.8 * rise(t, 1.6, 1.9))

    def the_gate(self, t):
        """3: what comes along the line is looked at; one thing is held."""
        x3 = self.places[3].x
        grow(self.line, 0.499 * rise(t, 3.5, 3.8), 1 - 0.999 * rise(t, 3.3, 3.8))
        self.line.hide_render = not 2.25 < t < 3.75
        tint(self.line, PALE, 0.35)
        tint(self.floors[3, "middle"], BLUE, 0.5)
        self.floors[3, "middle"].location.z = -0.2
        self.watcher.location.z = 1.35 + 0.05 * math.sin(6 * t)
        there = 1 - rise(t, 3.5, 3.75)
        size(self.gate, there)
        size(self.watcher, 0.5 * there)
        held, shown = rise(t, 2.5, 2.85), rise(t, 2.25, 2.45) * (1 - rise(t, 3.5, 3.7))
        tint(self.gate, blend(BLUE, RED, held * (1 - rise(t, 3.3, 3.5))), 0.55 + 0.45 * held)
        for k, one in enumerate(self.passing):
            if k < 3:  # let through before the held one
                x = x3 + 1.1 + 1.15 * (2 - k) + 1.2 * (t - 3)
            else:
                x = x3 - 0.85 - 1.15 * (k - 3) - 2.6 * (1 - held)
            one.location.x = x
            one.rotation_euler.x = math.radians(20)
            size(one, (1.35 if k == 3 else 1.1) * shown)
            waits = RED if k == 3 and held > 0.8 else BLUE
            tint(one, HONEY if x > x3 + 0.2 else waits, 1)

    def the_voice(self, t):
        """4: bars in the cell, waves through the comb around it."""
        speaks = rise(t, 3.35, 3.7) * (1 - rise(t, 4.4, 4.75))
        x, y, _ = self.places[4]
        for k, one in enumerate(self.bars):
            one.location = (x + 0.24 * (k - 2), y, 0.55)
            beat = 0.45 + 0.55 * abs(math.sin(7 * t + 1.7 * k))
            one.scale = (1, max(0.12, speaks * beat * (1 - 0.18 * abs(k - 2))), 1)
        middle_ring, inside = self.rings[4, "middle"], self.floors[4, "middle"]
        middle_ring.location.z, inside.location.z = 0.35 * speaks, 0.35 * speaks + 0.1
        tint(middle_ring, HONEY, speaks)
        tint(inside, HONEY, 0.9)
        return speaks

    def the_comb(self, t, speaks):
        for spot, luck, z, ring, inside, what in self.comb:
            if what:
                continue
            r = (spot - self.places[4]).length
            wave = speaks * math.exp(-r / 11) * math.sin(1.45 * r - 11 * t) if r < 20 else 0
            ring.location.z = z * (1 - speaks * (r < 12)) + 0.75 * wave
            inside.location.z = ring.location.z + (0.05 if luck > 0.62 else -0.34)
            if r < 14 and speaks > 0.02:
                tint(inside, BLUE, min(1, max(0, 1.7 * wave)))
            else:
                work = 0.55 + 0.45 * math.sin(5 * t + 40 * luck)
                tint(inside, HONEY, 0.45 + 0.5 * work if luck < 0.3 else 0)

    def the_checks(self, t):
        """5: a light goes round while the checks turn green one after another."""
        green = [rise(t, 4.45 + 0.07 * n, 4.55 + 0.07 * n) for n in range(6)]
        for n, one in enumerate(green):
            tint(self.floors[5, n], blend(BLUE, GREEN, one), 0.7)
            self.floors[5, n].location.z = -0.2 + 0.2 * one
        end = rise(t, 4.88, 4.99)
        turn = (t * 1.6) % 0.5 * (1 - end)
        grow(self.loop, turn, turn + 0.12 + 0.38 * end)
        tint(self.loop, blend(PALE, GREEN, end), 1)
        tint(self.rings[5, "middle"], GREEN, 0.8 * end)
        tint(self.floors[5, "middle"], blend(BLUE, GREEN, end), 0.8)
        self.floors[5, "middle"].location.z = 0.05
        self.done.location.z = 0.25
        size(self.done, end)

    def at(self, t):
        self.the_comb(t, self.the_voice(t))
        self.the_team(t)
        self.the_layers(t)
        self.the_memory(t)
        self.the_gate(t)
        self.the_checks(t)
        self.lamps.location.x = pose(self.stops, self.lead, t)[0]

    def spots(self):
        top = Vector((0, 0, 0.42))
        found = {name: self.rings[0, n].location + top for n, (_, name) in enumerate(self.team)}
        found |= {f"layer{k}": one.location for k, one in enumerate(self.layers)}
        found |= {"held": self.passing[3].location, "passed": self.passing[2].location}
        found |= {"kept": self.rings[2, "middle"].location + top}
        return found | {"voice": self.places[4] + top, "checks": self.places[5] + top}


def pose(stops, lead, t):
    """Between two stops, through them without a corner (Catmull-Rom); `lead` comes before 0."""
    t = (t + lead) / lead if t < 0 else t + (lead > 0)
    i = min(int(t), len(stops) - 2)
    f = t - i
    a, b, c, d = (stops[min(max(i + k, 0), len(stops) - 1)] for k in (-1, 0, 1, 2))
    return [
        q + 0.5 * f * (r - p + f * (2 * p - 5 * q + 4 * r - s + f * (3 * (q - r) + s - p)))
        for p, q, r, s in zip(a, b, c, d, strict=True)
    ]


def aim(values):
    *at, away, turn, up, stop, shift = values
    turn, up = math.radians(turn), math.radians(up)
    side = Vector((math.sin(turn) * math.cos(up), -math.cos(turn) * math.cos(up), math.sin(up)))
    camera.location = Vector(at) + side * away
    camera.rotation_euler = (-side).to_track_quat("-Z", "Y").to_euler()
    camera.data.shift_x = -shift
    camera.data.dof.focus_distance, camera.data.dof.aperture_fstop = away, stop
    bpy.context.view_layer.update()


def seen(at):
    """Where a point stands in this picture: 0, 0 is its upper left corner."""
    p = world_to_camera_view(scene, camera, Vector(at))
    return p.x, 1 - p.y


def ground():
    """The points of the comb seen at a grid of places in this picture."""
    right, _, left, top = camera.data.view_frame(scene=scene)
    turn, eye = camera.matrix_world.to_3x3(), camera.matrix_world.translation
    for u in (0.1, 0.3, 0.5, 0.7, 0.9):
        for v in (0.1, 0.3, 0.5, 0.7, 0.9):
            way = turn @ (left + (right - top) * u + (top - left) * v)
            yield eye + way * ((SEAM - eye.z) / way.z)


def moved(places):
    """The flat move, a to f as in CSS, that brings those places to where they are now."""
    old = np.array([[*spot, 1] for spot, _ in places])
    fit = np.linalg.lstsq(old, np.array([seen(at) for _, at in places]), rcond=None)[0]
    return [round(float(n), 5) for n in fit.flatten()]


def spread(stops, lead):
    """The times of the frames: close together where the picture moves fast. Each stop has one."""
    fine = np.linspace(-lead, 5, 700)
    way, places = [0.0], None
    for t in fine:
        aim(pose(stops, lead, t))
        if places:
            shifts = [math.dist(spot, seen(at)) for spot, at in places]
            way.append(sum(shifts) / len(shifts))
        places = [(seen(at), at) for at in ground()]
    way = np.array(way)
    way = np.cumsum(way + 0.35 * way.mean())
    times = np.interp(np.linspace(way[0], way[-1], FRAMES), way, fine)
    for stop in range(6):
        times[np.abs(times - stop).argmin()] = stop
    return [round(float(t), 4) for t in times]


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


bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -1))
bpy.context.object.data.materials.append(ink)
camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
camera.data.lens, camera.data.dof.use_dof = 43, True
scene.collection.objects.link(camera)
scene.camera = camera
now = Work() if A.set.startswith("work") else Tour()
for one in (RING, FLOOR, BEAD, SLAB, LID, GATE):
    one.hide_render = True
surroundings(*SKY, 0.12)
bloom()

folder = A.out / A.set
folder.mkdir(parents=True, exist_ok=True)
WIDTH, HEIGHT = round(WIDTH * A.scale), round(HEIGHT * A.scale)
scene.render.resolution_x, scene.render.resolution_y = WIDTH, HEIGHT
scene.render.use_persistent_data = True
times = spread(now.stops, now.lead)
halts = [times.index(k) for k in range(6)]
wanted = range(FRAMES)
if A.only:
    wanted = halts if A.only == "stops" else [int(k) for k in A.only.split(",")]
made, pins, moves, middles, places = 0, [], [], [], []
for k, t in enumerate(times):
    now.at(t)
    aim(pose(now.stops, now.lead, t))
    pins.append({name: [round(v, 4) for v in seen(at)] for name, at in now.spots().items()})
    middles.append(round(0.5 - camera.data.shift_x, 3))
    if places:
        moves.append(moved(places))
    places = [(seen(at), at) for at in ground()]
    picture = folder / f"{k:03}.webp"
    if k not in wanted or picture.exists():
        continue
    if made and made % 10 == 0:
        time.sleep(6)
    began, raw = time.time(), picture.with_suffix(".png").resolve()
    render(WIDTH, HEIGHT, A.samples, str(raw), clear=False)
    shot = bpy.data.images.load(str(raw))
    image = scene.render.image_settings
    image.file_format, image.color_mode, image.quality = "WEBP", "RGB", A.quality
    shot.save_render(str(picture.resolve()), scene=scene)
    bpy.data.images.remove(shot)
    raw.unlink()
    made += 1
    print(
        f"FRAME {A.set} {k} {time.time() - began:.1f}s {picture.stat().st_size // 1024} KB",
        flush=True,
    )
for n, k in enumerate(halts):
    if (folder / f"{k:03}.webp").exists():
        shutil.copy(folder / f"{k:03}.webp", folder / f"stop{n}.webp")
film = {"size": [WIDTH, HEIGHT], "t": times, "middle": middles, "move": moves}
film["at"] = {name: [one[name] for one in pins] for name in pins[0]}
words = json.dumps(film, separators=(",", ":"))
(folder / "film.json").write_text(words + "\n", encoding="utf-8", newline="\n")
