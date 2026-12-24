// The one object of the page: a piece of comb with the bee on it, drawn live (three.js) behind every
// section. The scroll position says which section's shape it has; between two sections it glides to the
// other side and turns, and as it arrives its cells move into the new shape. Nothing here holds words:
// the tags are HTML, and this file only moves them to where the things are.
import * as T from './assets/three/three.js'

const { sin, cos, PI, min, max, hypot, abs, exp } = Math
const clamp = (x, a = 0, b = 1) => min(b, max(a, x))
const mix = (a, b, f) => a + (b - a) * f
const ease = (x) => ((x = clamp(x)), x * x * x * (x * (x * 6 - 15) + 10))
const color = (hex) => new T.Color(hex)
const NIGHT = '#070c1b'

// ---- Shapes: outlines swept along a profile, so every edge is a true round one with smooth normals ----

/** A solid from rings; each ring is a convex outline (its corners `core`, rounded by `r`) at height `z`,
 *  with its normal's outward and upward part, how open it is to the sky (`ao`) and how much light from
 *  inside the cell reaches it (`warm`). `loop` joins the last ring to the first, else both ends are closed. */
function sweep(rings, { loop = false, step = PI / 14 } = {}) {
  const arcs = rings[0].core.map((p, i, all) => {
    const a = all[(i + all.length - 1) % all.length]
    const b = all[(i + 1) % all.length]
    const from = Math.atan2(-(p[0] - a[0]), p[1] - a[1])
    const turn = (Math.atan2(-(b[0] - p[0]), b[1] - p[1]) - from + 4 * PI) % (2 * PI)
    const n = max(2, Math.ceil(turn / step))
    return Array.from({ length: n + 1 }, (_, k) => from + (turn * k) / n)
  })
  const position = []
  const normal = []
  const baked = []
  const index = []
  const add = (x, y, z, nx, ny, nz, ao, warm) => {
    position.push(x, y, z)
    normal.push(nx, ny, nz)
    baked.push(ao, warm)
  }
  for (const { core, r, z, out, up, ao = 1, warm = 0 } of rings)
    arcs.forEach((arc, i) => {
      for (const a of arc) add(core[i][0] + r * cos(a), core[i][1] + r * sin(a), z, out * cos(a), out * sin(a), up, ao, warm)
    })
  const n = arcs.flat().length
  for (let k = 0; k < rings.length - (loop ? 0 : 1); k++)
    for (let i = 0; i < n; i++) {
      const [a, b] = [k * n + i, k * n + ((i + 1) % n)]
      const [c, d] = [((k + 1) % rings.length) * n + i, ((k + 1) % rings.length) * n + ((i + 1) % n)]
      index.push(...(loop ? [a, b, c, b, d, c] : [a, c, b, b, c, d]))
    }
  if (!loop)
    for (const [k, up] of [[0, rings[0].up], [rings.length - 1, rings.at(-1).up]]) {
      const { ao = 1, warm = 0, z } = rings[k]
      const at = position.length / 3
      const mid = rings[k].core.reduce((s, p) => [s[0] + p[0] / arcs.length, s[1] + p[1] / arcs.length], [0, 0])
      add(...mid, z, 0, 0, up, ao, warm)
      for (let i = 0; i < n; i++)
        if (up > 0) index.push(at, k * n + i, k * n + ((i + 1) % n))
        else index.push(at, k * n + ((i + 1) % n), k * n + i)
    }
  const g = new T.BufferGeometry()
  g.setAttribute('position', new T.Float32BufferAttribute(position, 3))
  g.setAttribute('normal', new T.Float32BufferAttribute(normal, 3))
  g.setAttribute('baked', new T.Float32BufferAttribute(baked, 2))
  g.setIndex(index)
  return g
}

/** A quarter round from flat (up) to upright (out), as [out, up] pairs. */
const quarter = (n) => Array.from({ length: n + 1 }, (_, k) => [sin((k / n) * (PI / 2)), cos((k / n) * (PI / 2))])

/** A flat solid with round edges: half its thickness, the edge's radius and the corners' own. */
function slab(core, half, bevel, r, n = 6) {
  const top = quarter(n).map(([o, u]) => ({ core, r: r + bevel * o, z: half - bevel + bevel * u, out: o, up: u }))
  return sweep([...top, ...top.map((ring) => ({ ...ring, z: -ring.z, up: -ring.up })).reverse()])
}

const hexagon = (apothem, r) =>
  Array.from({ length: 6 }, (_, i) => {
    const a = PI / 2 + (i * PI) / 3
    const size = (apothem - r) / cos(PI / 6)
    return [size * cos(a), size * sin(a)]
  })
const box = (w, h) => [[-w, -h], [w, -h], [w, h], [-w, h]]

const TOP = 0.5 // the cell's upper edge, its bottom at -0.6
const FLOOR = -0.42

