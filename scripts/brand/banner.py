"""The banner of README.md, modelled and rendered with Blender (5.3.1) beside bee.py:

    blender -b --factory-startup -P scripts/brand/banner.py -- W H SAMPLES OUT.png [BROWSER]

docs/images/banner.png is 1600 600 256 with a BROWSER: a Chromium program (Playwright's
chrome-headless-shell), which sets the words over the picture and cuts the round corners. The
letters are the website's Instrument Sans (pages/assets/fonts, SIL Open Font License 1.1). Without a
BROWSER only the picture is made. The honeycomb is Kovan's, by the same author.
"""

import math
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).parent))
from bee import bee, lamp, linear, material, render, scene, solid, surroundings

WORDS = """<!doctype html><meta charset="utf-8"><style>
@font-face { font-family: Letters; src: url(FONTS/instrument-sans-latin.woff2);
  font-weight: 400 700 }
@font-face { font-family: More; src: url(FONTS/instrument-sans-latin-ext.woff2);
  font-weight: 400 700 }
* { margin: 0; box-sizing: border-box }
html, body { background: transparent }
div { position: relative; width: 1600px; height: 600px; border-radius: 28px; overflow: hidden;
  display: flex; flex-direction: column; justify-content: center; padding-left: 92px;
  background: linear-gradient(90deg, #0b0d10ed 0, #0b0d10d6 34%, #0b0d1050 48%, #0b0d1000 57%),
    url(picture.png) center / cover; font-family: Letters, More, monospace; color: #fff }
h1 { font-size: 148px; font-weight: 700; letter-spacing: -3px; line-height: 1 }
p { font-size: 39px; line-height: 1.35; font-weight: 500; color: #d9dce1;
  margin-top: 26px }
b { font-weight: 600; color: #ffb82e }
</style><div><h1>KOLONİ</h1><p>Your coding agents, working together<br>
<b>in one chat on your own machine.</b></p></div>"""

FONTS = Path(__file__).resolve().parents[2] / "pages/assets/fonts"
SIDE = 1.04  # from the middle of a cell to its corner, with the gap


def middle(column, row):
    return SIDE * math.sqrt(3) * (column + row / 2), SIDE * 1.5 * row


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


def plain(name, color, rough, **more):
    white = dict(Specular_Tint=(1, 1, 1, 1))
    return material(name, color, color, -1, 1, rough, **(white | more))


def cell(x, y, z, frame, floor, floor_z):
    ring = [hexagon(1.0, 0.06, 0.12), hexagon(0.74, -0.06, 0.12)]
    for body in (
        solid("ring", ring, 0.3, 0.06, z, frame),
        solid("floor", [hexagon(0.8, 0.03, 0.09)], 0.1, 0.03, z + floor_z, floor),
    ):
        body.location.x, body.location.y = x, y


def sign(lines, x, y, z, mat):
    """A small sign of round strokes, each a line through its points."""
    c = bpy.data.curves.new("sign", "CURVE")
    c.dimensions, c.bevel_depth, c.bevel_resolution, c.use_fill_caps = "3D", 0.062, 10, True
    c.materials.append(mat)
    for line in lines:
        for ends in zip(line, line[1:], strict=False):
            s = c.splines.new("POLY")
            s.points.add(1)
            for p, (px, py) in zip(s.points, ends, strict=True):
                p.co = (x + px, y + py, z, 1)
        for px, py in line:
            bpy.ops.mesh.primitive_uv_sphere_add(
                segments=32, ring_count=16, radius=0.062, location=(x + px, y + py, z)
            )
            bpy.ops.object.shade_smooth()
            bpy.context.object.data.materials.append(mat)
    scene.collection.objects.link(bpy.data.objects.new("sign", c))


def round_line(x, y, r, start=0, end=360):
    turns = (math.radians(start + (end - start) * k / 40) for k in range(41))
    return [(x + r * math.cos(t), y + r * math.sin(t)) for t in turns]


