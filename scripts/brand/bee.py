"""KOLONİ's bee from its own SVG, modelled and rendered with Blender (5.3.1):

    blender -b --factory-startup -P scripts/brand/bee.py -- LOOK SIZE SAMPLES OUT.png

LOOK is glossy (the bee alone, transparent), tile (the bee on a white tile) or full (the same with
the tile to the edges). The files made from it, by LOOK SIZE SAMPLES:

    frontend/public/brand/koloni-3d-256.png     glossy 256 256
    frontend/public/brand/koloni-3d-96.png      glossy 96 256
    frontend/public/icon-512.png                tile 512 200
    frontend/public/apple-touch-icon.png        full 180 256

docs/assets/ and pages/assets/ hold copies of these. banner.py builds on this file.
"""

import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import bpy
from mathutils import Vector

SVG = Path(__file__).resolve().parents[2] / "frontend/public/brand/koloni_ari_vektor.svg"
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def linear(code):
    channels = (c / 255 for c in bytes.fromhex(code))
    return [((c + 0.055) / 1.055) ** 2.4 if c > 10 / 255 else c / 12.92 for c in channels] + [1]


def points(d, steps=18):
    """An SVG path of M, C, L and Z as points, in the SVG's own units."""
    out, at, op = [], (0, 0), ""
    words = re.findall(r"[MCLZ]|-?[\d.]+", d)
    i = 0
    while i < len(words):
        if words[i].isalpha():
            op = words[i]
            i += 1
            if op == "Z":
                continue
        n = 6 if op == "C" else 2
        v = [float(w) for w in words[i : i + n]]
        i += n
        p = list(zip(v[::2], v[1::2], strict=True))
        if op == "C":
            for s in range(1, steps + 1):
                t = s / steps
                u = 1 - t
                out.append(
                    tuple(
                        u**3 * at[k]
                        + 3 * u * u * t * p[0][k]
                        + 3 * u * t * t * p[1][k]
                        + t**3 * p[2][k]
                        for k in (0, 1)
                    )
                )
        else:
            out.append(p[0])
        at = p[-1]
    return out


def outline(d, flip):
    """An SVG path as a counterclockwise outline, the bee's middle on 0, 0."""
    out = [((1254 - x if flip else x) / 535 - 627 / 535, (618 - y) / 535) for x, y in points(d)]
    clean = [q for k, q in enumerate(out) if math.dist(q, out[k - 1]) > 1e-4]
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(clean, clean[1:] + clean[:1], strict=True))
    return clean if area > 0 else clean[::-1]


def cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def hull(line):
    ordered = sorted(set((round(x, 6), round(y, 6)) for x, y in line))
    out = []
    for run in (ordered, ordered[::-1]):
        side = []
        for p in run:
            while len(side) > 1 and cross(side[-2], side[-1], p) <= 1e-9:
                side.pop()
            side.append(p)
        out += side[:-1]
    return out


def clip(shape, a, nx, ny, by):
    """The part of the shape at least `by` to the inner side of the line through a."""

    def far(p):
        return (p[0] - a[0]) * nx + (p[1] - a[1]) * ny - by

    kept = []
    for p, q in zip(shape, shape[1:] + shape[:1], strict=True):
        d, e = far(p), far(q)
        if d >= 0:
            kept.append(p)
        if d * e < 0:
            t = d / (d - e)
            kept.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return kept


def inset(line, by):
    """A convex outline with each side moved in."""
    shape = line
    for a, b in zip(line, line[1:] + line[:1], strict=True):
        length = math.dist(a, b)
        shape = clip(shape, a, -(b[1] - a[1]) / length, (b[0] - a[0]) / length, by)
    return hull(shape)


def soft(line, bevel, r):
    """The outline `bevel` further in, its corners round: the soft edge grows back out of it."""
    core, out = inset(hull(line), bevel + r), []
    for i, p in enumerate(core):
        a, b = core[i - 1], core[(i + 1) % len(core)]
        s = math.atan2(-(p[0] - a[0]), p[1] - a[1])
        e = math.atan2(-(b[0] - p[0]), b[1] - p[1])
        e = s + (e - s) % (2 * math.pi)
        n = max(1, round((e - s) / math.radians(5)))
        angles = (s + (e - s) * k / n for k in range(n + 1))
        out += [(p[0] + r * math.cos(t), p[1] + r * math.sin(t)) for t in angles]
    return out