function wall() {
  const [outer, inner, r, ri] = [0.846, 0.672, 0.15, 0.13]
  const round = (outer - inner) / 2
  const mid = (outer + inner) / 2
  const rings = []
  const put = (apothem, corner, z, out, up, ao, warm) =>
    rings.push({ core: hexagon(apothem, corner), r: corner, z, out, up, ao, warm })
  // up the outside, over the round lip, down the inside
  for (const [o, u] of quarter(5)) put(outer - 0.06 + 0.06 * o, r, -0.54 - 0.06 * u, o, -u, 0.5, 0.35)
  put(outer, r, 0, 1, 0, 0.8, 0.24)
  for (let k = 0; k <= 12; k++) {
    const a = (k / 12) * PI
    put(mid + round * cos(a), mix(r, ri, k / 12), TOP - round * 1.15 + round * 1.15 * sin(a), cos(a), sin(a), 1, 0.12 + (0.3 * k) / 12)
  }
  for (const [z, ao] of [[0.2, 0.8], [0, 0.55], [-0.2, 0.36], [-0.5, 0.25]]) put(inner, ri, z, -1, 0, ao, 1)
  return sweep(rings, { loop: true })
}

/** What fills a cell: nearly flat, drawn up a little where it meets the wall. */
function pool(dome) {
  const rings = [0, 0.02, 0.05, 0.1, 0.18, 0.3, 0.45, 0.6].map((d) => {
    const lift = dome ? -0.1 * exp(-d * 9) : 0.075 * exp(-d * 16)
    const slope = dome ? 0.9 * exp(-d * 9) : -1.2 * exp(-d * 16)
    const l = hypot(slope, 1)
    const r = max(0.02, 0.13 - d * 0.18)
    return { core: hexagon(0.685 - d, r), r, z: lift, out: slope / l, up: 1 / l, ao: mix(0.5, 1, clamp(d / 0.3)), warm: mix(1, 0.62, clamp(d / 0.5)) }
  })
  return sweep(rings.reverse().map((ring, i, all) => (i ? ring : { ...ring, z: all[0].z, out: 0, up: 1 }))
    .concat([{ core: hexagon(0.685, 0.13), r: 0.13, z: -0.2, out: 0, up: -1, ao: 0.3, warm: 0 }]))
}

// ---- Materials ----

/** Lets a material be lit from within: `glow` is what it shines with, by the instance's own (lit, level)
 *  and by what `baked` holds. Wax lets light through at its thin edges, honey is bright where it is shallow. */