# What the bee's agents do: write code, test it, look it over.
SIGNS = {
    (-1, 1): [[(-0.36, 0.24), (-0.1, 0), (-0.36, -0.24)], [(0.06, -0.24), (0.36, -0.24)]],
    (1, 0): [[(-0.34, 0.0), (-0.1, -0.24), (0.36, 0.26)]],
    (0, -1): [round_line(-0.08, 0.08, 0.25), [(0.1, -0.1), (0.34, -0.34)]],
}

random.seed(11)
wax = plain("wax", "1B1F25", 0.42, Coat_Weight=0.25, Coat_Roughness=0.2)
deep = plain("deep", "111317", 0.5)
night = plain("night", "15181C", 0.3, Coat_Weight=0.5, Coat_Roughness=0.15)
pool = plain("pool", "FFA412", 0.45, Emission_Strength=0.12)
pool.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = linear("FF9A10")
amber = material("amber", "F08A00", "FFCB2E", -1, 1, 0.3, Coat_Weight=0.28, Coat_Roughness=0.06)

LIT = {(2, -2), (3, 1), (-3, -1), (4, -1), (-6, 1)}
for row in range(-6, 9):
    for column in range(-14, 11):
        x, y = middle(column, row)
        if abs(x) > 15:
            continue
        if (column, row) == (0, 0):
            cell(x, y, 0.35, amber, deep, -0.4)
        elif (column, row) in SIGNS:
            cell(x, y, 0.1, wax, pool, 0.1)
            sign(SIGNS[column, row], x, y, 0.35, night)
        else:
            z = random.uniform(-0.28, 0.12) - 0.012 * math.hypot(x, y)
            lit = (column, row) in LIT
            cell(x, y, z, wax, pool if lit else deep, 0.08 if lit else -0.18)

before = set(scene.objects)
bee()
stand = bpy.data.objects.new("stand", None)
scene.collection.objects.link(stand)
for part in set(scene.objects) - before - {stand}:
    part.parent = stand
stand.location, stand.scale = (0, -0.03, 0.85), (0.74, 0.74, 0.74)
stand.rotation_euler = (math.radians(24), 0, math.radians(-8))

lamp("key", (-5, 6, 7), 3.5, 800, "FFF4E2")
lamp("rim", (7, 5, 3), 3, 700, "FFB650")
lamp("low", (0, -6, 3), 3, 160, "FFD9A0")
lamp("bee", (-1.5, -3, 5), 1.5, 170)
surroundings("6E3000", "D2CCC2", 0.12)

camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
camera.data.lens = 43
camera.location = (-2.25, -7.6, 9.4)
look = Vector((-2.1, 0.1, 0.2))
camera.rotation_euler = (look - camera.location).to_track_quat("-Z", "Y").to_euler()
camera.data.dof.use_dof, camera.data.dof.aperture_fstop = True, 1.6
camera.data.dof.focus_distance = (Vector((0, 0, 0.8)) - camera.location).length
scene.collection.objects.link(camera)
scene.camera = camera

WIDTH, HEIGHT, SAMPLES, OUT, *BROWSER = sys.argv[sys.argv.index("--") + 1 :]
OUT = Path(OUT).resolve()
render(int(WIDTH), int(HEIGHT), int(SAMPLES), str(OUT), clear=False)
if BROWSER:
    with tempfile.TemporaryDirectory() as folder:
        shutil.move(OUT, Path(folder, "picture.png"))
        page = Path(folder, "banner.html")
        page.write_text(WORDS.replace("FONTS", FONTS.as_uri()), encoding="utf-8")
        shot = [f"--screenshot={OUT}", "--window-size=1600,600", "--hide-scrollbars"]
        clear = "--default-background-color=00000000"
        subprocess.run([*BROWSER, *shot, clear, page.as_uri()], check=True, timeout=60)