def antenna(side, mat):
    def at(x, y, z):
        return (side * (627 - x) / 535, (618 - y) / 535, z)

    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=96, ring_count=48, radius=0.094, location=at(439, 146, 0.10)
    )
    ball = bpy.context.object
    bpy.ops.object.shade_smooth()
    ball.data.materials.append(mat)
    c = bpy.data.curves.new("stalk", "CURVE")
    c.dimensions, c.bevel_depth, c.bevel_resolution = "3D", 1, 16
    c.resolution_u, c.use_fill_caps = 32, True
    s = c.splines.new("BEZIER")
    s.bezier_points.add(1)
    a, b = s.bezier_points
    a.co, a.radius = at(445, 150, 0.10), 0.036
    a.handle_right, a.handle_left = at(520, 178, 0.11), at(420, 140, 0.10)
    b.co, b.radius = at(590, 318, 0.08), 0.047
    b.handle_left, b.handle_right = at(568, 232, 0.11), at(596, 345, 0.06)
    c.materials.append(mat)
    scene.collection.objects.link(bpy.data.objects.new("stalk", c))


def material(name, low, high, y0, y1, rough, **more):
    """Colour from `low` at the bottom to `high` at the top."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    node = t.nodes["Principled BSDF"]
    node.inputs["Roughness"].default_value = rough
    node.inputs["Specular Tint"].default_value = linear(high)
    for k, v in more.items():
        node.inputs[k.replace("_", " ")].default_value = v
    kinds = ("TexCoord", "SeparateXYZ", "MapRange", "ValToRGB")
    place, split, scale, mix = (t.nodes.new(f"ShaderNode{k}") for k in kinds)
    scale.inputs["From Min"].default_value, scale.inputs["From Max"].default_value = y0, y1
    ramp = mix.color_ramp.elements
    ramp[0].color, ramp[1].color = linear(low), linear(high)
    t.links.new(place.outputs["Object"], split.inputs[0])
    t.links.new(split.outputs["Y"], scale.inputs["Value"])
    t.links.new(scale.outputs[0], mix.inputs[0])
    t.links.new(mix.outputs[0], node.inputs["Base Color"])
    return m


def solid(name, lines, half, bevel, z, mat):
    """Flat outlines (any after the first are holes) as a body; the bevel grows out of them."""
    c = bpy.data.curves.new(name, "CURVE")
    c.dimensions, c.fill_mode = "2D", "BOTH"
    c.extrude, c.bevel_depth, c.bevel_resolution, c.offset = half - bevel, bevel, 12, 0
    for line in lines:
        s = c.splines.new("POLY")
        s.points.add(len(line) - 1)
        for p, (x, y) in zip(s.points, line, strict=True):
            p.co = (x, y, 0, 1)
        s.use_cyclic_u = True
    c.materials.append(mat)
    b = bpy.data.objects.new(name, c)
    b.location.z = z
    scene.collection.objects.link(b)
    return b


coat = dict(Coat_Weight=0.32, Coat_Roughness=0.05)
honey = dict(Subsurface_Weight=0.0, Subsurface_Scale=0.12, Coat_Weight=0.4, Coat_Roughness=0.05)
M = {
    "antennae": material("antennae", "0062F0", "1A9BFF", 0.55, 0.98, 0.25, **coat),
    "upper-wings": material("upper", "0058FF", "0E8CFF", -0.15, 0.6, 0.27, **coat),
    "middle-wings": material("middle", "00B8FF", "1CE0FF", -0.62, 0.02, 0.27, **coat),
    "lower-wings": material("lower", "021A50", "0838A0", -1.0, -0.45, 0.3, **coat),
    "head": material("head", "005CF2", "1A96FF", 0.25, 0.62, 0.22, **coat),
    "honey": material("honey", "FF9A00", "FFDA28", -1.0, 0.1, 0.26, **honey),
}
N = "{http://www.w3.org/2000/svg}"


def kind(group, i):
    w = f"{group} {i}"
    if "honey" in w:
        return "honey"
    if "antenna" in w:
        return "antennae"
    if "upper" in w:
        return "upper-wings"
    if "middle" in w:
        return "middle-wings"
    if "lower" in w:
        return "lower-wings"
    return "head" if "head" in w else "honey"


#        half thickness, bevel, z, tilt outwards (the antennae are built by antenna())
HOW = {
    "upper-wings": (0.11, 0.05, 0.02, 9),
    "middle-wings": (0.10, 0.045, -0.03, 6),
    "lower-wings": (0.09, 0.035, -0.08, 3),
    "head": (0.15, 0.06, 0.10, 0),
    "honey": (0.15, 0.034, 0.08, 0),
}


def paths(node, group=""):
    for one in node:
        if one.tag == N + "path":
            yield group, one
        elif one.tag == N + "g":
            yield from paths(one, group + " " + one.get("id", ""))


def bee():
    """The bee, its middle on 0, 0 and about 2 wide."""
    for group, one in paths(ET.parse(SVG).getroot()):
        k = kind(group, one.get("id", ""))
        if k == "antennae":
            continue
        half, bevel, z, tilt = HOW[k]
        line = outline(one.get("d"), "scale(-1" in (one.get("transform") or ""))
        corners = 0.03 if k not in ("honey", "lower-wings") else 0.012
        b = solid(one.get("id") or k, [soft(line, bevel, corners)], half, bevel, z, M[k])
        if tilt:
            b.rotation_euler.y = math.radians(tilt if sum(x for x, _ in line) < 0 else -tilt)
    for side in (-1, 1):
        antenna(side, M["antennae"])


def lamp(name, place, size, power, color="FFFFFF"):
    light = bpy.data.lights.new(name, "AREA")
    light.shape, light.size, light.energy = "DISK", size, power
    light.color = linear(color)[:3]
    b = bpy.data.objects.new(name, light)
    b.location = place
    b.rotation_euler = (-Vector(place)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(b)


def surroundings(low, high, strength):
    """What is reflected: `low` below, `high` above."""
    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    t = world.node_tree
    kinds = ("TexCoord", "SeparateXYZ", "MapRange", "ValToRGB")
    place, split, shift, mix = (t.nodes.new(f"ShaderNode{k}") for k in kinds)
    ramp = mix.color_ramp.elements
    ramp[0].color, ramp[1].color = linear(low), linear(high)
    ramp[0].position, ramp[1].position = 0.3, 0.6
    shift.inputs["From Min"].default_value, shift.inputs["From Max"].default_value = -1, 1
    t.links.new(place.outputs["Generated"], split.inputs[0])
    t.links.new(split.outputs["Y"], shift.inputs["Value"])
    t.links.new(shift.outputs[0], mix.inputs[0])
    t.links.new(mix.outputs[0], t.nodes["Background"].inputs[0])
    t.nodes["Background"].inputs[1].default_value = strength
    scene.world = world


def render(width, height, samples, out, clear=True):
    scene.render.engine = "CYCLES"
    try:
        p = bpy.context.preferences.addons["cycles"].preferences
        p.compute_device_type = "OPTIX"
        p.get_devices()
        for device in p.devices:
            device.use = device.type == "OPTIX"
        scene.cycles.device = "GPU"
    except Exception as why:
        print("CPU", why)
    scene.cycles.samples, scene.cycles.use_denoising = samples, True
    scene.render.film_transparent = clear
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.view_settings.view_transform = "Standard"
    image = scene.render.image_settings
    image.file_format, image.color_mode = "PNG", "RGBA"
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    LOOK, SIZE, SAMPLES, OUT = sys.argv[sys.argv.index("--") + 1 :][:4]
    bee()
    lamp("key", (-2.2, 3.2, 4.2), 2.4, 285, "FFFAF2")
    lamp("fill", (3.5, -0.5, 4.0), 4.0, 95)

    if LOOK in ("tile", "full"):
        # full: to the edges, the phone cuts its own corners
        r, n, e = (0.44, 24, 1.16) if LOOK == "tile" else (0.1, 24, 2.2)
        quarters = ((1, 1, 0), (-1, 1, 0.5), (-1, -1, 1), (1, -1, 1.5))
        corner = [
            (
                sx * (e - r) + r * math.cos(math.pi * turn + math.pi / 2 * s / n),
                sy * (e - r) + r * math.sin(math.pi * turn + math.pi / 2 * s / n),
            )
            for sx, sy, turn in quarters
            for s in range(n + 1)
        ]
        white = material("tile", "DCE6F5", "FFFFFF", -1.1, 1.1, 0.35, Coat_Weight=0.3)
        solid("tile", [corner], 0.10, 0.06, -0.28, white)
        for o in scene.objects:
            if o.name != "tile" and o.type in ("CURVE", "MESH"):
                o.scale = (0.96, 0.96, 0.96)
                o.location *= 0.96
    surroundings("2A3348", "F2F4F8", 0.5)
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    cam.data.type, cam.data.ortho_scale = "ORTHO", 2.62 if LOOK in ("tile", "full") else 2.2
    tilt = math.radians(12)
    cam.location = (0, -6 * math.sin(tilt), 6 * math.cos(tilt))
    cam.rotation_euler = (tilt, 0, 0)
    scene.collection.objects.link(cam)
    scene.camera = cam
    render(int(SIZE), int(SIZE), int(SAMPLES), OUT)