function fromWithin(material, glow, kind) {
  material.onBeforeCompile = (shader) => {
    shader.uniforms.glow = { value: color(glow) }
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nattribute vec2 baked;\nattribute vec2 state;\nvarying vec4 vIn;\nvarying vec3 vAt;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvAt = position + float(gl_InstanceID) * 3.7;\nvIn = vec4(baked, state.x, position.z - state.y);')
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
        uniform vec3 glow; varying vec4 vIn; varying vec3 vAt;
        float hash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
        float soft(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
          return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
            mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z); }`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        float cloud = soft(vAt * 2.2) * 0.6 + soft(vAt * 6.0) * 0.4;
        diffuseColor.rgb *= mix(vec3(0.72, 0.6, 0.45), vec3(1.12, 1.1, 1.05), cloud);`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
        roughnessFactor *= 0.75 + 0.5 * cloud;`)
      .replace('#include <emissivemap_fragment>', `float edge = 1.0 - abs(dot(normal, normalize(vViewPosition)));
        ${kind === 'lid' ? 'totalEmissiveRadiance += glow * vIn.z * 0.05;' : kind === 'wall'
          ? 'totalEmissiveRadiance += glow * vIn.z * (vIn.y * (0.05 + 0.8 * exp(-max(vIn.w, 0.0) * 3.0)) + 0.1 * edge * edge);'
          : 'totalEmissiveRadiance += glow * vIn.z * (0.12 + 0.5 * vIn.y * cloud);'}`)
      .replace('#include <aomap_fragment>', `reflectedLight.indirectDiffuse *= vIn.x;
        reflectedLight.indirectSpecular *= mix(vIn.x, 1.0, 0.25);
        reflectedLight.directDiffuse *= mix(vIn.x, 1.0, 0.5);`)
  }
  return material
}

const physical = (hex, roughness, more) => new T.MeshPhysicalMaterial({ color: hex, roughness, ...more })

/** From `low` at its bottom to `high` at its top, as the logo's own pieces are. */
function shaded(geometry, low, high) {
  const p = geometry.attributes.position
  geometry.computeBoundingBox()
  const { min: a, max: b } = geometry.boundingBox
  const [l, h, c] = [color(low), color(high), new T.Color()]
  const out = new Float32Array(p.count * 3)
  for (let i = 0; i < p.count; i++) c.lerpColors(l, h, (p.getY(i) - a.y) / (b.y - a.y)).toArray(out, i * 3)
  geometry.setAttribute('color', new T.BufferAttribute(out, 3))
  return geometry
}

// ---- The bee: its logo's pieces (frontend/public/brand/koloni_ari_vektor.svg), drawn in by the edge's
// radius as scripts/brand/bee.py does it. Each: outline, half thickness, bevel, corners, z, tilt, colours, mirrored
const PIECES = [
  [[[-0.802, -0.046], [-0.328, 0.182], [-0.241, 0.308], [-0.375, 0.488], [-0.402, 0.494], [-0.439, 0.479], [-0.8, 0.245]], 0.11, 0.05, 0.03, 0.02, 9, '#0050f0', '#0e80ff', true],
  [[[-0.101, 0.5], [-0.008, 0.354], [0.004, 0.352], [0.102, 0.502], [0.01, 0.517], [-0.076, 0.508]], 0.15, 0.06, 0.03, 0.1, 0, '#005cf2', '#1a96ff', false],
  [[[-0.805, -0.512], [-0.783, -0.529], [-0.77, -0.526], [-0.429, -0.35], [-0.324, -0.181], [-0.388, -0.083], [-0.401, -0.077], [-0.425, -0.084], [-0.805, -0.271]], 0.1, 0.045, 0.03, -0.03, 6, '#00a8ff', '#1cdcff', true],
  [[[-0.632, -0.645], [-0.134, -0.93], [-0.122, -0.934], [-0.4, -0.526]], 0.09, 0.035, 0.012, -0.08, 3, '#021a50', '#0838a0', true],
  [[[-0.25, -0.023], [-0.141, -0.166], [-0.118, -0.179], [0.111, -0.18], [0.124, -0.177], [0.244, -0.035], [0.242, -0.022], [0.021, 0.185], [-0.003, 0.193], [-0.032, 0.183], [-0.24, -0.007]], 0.15, 0.034, 0.012, 0.08, 0, '#ffa60a', '#ffd428', false],
  [[[-0.232, -0.39], [0.237, -0.39], [0.193, -0.325], [0.181, -0.319], [-0.182, -0.319]], 0.15, 0.034, 0.012, 0.08, 0, '#ff9c04', '#ffbe18', false],
  [[[-0.216, -0.551], [-0.169, -0.615], [0.164, -0.618], [0.218, -0.551]], 0.15, 0.034, 0.012, 0.08, 0, '#ff9600', '#ffb00c', false],
  [[[-0.06, -0.771], [-0.001, -0.854], [0.059, -0.771]], 0.15, 0.034, 0.012, 0.08, 0, '#ff9000', '#ffa608', false],
]

function makeBee() {
  const bee = new T.Group()
  const coat = physical('#fff', 0.26, { vertexColors: true, clearcoat: 0.4, clearcoatRoughness: 0.12, envMapIntensity: 0.8 })
  const wings = []
  for (const [core, half, bevel, r, z, tilt, low, high, both] of PIECES)
    for (const side of both ? [1, -1] : [1]) {
      const line = side > 0 ? core : core.map(([x, y]) => [-x, y]).reverse()
      const piece = new T.Mesh(shaded(slab(line, half, bevel, r, 7), low, high), coat)
      piece.position.z = z
      piece.rotation.y = (side * tilt * PI) / 180
      if (both) wings.push({ piece, side, rest: piece.rotation.y })
      bee.add(piece)
    }
  for (const side of [-1, 1]) {
    const at = (x, y, z) => new T.Vector3((side * (627 - x)) / 535, (618 - y) / 535, z)
    const ball = new T.Mesh(shaded(new T.SphereGeometry(0.094, 40, 28), '#0870f8', '#2aa0ff'), coat)
    ball.position.copy(at(439, 146, 0.1))
    const line = new T.CatmullRomCurve3([at(445, 150, 0.1), at(500, 176, 0.11), at(556, 236, 0.105), at(590, 318, 0.08)])
    bee.add(ball, new T.Mesh(shaded(new T.TubeGeometry(line, 32, 0.04, 14), '#0062f0', '#1a8cff'), coat))
  }
  return { bee, wings }
}

// ---- What the agents run on: a terminal for a CLI, a key for an API, a chip for a model on this machine ----

const ink = physical('#0b1430', 0.22, { clearcoat: 1, clearcoatRoughness: 0.08 })
const light = new T.MeshBasicMaterial({ color: color('#c4efff') })
const honeyLight = new T.MeshBasicMaterial({ color: color('#ffbe45') })
const brass = new T.MeshStandardMaterial({ color: '#ffbe45', metalness: 1, roughness: 0.24 })

function stroke(a, b, width, material) {
  const m = new T.Mesh(new T.CapsuleGeometry(width, hypot(b[0] - a[0], b[1] - a[1]), 5, 10), material)
  m.position.set((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0)
  m.rotation.z = Math.atan2(b[1] - a[1], b[0] - a[0]) - PI / 2
  return m
}

/** The sign on the far side of a thing, seen when it turns round and goes to work. */
const SIGNS = {
  code: [[[-0.24, 0.16], [0.02, 0.16]], [[0.12, 0.16], [0.26, 0.16]], [[-0.14, 0], [0.2, 0]], [[-0.24, -0.16], [-0.02, -0.16]]],
  check: [[[-0.18, 0], [-0.05, -0.14]], [[-0.05, -0.14], [0.2, 0.15]]],
  lens: [[[0.08, -0.07], [0.2, -0.19]]],
  lines: [[[-0.2, 0.15], [0.2, 0.15]], [[-0.2, 0], [0.2, 0]], [[-0.2, -0.15], [0.06, -0.15]]],
}
function sign(name, half) {
  const g = new T.Group()
  for (const [a, b] of SIGNS[name]) g.add(stroke(a, b, 0.03, honeyLight))
  if (name === 'lens') {
    const ring = new T.Mesh(new T.TorusGeometry(0.14, 0.03, 12, 40), honeyLight)
    ring.position.set(-0.03, 0.05, 0)
    g.add(ring)
  }
  g.rotation.y = PI
  g.position.z = -half
  return g
}

function terminal(work) {
  const g = new T.Group()
  g.add(new T.Mesh(slab(box(0.36, 0.25), 0.075, 0.045, 0.06), ink))
  for (const [a, b] of [[[-0.25, 0.13], [-0.11, 0]], [[-0.11, 0], [-0.25, -0.13]], [[0, -0.13], [0.2, -0.13]]]) {
    const s = stroke(a, b, 0.032, light)
    s.position.z = 0.078
    g.add(s)
  }
  if (work) g.add(sign(work, 0.078))
  return g
}

function key() {
  const g = new T.Group()
  g.add(new T.Mesh(new T.TorusGeometry(0.19, 0.062, 20, 56), brass))
  g.children[0].position.y = 0.24
  g.add(stroke([0, 0.03], [0, -0.42], 0.055, brass), stroke([0.03, -0.4], [0.16, -0.4], 0.042, brass), stroke([0.03, -0.25], [0.12, -0.25], 0.042, brass))
  g.rotation.z = -0.5
  const stand = new T.Group()
  stand.add(g)
  return stand
}

function chip(work) {
  const g = new T.Group()
  g.add(new T.Mesh(slab(box(0.3, 0.3), 0.075, 0.035, 0.03), ink))
  const middle = new T.Mesh(slab(box(0.12, 0.12), 0.03, 0.02, 0.03), brass)
  middle.position.z = 0.08
  g.add(middle)
  for (let i = -1.5; i < 2; i++)
    for (const s of [-1, 1])
      g.add(stroke([s * 0.3, i * 0.15], [s * 0.44, i * 0.15], 0.026, brass), stroke([i * 0.15, s * 0.3], [i * 0.15, s * 0.44], 0.026, brass))
  if (work) g.add(sign(work, 0.078))
  return g
}

// ---- The comb's cells, and the shape each section gives them ----

const where = ([q, r]) => [Math.sqrt(3) * (q + r / 2), 1.5 * r]
const CELLS = [
  { at: [0, 0], name: 'bee' },
  { at: [-1, 1], name: 'claude' },
  { at: [0, 1], name: 'codex' },
  { at: [1, 0], name: 'copilot' },
  { at: [-1, 0], name: 'agy' },
  { at: [0, -1], name: 'api' },
  { at: [1, -1], name: 'local' },
  ...[[1, 1], [2, -1], [2, -2], [1, -2], [-2, 0], [-2, 1], [-2, 2], [-1, 2], [2, 0], [-3, 2]].map((at) => ({ at })),
].map((cell, i) => {
  const [x, y] = where(cell.at)
  const chance = (k) => abs(sin((i + 1) * 12.9898 + k * 78.233) * 43758.5453) % 1
  return { ...cell, i, x, y, far: hypot(x, y), chance, inner: i > 0 && i < 7 }
})
const at = Object.fromEntries(CELLS.filter((c) => c.name).map((c) => [c.name, c]))
const CREW = ['claude', 'codex', 'copilot', 'local'] // who gets a branch

// A cell in a section's shape: place, turn, how lit, how full (0 to 1) and how much wax lid; `thing` is what stands over it
const SHAPES = {
  whole: (c) => ({
    x: c.x, y: c.y, z: c.i ? 0.16 * (c.chance(1) - 0.5) - 0.02 * c.far : 0.05,
    lit: c.i ? (c.inner ? 0.75 : 0.12 + 0.5 * (c.chance(9) > 0.7)) : 0.6, full: c.i ? mix(0.25, 0.8, c.chance(2)) : 0.9, lid: c.i % 5 === 4 ? 1 : 0,
  }),
  team: (c) =>
    c.inner
      ? { x: c.x * 1.42, y: c.y * 1.42, z: 0.5, rx: -c.y * 0.13, ry: c.x * 0.13, lit: 1, full: 0.7, thing: 1 }
      : { x: c.x * (c.i ? 1.06 : 1), y: c.y * (c.i ? 1.06 : 1), z: c.i ? -1.7 : 0.35, rx: -c.y * 0.05, ry: c.x * 0.05, lit: c.i ? 0.05 : 0.8, full: c.i ? 0.2 : 0.9 },
  apart: (c) => {
    const spot = { claude: [-2.9, 2.25, 0.5], codex: [2.35, 2.7, 0.9], copilot: [3.25, -0.75, 0.3], local: [0.9, -3.1, 0.8] }[c.name]
    if (spot) return { x: spot[0], y: spot[1], z: spot[2], rx: -spot[1] * 0.1, ry: spot[0] * 0.09, lit: 1, full: 0.8, thing: 1, work: 1 }
    const out = c.inner ? 1.95 : 1.52
    return c.i
      ? { x: c.x * out - 0.5, y: c.y * out + 0.25, z: -2.4 - 1.4 * c.chance(3), rx: 0.9 * (c.chance(4) - 0.5), ry: 0.9 * (c.chance(5) - 0.5), rz: 0.8 * (c.chance(6) - 0.5), lit: 0.05, full: 0.25 }
      : { x: -0.35, y: -0.2, z: 0.3, lit: 1, full: 0.9 }
  },
}
const NONE = { rx: 0, ry: 0, rz: 0, lid: 0, thing: 0, work: 0 }
// The whole object in a section: how large, and turned how
const STANDS = {
  whole: { size: 1.02, pitch: -0.54, yaw: -0.42, roll: 0.08 },
  team: { size: 0.95, pitch: -0.4, yaw: 0.34, roll: -0.04 },
  apart: { size: 0.8, pitch: -0.36, yaw: -0.34, roll: 0.03 },
}

// ---- The scene ----

function surroundings(renderer) {
  // A photographer's room: a large soft lamp above, a cold one behind at the right, a warm strip below
  const room = new T.Scene()
  room.background = color('#0a1430')
  const lamp = (hex, power, [w, h], [x, y, z]) => {
    const m = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ color: color(hex).multiplyScalar(power), side: T.DoubleSide }))
    m.position.set(x, y, z)
    m.lookAt(0, 0, 0)
    room.add(m)
  }
  lamp('#fff3e0', 10, [3.4, 6], [-9, -1.5, 3])
  lamp('#dfeaff', 4, [8, 2.4], [0, 9, -4.5])
  lamp('#6ea4ff', 2.6, [3, 8], [8, 2, -3])
  lamp('#5a8dff', 2.4, [9, 2], [0, 6, -7])
  lamp('#ffb04a', 2.6, [8, 1.4], [2, -7, 3])
  const maker = new T.PMREMGenerator(renderer)
  const { texture } = maker.fromScene(room, 0.02)
  maker.dispose()
  return texture
}

/** A thread of light between two cells that stretches as they part; it is bent in the shader. */
function makeThread() {
  const [along, round] = [48, 10]
  const p = []
  const index = []
  for (let i = 0; i <= along; i++) for (let k = 0; k < round; k++) p.push(i / along, (k / round) * 2 * PI, 0)
  for (let i = 0; i < along; i++)
    for (let k = 0; k < round; k++) {
      const [a, b] = [i * round + k, i * round + ((k + 1) % round)]
      index.push(a, b, a + round, b, b + round, a + round)
    }
  const g = new T.BufferGeometry()
  g.setAttribute('position', new T.Float32BufferAttribute(p, 3))
  g.setIndex(index)
  const uniforms = { a: { value: new T.Vector3() }, m: { value: new T.Vector3() }, b: { value: new T.Vector3() }, grown: { value: 0 }, time: { value: 0 } }
  const material = new T.ShaderMaterial({
    uniforms,
    vertexShader: `uniform vec3 a, m, b; uniform float grown; varying float u;
      void main() {
        u = position.x * grown;
        vec3 p = mix(mix(a, m, u), mix(m, b, u), u);
        vec3 t = normalize(mix(m - a, b - m, u) + vec3(1e-4));
        vec3 n = normalize(cross(t, vec3(0.0, 0.0, 1.0)));
        p += 0.05 * min(1.0, grown * 8.0) * (n * cos(position.y) + cross(t, n) * sin(position.y));
        gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
      }`,
    fragmentShader: `uniform float time; varying float u;
      void main() {
        float run = pow(0.5 + 0.5 * cos((u - time * 0.22) * 6.2832), 24.0);
        gl_FragColor = vec4(mix(vec3(0.02, 0.42, 1.0), vec3(0.5, 0.95, 1.0), run) * (0.95 + 0.6 * run), 1.0);
      }`,
  })
  const mesh = new T.Mesh(g, material)
  mesh.frustumCulled = false
  return { mesh, uniforms }
}

function start(canvas) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance' })
  renderer.toneMapping = T.NeutralToneMapping
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = T.PCFShadowMap
  const scene = new T.Scene()
  scene.environment = surroundings(renderer)
  scene.environmentIntensity = 0.5
  scene.fog = new T.Fog(NIGHT, 25, 36)
  const camera = new T.PerspectiveCamera(24, 1, 1, 80)
  const AWAY = 25
  camera.position.z = AWAY

  // The night behind it: a soft light that goes where the object goes, with a little noise against bands
  const halo = { value: new T.Vector2() }
  const aspect = { value: 1 }
  const night = new T.Mesh(
    new T.PlaneGeometry(2, 2),
    new T.ShaderMaterial({
      uniforms: { halo, aspect }, depthTest: false, depthWrite: false,
      vertexShader: 'varying vec2 p; void main() { p = position.xy; gl_Position = vec4(position.xy, 1.0, 1.0); }',
      fragmentShader: `varying vec2 p; uniform vec2 halo; uniform float aspect;
        float noise(vec2 q) { return fract(sin(dot(q, vec2(12.9898, 78.233))) * 43758.5453); }
        void main() {
          vec2 d = (p - halo) * vec2(aspect, 1.0);
          float r = dot(d, d);
          vec3 c = vec3(0.0021, 0.0037, 0.0110) + vec3(0.0055, 0.0175, 0.062) * exp(-r * 1.5);
          // the tone mapping takes most of the grey out of what is this dark; this gives it back
          float least = min(c.r, min(c.g, c.b));
          c += 0.4 * sqrt(least) - least;
          gl_FragColor = vec4(c + (noise(gl_FragCoord.xy) - 0.5) * 0.0016, 1.0);
        }`,
    }),
  )
  night.frustumCulled = false
  night.renderOrder = -1
  scene.add(night)

  const sun = new T.DirectionalLight('#fff0dc', 2.5)
  sun.position.set(-3.5, 14, 9)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  sun.shadow.radius = 2
  sun.shadow.normalBias = 0.03
  sun.shadow.bias = -0.0004
  Object.assign(sun.shadow.camera, { left: -6.5, right: 6.5, top: 6.5, bottom: -6.5, near: 4, far: 34 })
  const cold = new T.DirectionalLight('#8fb8ff', 1.7)
  cold.position.set(10, 3, -5)
  scene.add(sun, cold, new T.HemisphereLight('#8fb4ff', '#3a1c00', 0.25))

  const object = new T.Group()
  scene.add(object)
  const n = CELLS.length
  const state = new T.InstancedBufferAttribute(new Float32Array(n * 2), 2)
  const many = (geometry, material) => {
    geometry.setAttribute('state', state)
    const m = new T.InstancedMesh(geometry, material, n)
    m.castShadow = m.receiveShadow = true
    m.frustumCulled = false
    object.add(m)
    return m
  }
  const walls = many(wall(), fromWithin(physical('#e6a23a', 0.42, { clearcoat: 0.3, clearcoatRoughness: 0.3 }), '#ff6a00', 'wall'))
  const honey = many(pool(false), fromWithin(physical('#d86a00', 0.14, { clearcoat: 1, clearcoatRoughness: 0.03 }), '#ff7400', 'honey'))
  const lids = many(pool(true), fromWithin(physical('#f1cd8e', 0.5, { clearcoat: 0.25, clearcoatRoughness: 0.35 }), '#ff7a10', 'lid'))

  const { bee, wings } = makeBee()
  const things = { claude: terminal('lens'), codex: terminal('code'), copilot: terminal('check'), agy: terminal(), api: key(), local: chip('lines') }
  object.add(bee, ...Object.values(things))
  const threads = CREW.map(() => makeThread())
  const bead = slab(hexagon(0.13, 0.03), 0.055, 0.028, 0.03)
  const beads = CREW.map(() => [0.36, 0.55, 0.74].map(() => new T.Mesh(bead, physical('#ffa516', 0.3, { clearcoat: 0.6, emissive: '#ff7a00', emissiveIntensity: 0.25 }))))
  object.add(...beads.flat())
  object.traverse((o) => { if (o.isMesh) o.castShadow = o.receiveShadow = true })
  for (const { mesh } of threads) { mesh.castShadow = false; object.add(mesh) }

  const target = new T.WebGLRenderTarget(4, 4, { type: T.HalfFloatType, samples: 4 })
  const composer = new T.EffectComposer(renderer, target)
  const bloom = new T.UnrealBloomPass(new T.Vector2(4, 4), 0.16, 0.7, 0.8)
  composer.addPass(new T.RenderPass(scene, camera))
  composer.addPass(bloom)
  composer.addPass(new T.OutputPass())

  // ---- Where the page is ----
  const parts = [...document.querySelectorAll('[data-shape]')].map((el) => ({
    el, shape: el.dataset.shape, side: el.dataset.side === 'left' ? -1 : 1, tags: [...el.querySelectorAll('[data-at]')],
  }))
  let [width, height, upright, ratio, top] = [0, 0, false, 0, scrollY]
  let quality = 1
  function measure() {
    width = canvas.clientWidth
    height = canvas.clientHeight
    upright = width < 820 || width < height
    for (const part of parts) {
      const box = part.el.getBoundingClientRect()
      part.from = box.top + scrollY
      part.to = part.from + max(0, box.height - height)
    }
    resize()
  }
  function resize() {
    ratio = min(devicePixelRatio, 2) * quality
    renderer.setPixelRatio(ratio)
    renderer.setSize(width, height, false)
    composer.setPixelRatio(ratio)
    composer.setSize(width, height)
    aspect.value = width / height
    camera.aspect = width / height
  }

  const pointer = { x: 0, y: 0, sx: 0, sy: 0 }
  addEventListener('pointermove', (e) => {
    if (e.pointerType === 'mouse') Object.assign(pointer, { x: e.clientX / width - 0.5, y: e.clientY / height - 0.5 })
  })

  const shapeOf = (name, c) => ({ ...NONE, ...SHAPES[name](c) })
  const poses = CELLS.map((c) => Object.fromEntries(Object.keys(SHAPES).map((s) => [s, shapeOf(s, c)])))
  const now = CELLS.map(() => ({ ...NONE }))
  const [m4, v, q, e, one, w] = [new T.Matrix4(), new T.Vector3(), new T.Quaternion(), new T.Euler(), new T.Vector3(), new T.Vector3()]

  /** The section before and after the page's place, how far the glide between them is, and the change. */
  function place(y) {
    let i = 0
    while (i < parts.length - 1 && y > parts[i].to) i++
    // now y is within part i, or on the way from i-1 to i
    const [a, b] = [parts[max(0, i - 1)], parts[i]]
    const way = max(1, b.from - a.to)
    const f = i ? (y - a.to) / way : 1
    // the change starts when the object is half way over, and ends a little after the text stands still
    return { a, b, glide: ease(f), change: i ? clamp((y - a.to - way * 0.42) / (way * 0.58 + (b.to - b.from) * 0.42)) : 1 }
  }

  function pose(time, { a, b, glide, change }) {
    CELLS.forEach((c, i) => {
      const [from, to] = [poses[i][a.shape], poses[i][b.shape]]
      const late = 0.3 * (c.far / 5.2) * (0.6 + 0.4 * c.chance(7))
      const f = ease((change - late) / 0.7)
      for (const k in to) now[i][k] = mix(from[k], to[k], f)
      const s = now[i]
      const breath = sin(time * 0.9 + c.chance(8) * 6.3)
      s.z += 0.03 * breath
      s.lit *= 1 + 0.12 * breath
      m4.compose(v.set(s.x, s.y, s.z), q.setFromEuler(e.set(s.rx, s.ry, s.rz)), one.setScalar(1))
      walls.setMatrixAt(i, m4)
      const level = mix(FLOOR + 0.06, TOP - 0.16, s.full)
      state.setXY(i, s.lit, level)
      w.set(0, 0, level).applyQuaternion(q).add(v)
      honey.setMatrixAt(i, m4.compose(w, q, one))
      w.set(0, 0, TOP - 0.1).applyQuaternion(q).add(v)
      lids.setMatrixAt(i, m4.compose(w, q, one.setScalar(c.i ? max(1e-4, ease(s.lid)) : 1)))

      const thing = things[c.name]
      if (thing) {
        const up = ease(s.thing)
        thing.visible = up > 0.002
        w.set(0, 0, mix(-0.1, 1.02, up) + 0.04 * sin(time * 1.3 + i)).applyQuaternion(q).add(v)
        thing.position.copy(w)
        thing.scale.setScalar(max(1e-3, up) * 1.42)
        thing.rotation.set(s.rx + 0.05 * sin(time + i), s.ry + (1 - up) * -2.6 + PI * ease(s.work) + 0.09 * sin(time * 0.8 + i * 2), 0)
      }
    })
    state.needsUpdate = walls.instanceMatrix.needsUpdate = honey.instanceMatrix.needsUpdate = lids.instanceMatrix.needsUpdate = true

    const home = now[0]
    bee.position.set(home.x, home.y - 0.02, home.z + TOP + 0.42 + 0.04 * sin(time * 0.9))
    bee.rotation.set(0.26, home.ry, 0)
    bee.scale.setScalar(1.42)
    const beat = 0.05 * sin(time * 1.7) + 0.1 * max(0, sin(time * 0.55)) ** 12 * sin(time * 34)
    for (const { piece, side, rest } of wings) piece.rotation.y = rest + side * (0.03 + beat)

    CREW.forEach((name, k) => {
      const s = now[at[name].i]
      const { mesh, uniforms: u } = threads[k]
      const grown = ease(s.work)
      mesh.visible = grown > 0.002
      u.a.value.set(home.x, home.y, home.z + 0.1)
      u.b.value.set(s.x, s.y, s.z + 0.1)
      // it leaves the bee's cell sideways and comes in to the agent's, as a branch in git's graph does
      u.m.value.set(mix(home.x, s.x, 0.62), mix(home.y, s.y, 0.2), max(home.z, s.z) + 1)
      u.grown.value = grown
      u.time.value = time + k * 1.3
      beads[k].forEach((one, j) => {
        const f = [0.42, 0.55, 0.68][j]
        const { a: A, m: M, b: B } = u
        for (const x of 'xyz') one.position[x] = mix(mix(A.value[x], M.value[x], f), mix(M.value[x], B.value[x], f), f)
        one.scale.setScalar(max(1e-3, ease((s.work - 0.55 - j * 0.12) / 0.2)))
        one.visible = one.scale.x > 0.002
        one.rotation.set(0.2, 0.3 * sin(time + j), 0)
      })
    })

    const [p, r] = [STANDS[a.shape], STANDS[b.shape]]
    const s = mix(p.size, r.size, glide)
    const drift = 0.05 * sin(time * 0.35)
    const swing = sin(glide * PI) * (b.side - a.side) * 0.12
    object.rotation.set(mix(p.pitch, r.pitch, glide) + 0.03 * sin(time * 0.5) + pointer.sy * 0.1, mix(p.yaw, r.yaw, glide) + drift + swing + pointer.sx * 0.16, mix(p.roll, r.roll, glide))
    // smaller while it crosses, so that it passes between the two texts
    const crossing = a === b || a.side === b.side ? 0 : sin(clamp(glide) * PI)
    const wide = clamp(width / height / 1.78, 0.55, 1.12)
    object.scale.setScalar(s * (upright ? 0.52 : wide) * (1 - (upright ? 0 : 0.2) * crossing))
    const side = mix(a.side, b.side, glide)
    halo.value.set(upright ? 0 : side * 0.46, upright ? 0.42 : 0)
    // the lens is shifted, not the object: the lights and its perspective stay as they are
    camera.setViewOffset(width, height, (-halo.value.x * width) / 2, (halo.value.y * height) / 2, width, height)
  }

  function tags({ a, b, change }) {
    for (const part of parts) {
      const on = part === b && (part === a || change > 0.9)
      for (const tag of part.tags) {
        tag.classList.toggle('on', on)
        if (part !== a && part !== b) continue
        const [name, dx = 0, dy = 0] = tag.dataset.at.split(' ')
        const s = now[at[name].i]
        w.set(s.x + +dx, s.y + +dy, s.z + 0.9).applyMatrix4(object.matrixWorld).project(camera)
        tag.style.transform = `translate(${(((w.x + 1) * width) / 2).toFixed(1)}px,${(((1 - w.y) * height) / 2).toFixed(1)}px) translate(-50%,-50%)`
      }
    }
  }

  // ---- The loop. On a slow machine the picture gets coarser, never the movement ----
  let [last, slow, seen] = [0, 0, 0]
  function frame(ms) {
    requestAnimationFrame(frame)
    const dt = min(0.05, (ms - last) / 1000)
    if (last && ms - last < 100) {
      slow = mix(slow, ms - last, 0.05)
      // shortcut: 21 ms fits screens of 60 Hz and more; a 50 Hz one would lose sharpness for nothing
      if (++seen > 60 && slow > 21 && quality > 0.5) {
        quality *= 0.82
        seen = 0
        resize()
      }
    }
    last = ms
    top += (scrollY - top) * (1 - exp(-dt * 9))
    if (abs(scrollY - top) < 0.05) top = scrollY
    pointer.sx += (pointer.x - pointer.sx) * (1 - exp(-dt * 3))
    pointer.sy += (pointer.y - pointer.sy) * (1 - exp(-dt * 3))
    const spot = place(top)
    pose(ms / 1000, spot)
    object.updateMatrixWorld()
    tags(spot)
    composer.render(dt)
  }
  measure()
  // once with everything in sight, so that no material is made ready in the middle of a movement
  pose(0, place(top))
  object.traverse((o) => (o.visible = true))
  composer.render(0)
  new ResizeObserver(measure).observe(document.body)
  addEventListener('resize', measure)
  requestAnimationFrame((ms) => {
    frame(ms)
    document.documentElement.classList.add('live')
  })
}

if (!matchMedia('(prefers-reduced-motion: reduce)').matches) start(document.querySelector('.object'))
