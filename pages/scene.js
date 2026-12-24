// The page's one scene, drawn live (three.js) behind every section. It begins inside a dark hive, where the
// camera goes along while light runs in the seams; honey fills the comb, the camera comes out, the cells
// further off sink away, and what stays afloat is a piece of comb with the chat, a speech bubble, over its middle.
// The bee is there at the very end only. That piece goes down the page:
// between two sections it glides to the other side and turns, and its cells move into the section's shape.
// The scroll position says where in all this the page is. No words here: the tags are HTML, and this file only
// moves them to where the things are.
import * as T from './assets/three/three.js'

const { sin, cos, PI, min, max, hypot, abs, exp } = Math
const clamp = (x, a = 0, b = 1) => min(b, max(a, x))
const mix = (a, b, f) => a + (b - a) * f
const ease = (x) => ((x = clamp(x)), x * x * x * (x * (x * 6 - 15) + 10))
const color = (hex) => new T.Color(hex)
/** 0 before a, 1 after b, softly between. */
const rise = (t, a, b) => ease((t - a) / (b - a))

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

const LAMPS = 5
/** What lit cells throw on what is near them: where, how far it reaches (1 / its square), and its colour. */
const lamps = {
  lampAt: { value: Array.from({ length: LAMPS }, () => new T.Vector4(0, 0, -50, 1)) },
  lampLight: { value: Array.from({ length: LAMPS }, () => new T.Color(0)) },
}
/** The first screen's light from deep under the hive, that comes up between its cells in a few places and most round
 *  the chat's: how much, and the time it drifts with. */
const seams = { seam: { value: new T.Vector2() } }
/** How strong everything lit after the first screen is: rings, lines and what they throw on the cells. Much over 0.8
 *  the tone mapping takes the colour out of it and leaves it white, as neon is. */
const CALM = 0.85
const SOFT = `
  float hash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
  float soft(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
      mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z); }`
const DEEP = `uniform vec2 seam;
  vec3 deep(vec2 at) {
    // (none at the hive's edge, where one would see under it)
    float some = smoothstep(0.56, 0.86, soft(vec3(at * 0.62 + 4.0, seam.y * 0.05))) * smoothstep(0.72, 0.5, length(at / vec2(12.0, 9.6)));
    float hearth = smoothstep(1.9, 0.5, length(at - vec2(0.55, -0.35)));
    return vec3(1.0, 0.4, 0.05) * seam.x * max(some, hearth) * (0.25 + 0.75 * soft(vec3(at * 1.7, seam.y * 0.14)));
  }`
/** The night behind everything, with a soft light that goes where the comb goes. What is far off fades into it. */
const night = { halo: { value: new T.Vector2() }, aspect: { value: 1 }, open: { value: 0 }, screen: { value: new T.Vector2(1, 1) } }
const NIGHT = `uniform vec2 halo, screen; uniform float aspect, open;
  // the tone mapping takes most of the grey out of what is this dark; this gives it back
  vec3 dark(vec3 c) { float least = min(c.r, min(c.g, c.b)); return c + 0.4 * sqrt(least) - least; }
  vec3 night() {
    vec2 p = gl_FragCoord.xy / screen * 2.0 - 1.0, d = (p - halo) * vec2(aspect, 1.0);
    return dark(vec3(0.0021, 0.0037, 0.0110) + vec3(0.0055, 0.0175, 0.062) * open * exp(-dot(d, d) * 1.5));
  }`
const vec = (hex) => `vec3(${color(hex).toArray().map((c) => c.toFixed(4))})`

/** What differs between the comb's three materials: its bare colour and roughness (as a part of the material's
 *  own), where the amber is, the colour of its light and how that comes through. */
const KINDS = {
  wall: {
    bare: vec('#2a3352'), rough: '0.86', light: vec('#ff7600'),
    // the amber climbs the wall from below, its front as uneven as the wax
    amber: 'smoothstep(front + 0.16, front - 0.16, vAt.z)',
    shine: 'glow * (vBaked.y * (0.05 + 0.8 * exp(-max(vAt.z - vState.y, 0.0) * 3.0)) + 0.1 * edge * edge) * mix(mix(0.1, 1.0, amber), 1.0, smoothstep(0.5, 1.0, vBaked.y))',
  },
  honey: { bare: vec('#10172e'), rough: '4.4', light: vec('#ff8400'), amber: 'vHue.x', shine: 'glow * (0.12 + 0.5 * vBaked.y * cloud) * (1.0 + 0.7 * vHue.y)' },
  lid: { bare: vec('#10172e'), rough: '1.0', light: vec('#ff7a10'), amber: '1.0', shine: 'glow * 0.05' },
}

/** The comb's own materials. Each cell has its own `state` (how lit, how high its honey stands, a number of its
 *  own, how far the amber has soaked up its wall) and `hue` (honey or a bare floor, blue light or amber, how far
 *  it is gone into the night);
 *  `baked` is what the shape knows: how open to the sky a place is, and how near to the light within. */
function comb(material, kind) {
  const { bare, rough, light, amber, shine } = KINDS[kind]
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, lamps, night, seams)
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', `#include <common>
        attribute vec2 baked; attribute vec3 hue; attribute vec4 state;
        varying vec2 vBaked; varying vec3 vHue; varying vec4 vState; varying vec3 vAt, vIn, vUp;`)
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        vBaked = baked; vHue = hue; vState = state; vAt = position;
        vIn = (instanceMatrix * vec4(position, 1.0)).xyz; vUp = mat3(instanceMatrix) * objectNormal;`)
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
        uniform vec4 lampAt[${LAMPS}]; uniform vec3 lampLight[${LAMPS}];
        varying vec2 vBaked; varying vec3 vHue; varying vec4 vState; varying vec3 vAt, vIn, vUp;
        ${NIGHT}
        ${SOFT} ${kind === 'wall' ? DEEP : ''}`)
      .replace('#include <color_fragment>', `
        float cloud = soft((vAt + vState.z) * 2.2) * 0.6 + soft((vAt + vState.z) * 6.0) * 0.4;
        float front = mix(-1.1, 1.1, vState.w) + (cloud - 0.5) * 0.5;
        float amber = ${amber};
        diffuseColor.rgb = mix(${bare}, diffuseColor.rgb * mix(vec3(0.72, 0.6, 0.45), vec3(1.12, 1.1, 1.05), cloud), amber);`)
      .replace('#include <roughnessmap_fragment>', `float roughnessFactor = roughness * mix(${rough}, 0.75 + 0.5 * cloud, amber);`)
      .replace('#include <lights_physical_fragment>', `#include <lights_physical_fragment>
        material.clearcoat *= amber * amber;`)
      .replace('#include <emissivemap_fragment>', `float edge = 1.0 - abs(dot(normal, normalize(vViewPosition)));
        vec3 glow = mix(${light}, vec3(0.0, 0.36, 1.0), vHue.y) * vState.x;
        totalEmissiveRadiance += ${shine};
${kind === 'wall' ? `
        // only on a wall's outside, and the deeper the more
        float down = smoothstep(0.46, -0.45, vIn.z);
        totalEmissiveRadiance += deep(vIn.xy) * down * down * smoothstep(0.42, 0.38, vBaked.y) * step(vAt.z, 0.4);` : ''}
        for (int i = 0; i < ${LAMPS}; i++) {
          vec3 way = lampAt[i].xyz - vIn; float far = length(way);
          float lit = max(0.0, dot(normalize(vUp), way / far) * 0.75 + 0.25) / (0.35 + far * far * lampAt[i].w);
          totalEmissiveRadiance += lampLight[i] * lit * (diffuseColor.rgb + 0.03) * mix(0.35, 1.0, vBaked.x);
        }`)
      .replace('#include <aomap_fragment>', `reflectedLight.indirectDiffuse *= vBaked.x;
        reflectedLight.indirectSpecular *= mix(vBaked.x, 1.0, 0.25 * amber);
        reflectedLight.directDiffuse *= mix(vBaked.x, 1.0, 0.5);
        reflectedLight.directSpecular = min(reflectedLight.directSpecular, vec3(0.25));
        reflectedLight.indirectSpecular = min(reflectedLight.indirectSpecular, vec3(0.2));
        clearcoatSpecularIndirect = min(clearcoatSpecularIndirect, vec3(0.3));
        clearcoatSpecularDirect = min(clearcoatSpecularDirect, vec3(0.5));${kind === 'honey' ? `
        // a lamp seen in the honey has the honey's colour, and does not wipe it out
        vec3 gold = mix(vec3(1.0), vec3(1.0, 0.6, 0.2), amber);
        reflectedLight.directSpecular *= gold; reflectedLight.indirectSpecular *= gold;
        clearcoatSpecularIndirect *= gold; clearcoatSpecularDirect *= gold;` : ''}`)
      .replace('#include <fog_fragment>', 'gl_FragColor.rgb = mix(gl_FragColor.rgb, night(), max(vHue.z, smoothstep(fogNear, fogFar, vFogDepth)));')
  }
  material.customProgramCacheKey = () => kind // else the three would share the first one's program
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

/** No lamp mirrored so bright in it that it wipes out the colours and signs. */
const dimmed = (fragment) => fragment.replace('#include <aomap_fragment>', 'reflectedLight.directSpecular = min(reflectedLight.directSpecular, vec3(0.1)); clearcoatSpecularDirect = min(clearcoatSpecularDirect, vec3(0.18));')
/** What the bee and the chat are glazed with; where `glass` is 1 it is dark glass instead. */
function glazed(glass = { value: 0 }) {
  const coat = physical('#fff', 0.26, { vertexColors: true, clearcoat: 0.4, clearcoatRoughness: 0.12, envMapIntensity: 0.8 })
  // a little light of its own, so that it keeps its colours in the dark
  coat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, seams, { glass })
    shader.fragmentShader = `uniform vec2 seam; uniform float glass;
      ${dimmed(shader.fragmentShader)}`.replace('clearcoatSpecularDirect =', `// under a strong light it stays blue
        reflectedLight.directDiffuse = min(reflectedLight.directDiffuse, diffuseColor.rgb * 0.62);
        reflectedLight.indirectSpecular = min(reflectedLight.indirectSpecular, vec3(0.06 + glass)); clearcoatSpecularIndirect = min(clearcoatSpecularIndirect, vec3(0.1 + glass)); clearcoatSpecularDirect =`).replace('#include <emissivemap_fragment>', `diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.003, 0.006, 0.0212), glass);
        totalEmissiveRadiance += vColor.rgb * 0.14 * (1.0 - glass);
        // the light between the cells, on what faces down: of the glass only its lower edge
        float below = seam.x * pow(max(0.0, -normal.y), 2.0), warm = 0.45 * below * (1.0 - glass);
        diffuseColor.rgb *= 1.0 - warm;
        totalEmissiveRadiance = mix(totalEmissiveRadiance, vec3(0.75, 0.3, 0.02), warm) + vec3(0.15, 0.06, 0.004) * below * below * glass;`)
  }
  return coat
}

function makeBee() {
  const bee = new T.Group()
  const coat = glazed()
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
ink.onBeforeCompile = (shader) => { shader.fragmentShader = dimmed(shader.fragmentShader) }
const light = new T.MeshBasicMaterial({ color: color('#c4efff') })
const honeyLight = new T.MeshBasicMaterial({ color: color('#ffbe45') })
const brass = new T.MeshStandardMaterial({ color: '#ffbe45', metalness: 1, roughness: 0.4, envMapIntensity: 0.6 })

function stroke(a, b, width, material) {
  const m = new T.Mesh(new T.CapsuleGeometry(width, hypot(b[0] - a[0], b[1] - a[1]), 5, 10), material)
  m.position.set((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0)
  m.rotation.z = Math.atan2(b[1] - a[1], b[0] - a[0]) - PI / 2
  return m
}

const MESSAGE = 'Add a dark mode, and test it.' // the label in "Say it as you would to a colleague." begins with it
/** The message on the bar, from its left end on; `write` puts so many of its letters there, and the cursor where `lit`. */
function makeWords() {
  const paper = document.createElement('canvas')
  ;[paper.width, paper.height] = [1600, 160]
  const pen = paper.getContext('2d')
  const map = new T.CanvasTexture(paper)
  map.colorSpace = 'srgb'
  map.anisotropy = 16
  const mesh = new T.Mesh(new T.PlaneGeometry(1.925, 0.1925).translate(0.9625, 0, 0), new T.MeshBasicMaterial({ map, transparent: true, depthWrite: false }))
  const font = '500 96px "Instrument Sans"'
  let was
  document.fonts.load(font, MESSAGE).then(() => (was = ''))
  const write = (count, lit) => {
    if (was === (was = `${count} ${lit}`)) return
    const said = MESSAGE.slice(0, count)
    pen.clearRect(0, 0, 1600, 160)
    pen.font = font
    pen.fillStyle = '#d6def0'
    pen.fillText(said, 12, 114)
    pen.fillStyle = '#ffb52e'
    if (lit) pen.fillRect(20 + pen.measureText(said).width, 22, 8, 116)
    map.needsUpdate = true
  }
  return { mesh, write }
}

/** The chat: a speech bubble in glazed blue on a brass back, three lights in it. On the first screen it is a bar of dark
 *  glass yet, the message on it and Send at its end; `become` takes it from the one (0) to the other (1). */
function makeChat() {
  const chat = new T.Group()
  const glaze = glazed()
  const glass = { value: 0 }
  const body = glazed(glass)
  body.transparent = true
  const words = makeWords()
  const send = new T.Group()
  send.add(new T.Mesh(slab(hexagon(0.115, 0.02), 0.021, 0.014, 0.02, 8), physical('#ffa516', 0.35, { clearcoat: 0.5, emissive: '#ff8a00', emissiveIntensity: 0.22 })))
  send.children[0].rotation.z = PI / 6
  for (const [a, b] of [[[0, -0.056], [0, 0.056]], [[-0.048, 0.011], [0, 0.059]], [[0.048, 0.011], [0, 0.059]]]) {
    const line = stroke(a, b, 0.0106, new T.MeshBasicMaterial({ color: color('#1a1206') }))
    line.position.z = 0.0245
    send.add(line)
  }
  const tail = [[-0.36, -0.36], [-0.4, -0.66], [-0.04, -0.36]]
  const metal = brass.clone()
  const lit = honeyLight.clone()
  const long = 1.05 // half the bar, without its round ends
  const [back, front, ...tails] = [
    [box(0.48, 0.26), 0.05, 0.2, -0.09, metal, [0.02, 0.01, 0.15]], // (as a bar the brass is inside the glass)
    [box(0.48, 0.26), 0.12, 0.15, 0.02, body, [0.0525, 0.042, 0.161]],
    [tail, 0.05, 0.07, -0.09, metal],
    [tail, 0.12, 0.02, 0.02, glaze],
  ].map(([core, half, round, z, material, bar]) => {
    const solid = shaded(slab(core, half, 0.045, round, 8), bar ? '#0b46d2' : '#0a3fc8', bar ? '#2f8dff' : '#0b46d2')
    if (bar) {
      const { position, normal } = slab(box(long, 0.0005), ...bar, 8).attributes
      solid.morphAttributes = { position: [position], normal: [normal] }
    }
    const piece = new T.Mesh(solid, material)
    piece.position.z = z
    chat.add(piece)
    return piece
  })
  const dots = [-1, 0, 1].map((k) => new T.Mesh(new T.SphereGeometry(0.075, 28, 18), lit))
  chat.add(...dots, words.mesh, send)
  // drawn after the dark behind the headline, which would lie over a part of it
  chat.traverse((one) => {
    if (!one.isMesh) return
    one.renderOrder = one === words.mesh ? 11 : 10
    one.material.transparent = true
  })

  /** `beat` is how far each dot is swollen, `pressed` how far Send is down. */
  function become(k, beat, pressed) {
    glass.value = chat.userData.bar = 1 - k
    front.morphTargetInfluences[0] = back.morphTargetInfluences[0] = 1 - k
    Object.assign(body, { roughness: mix(0.12, 0.26, k), clearcoat: mix(1, 0.4, k), clearcoatRoughness: mix(0.04, 0.12, k), envMapIntensity: mix(0.7, 0.8, k), opacity: mix(0.93, 1, clamp(k / 0.3)) })
    back.visible = k >= 0.3 // not while one still sees through the glass: it would be red
    back.position.z = mix(0.02, -0.09, k)
    // the tail grows out of the body
    const grown = rise(k, 0.5, 1)
    for (const one of tails) {
      one.visible = grown > 0
      one.scale.setScalar(max(1e-3, grown))
      one.position.set(-0.22 * (1 - grown), -0.1 * (1 - grown), one.position.z)
    }
    words.mesh.material.opacity = 1 - rise(k, 0, 0.3)
    words.mesh.visible = k < 0.3
    words.mesh.position.set(-long - 0.014, 0, 0.08)
    // Send becomes the last of the three lights and draws the others after it
    send.position.set(mix(long - 0.03, 0.27, k), mix(-0.01, 0.01, k), mix(0.078, 0.14, k) - 0.02 * pressed)
    send.scale.setScalar(max(1e-3, (1 - rise(k, 0.35, 0.85)) * (1 - 0.07 * pressed)))
    send.visible = k < 0.85
    dots.forEach((dot, i) => {
      dot.position.copy(send.position).setX(send.position.x + (i - 2) * 0.27)
      dot.scale.setScalar(max(1e-3, rise(k, 0.45, i < 2 ? 1 : 0.8) * (1 + beat(i))))
    })
  }
  return { chat, words, become }
}

/** What an agent is at: in its cell inside the hive, and on the far side of its thing once that turns round. */
const SIGNS = {
  prompt: [[[-0.24, 0.16], [-0.07, 0]], [[-0.07, 0], [-0.24, -0.16]], [[0.05, -0.16], [0.26, -0.16]]],
  code: [[[-0.24, 0.16], [0.02, 0.16]], [[0.12, 0.16], [0.26, 0.16]], [[-0.14, 0], [0.2, 0]], [[-0.24, -0.16], [-0.02, -0.16]]],
  check: [[[-0.18, 0], [-0.05, -0.14]], [[-0.05, -0.14], [0.2, 0.15]]],
  lens: [[[0.08, -0.07], [0.2, -0.19]]],
  lines: [[[-0.2, 0.15], [0.2, 0.15]], [[-0.2, 0], [0.2, 0]], [[-0.2, -0.15], [0.06, -0.15]]],
}
function sign(name, material, width) {
  const g = new T.Group()
  for (const [a, b] of SIGNS[name]) g.add(stroke(a, b, width, material))
  if (name === 'lens') {
    const ring = new T.Mesh(new T.TorusGeometry(0.14, width, 12, 40), material)
    ring.position.set(-0.03, 0.05, 0)
    g.add(ring)
  }
  return g
}
/** The same on a thing's far side. */
function behind(name) {
  const g = sign(name, honeyLight, 0.03)
  g.rotation.y = PI
  g.position.z = -0.078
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
  if (work) g.add(behind(work))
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
  if (work) g.add(behind(work))
  return g
}

// ---- The comb's cells, and the shape each of the page's stops gives them ----

const where = ([q, r]) => [Math.sqrt(3) * (q + r / 2), 1.5 * r]
const PIECE = [
  { at: [0, 0], name: 'chat' },
  { at: [-1, 1], name: 'claude' },
  { at: [0, 1], name: 'codex' },
  { at: [1, 0], name: 'copilot' },
  { at: [-1, 0], name: 'agy' },
  { at: [0, -1], name: 'api' },
  { at: [1, -1], name: 'local' },
  // inside the hive the agents sit here, one cell further from the chat
  { at: [2, -1], name: 'coder' },
  { at: [1, 1], name: 'tester' },
  { at: [-1, 2], name: 'reviewer' },
  { at: [-2, 1], name: 'researcher' },
  ...[[2, -2], [1, -2], [-2, 0], [-2, 2], [2, 0], [-3, 2]].map((at) => ({ at })),
]
// The rest of the hive: only seen from within, and left behind
const REST = []
for (let r = -7; r < 8; r++)
  for (let q = -12; q < 13; q++) {
    const [x, y] = where([q, r])
    const ragged = 1 - 0.14 * abs(sin(q * 5.1 + r * 3.7))
    if (hypot(x / 12, y / 9.6) < ragged && !PIECE.some(({ at }) => at[0] === q && at[1] === r)) REST.push({ at: [q, r] })
  }
const CELLS = [...PIECE, ...REST].map((cell, i) => {
  const [x, y] = where(cell.at)
  const chance = (k) => abs(sin((i + 1) * 12.9898 + k * 78.233) * 43758.5453) % 1
  return { ...cell, i, x, y, far: hypot(x, y), chance, inner: i > 0 && i < 7, rest: i >= PIECE.length }
})
const at = Object.fromEntries(CELLS.filter((c) => c.name).map((c) => [c.name, c]))
const CREW = ['claude', 'codex', 'copilot', 'local'] // who gets a branch once the comb is out
const AGENTS = [ // who works inside the hive, and the way there from the chat's cell, in degrees
  { name: 'coder', turn: -30, sign: 'prompt' },
  { name: 'tester', turn: 30, sign: 'check' },
  { name: 'reviewer', turn: 90, sign: 'lens' },
  { name: 'researcher', turn: 150, sign: 'lines' },
]
const works = (c) => AGENTS.some((a) => a.name === c.name)

// A cell's shape: place, turn, size (`fit`), how lit, how full (0 to 1), honey or a bare floor, blue light or amber,
// how far the amber has soaked it, how much wax lid, how far it is `gone` into the night,
// how much of the voice's `wave` it takes; `thing` is what stands over it, `work` that thing turned round
const NONE = { rx: 0, ry: 0, rz: 0, lid: 0, thing: 0, work: 0, fit: 1, honey: 1, blue: 0, soak: 1, gone: 0, wave: 0 }
const bare = (c) => ({
  x: c.x, y: c.y, z: c.i ? 0.32 * (c.chance(1) - 0.75) - 0.008 * c.far : 0,
  fit: 0.92, lit: 0, full: c.i && c.chance(2) > 0.6 ? 0.55 : 0, honey: 0, blue: 0, soak: 0,
})
const awake = (c) => (c.i ? bare(c) : { ...bare(c), z: 0.28, lit: 0.55, full: 0.1, soak: 1 })
const SHAPES = {
  rest: bare,
  message: awake,
  agents: (c) => (works(c) ? { ...bare(c), z: 0.32, lit: 1, full: 0.2, blue: 1 } : awake(c)),
  branch: (c) => (works(c) ? { ...bare(c), z: 0.32, lit: 0.9, full: 0.55, honey: 1 } : awake(c)),
  merge: (c) => (works(c) ? { ...bare(c), z: c.name === 'coder' ? 0.42 : 0.3, lit: 1, full: 0.72, honey: 1, soak: c.name === 'coder' ? 1 : 0.55 } : awake(c)),
  whole: (c) =>
    c.rest
      ? { x: c.x, y: c.y, z: -14, fit: 0.92, lit: 0, full: 0.5, soak: 0.5, gone: 1 }
      : {
          x: c.x, y: c.y, z: c.i ? 0.16 * (c.chance(1) - 0.5) - 0.02 * c.far : 0.05,
          lit: c.i ? (c.inner ? 0.75 : 0.12 + 0.5 * (c.chance(9) > 0.7)) : 0.6, full: c.i ? mix(0.25, 0.8, c.chance(2)) : 0.9, lid: c.i % 5 === 4 || !c.i ? 1 : 0,
        },
  team: (c) =>
    c.inner
      ? { x: c.x * 1.42, y: c.y * 1.42, z: 0.5, rx: -c.y * 0.13, ry: c.x * 0.13, lit: 1, full: 0.7, thing: 1 }
      : { x: c.x * (c.i ? 1.06 : 1), y: c.y * (c.i ? 1.06 : 1), z: c.i ? -1.7 : 0.35, rx: -c.y * 0.05, ry: c.x * 0.05, lit: c.i ? 0.05 : 0.8, full: c.i ? 0.2 : 0.9, lid: c.i ? 0 : 1 },
  apart: (c) => {
    const spot = { claude: [-2.9, 2.25, 0.5], codex: [2.35, 2.7, 0.9], copilot: [3.25, -0.75, 0.3], local: [0.9, -3.1, 0.8] }[c.name]
    if (spot) return { x: spot[0], y: spot[1], z: spot[2], rx: -spot[1] * 0.1, ry: spot[0] * 0.09, lit: 1, full: 0.8, thing: 1, work: 1 }
    const out = c.inner ? 1.95 : 1.52
    return c.i
      ? { x: c.x * out - 0.5, y: c.y * out + 0.25, z: -2.4 - 1.4 * c.chance(3), rx: 0.9 * (c.chance(4) - 0.5), ry: 0.9 * (c.chance(5) - 0.5), rz: 0.8 * (c.chance(6) - 0.5), lit: 0.05, full: 0.25 }
      : { x: -0.35, y: -0.2, z: 0.3, lit: 1, full: 0.9, lid: 1 }
  },
  // at the left what it remembers, closed with wax; at the right what was not let in: dark and empty
  keeps: (c) => ({
    ...SHAPES.whole(c),
    ...(c.name === 'agy' && { x: c.x * 1.12, z: 0.95, ry: -0.14, lit: 1, full: 0.85, lid: 1 }),
    ...(c.name === 'copilot' && { x: c.x * 1.12, z: 0.95, ry: 0.14, lit: 0, full: 0, honey: 0, soak: 0 }),
  }),
  // at the left a voice goes through the comb; at the right the checks it waited for
  speaks: (c) => ({
    ...SHAPES.whole(c), lid: c.i ? 0 : 1, wave: 1,
    ...(c.name === 'agy' && { z: 0.35, lit: 1, full: 0.8 }),
    ...(c.name === 'copilot' && { x: c.x * 1.72, y: c.y - 0.5, z: 1.3, ry: 0.16, lit: 1, full: 0.8, thing: 1, work: 1, wave: 0 }),
  }),
  end: (c) => ({ ...SHAPES.whole(c), ...(!c.rest && { lit: 0.95, lid: c.i ? 0 : 1 }) }),
}
const ORDER = Object.keys(SHAPES)
const OUT = ORDER.indexOf('whole')
// how large the chat is over the middle at each stop; at the last the bee is there
const CHAT = [0.8, 0.8, 0.8, 0.8, 0.8, 1.4, 1.45, 1.45, 0.95, 0.95, 0]
const POSES = CELLS.map((c) => ORDER.map((name) => ({ ...NONE, ...SHAPES[name](c) })))

/** Out of the hive (`u` 0 to 1): honey comes from the middle outwards and soaks what it fills, the cells further off
 *  sink away, the furthest first, and the piece that is left closes up. */
function leave(c, u, s) {
  const [from, to] = [POSES[c.i][OUT - 1], POSES[c.i][OUT]]
  const honey = rise(u, 0.02 + 0.015 * c.far, 0.24 + 0.015 * c.far)
  const soak = rise(u, 0.12 + 0.02 * c.far, 0.5 + 0.02 * c.far)
  // the hive goes down as one, from its edge inwards: each cell stays in its place in the comb and is dark before it is deep
  const start = 0.78 - 0.032 * c.far
  const go = c.rest ? rise(u, start, start + 0.34) : rise(u, 0.5, 0.95)
  for (const k in to) s[k] = mix(from[k], to[k], go)
  // full of light while the honey comes; then a cell that sinks goes out, the others keep their own
  const lit = mix(from.lit, c.i ? 0.55 + 0.45 * c.chance(12) : 0.7, honey)
  s.lit = mix(lit, to.lit, go)
  s.full = mix(mix(from.full, 0.35 + 0.4 * c.chance(2), honey), to.full, go)
  s.honey = max(from.honey, honey)
  s.soak = max(from.soak, soak * (c.rest ? 0.55 : 1))
  s.lid = to.lid * rise(u, 0.72, 0.98)
  s.gone = to.gone * rise(u, start - 0.06, start + 0.13)
}

// How each stop is seen: the point looked at, from how far, the tilt, and how far beside the middle.
// Within the hive that is a camera standing `up` degrees over it, `turn` degrees round; `tall` is how far on an
// upright screen, where the whole crew has to fit in its width
const inside = ([x, y, z], away, turn, up) => ({ x, y, z, away, pitch: ((up - 90) * PI) / 180, yaw: 0, roll: (-turn * PI) / 180, beside: 0.36 })
const afloat = (away, pitch, yaw, roll, beside = 0.46) => ({ x: 0, y: 0, z: 0, away, pitch, yaw, roll, beside })
const VIEWS = [
  { ...inside([0.1, 0.25, 0.4], 7, -20, 37), tall: 10 },
  { ...inside([0, 0.1, 0.3], 8.6, -8, 47), tall: 14 },
  { ...inside([0.1, 0.7, 0], 18.6, 4, 55), beside: 0.42, tall: 42 },
  { ...inside([1.55, -0.75, 0.8], 9.4, 14, 43), beside: 0.42, tall: 19 },
  { ...inside([1.1, -0.3, 0.2], 12, 12, 47), tall: 31 },
  afloat(26, -0.54, -0.3, 0.06, 0),
  afloat(26, -0.4, 0.34, -0.04),
  afloat(33, -0.36, -0.34, 0.03, 0.42),
  { ...afloat(34, -0.4, 0.1, -0.03, 0), y: 0.7 },
  { ...afloat(34, -0.4, -0.1, 0.03, 0), y: 0.7 },
  { ...afloat(33, -0.5, 0.12, 0.02, 0), y: -1.7 },
]
// On the way out it first goes up and back until the hive's edge is in sight, then comes nearer again
const RISE = { x: 0, y: 0.3, z: 0, away: 70, pitch: -0.62, yaw: -0.02, roll: -0.12, beside: 0 }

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
  lamp('#ffb04a', 1.1, [8, 1.4], [2, -7, 3])
  const maker = new T.PMREMGenerator(renderer)
  const { texture } = maker.fromScene(room, 0.02)
  maker.dispose()
  return texture
}

/** A line of light from an agent to the chat, with three steps of the work on it; it is bent in the shader. */
function makeLine(width, size) {
  const [along, round] = [64, 10]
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
  const [a, m, n, b] = [0, 1, 2, 3].map(() => new T.Vector3())
  const uniforms = { a: { value: a }, m: { value: m }, n: { value: n }, b: { value: b }, from: { value: 0 }, to: { value: 0 }, time: { value: 0 } }
  const material = new T.ShaderMaterial({
    uniforms,
    vertexShader: `uniform vec3 a, m, n, b; uniform float from, to; varying float u;
      void main() {
        u = mix(from, to, position.x);
        float v = 1.0 - u;
        vec3 p = v * v * v * a + 3.0 * v * v * u * m + 3.0 * v * u * u * n + u * u * u * b;
        vec3 t = normalize(v * v * (m - a) + 2.0 * v * u * (n - m) + u * u * (b - n) + vec3(1e-4));
        vec3 s = normalize(cross(t, vec3(0.31, 0.95, 0.0)));
        p += ${width.toFixed(3)} * (s * cos(position.y) + cross(t, s) * sin(position.y));
        gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
      }`,
    fragmentShader: `uniform float time; varying float u;
      void main() {
        float run = pow(0.5 + 0.5 * cos((u - time * 0.22) * 6.2832), 24.0);
        gl_FragColor = vec4(mix(vec3(0.003, 0.3, 1.0), vec3(0.06, 0.55, 1.0), run) * ${CALM.toFixed(2)}, 1.0);
      }`,
  })
  const mesh = new T.Mesh(g, material)
  mesh.frustumCulled = false
  const shape = slab(hexagon(size, size / 4), size / 2, size / 4, size / 4)
  const amber = physical('#ffa516', 0.3, { clearcoat: 0.6, emissive: '#ff7a00', emissiveIntensity: 0.25 })
  amber.onBeforeCompile = (shader) => { shader.fragmentShader = dimmed(shader.fragmentShader) }
  const beads = [0, 1, 2].map(() => new T.Mesh(shape, amber))
  const joints = [0, 1].map(() => new T.Mesh(new T.SphereGeometry(width * 1.9, 20, 14), brass))
  const spot = (u, out) => {
    const v = 1 - u
    return out.set(0, 0, 0).addScaledVector(a, v * v * v).addScaledVector(m, 3 * v * v * u).addScaledVector(n, 3 * v * u * u).addScaledVector(b, u * u * u)
  }
  const [here, last, far] = [new T.Vector3(), new T.Vector3(), new Float32Array(33)]
  /** How long it is; `at` then finds the place that far along it. */
  function measure() {
    last.copy(a)
    for (let i = 1; i <= 32; i++) {
      far[i] = far[i - 1] + spot(i / 32, here).distanceTo(last)
      last.copy(here)
    }
    return far[32]
  }
  function at(way, out) {
    let i = 1
    while (i < 32 && far[i] < way) i++
    return spot((i - 1 + clamp((way - far[i - 1]) / (far[i] - far[i - 1]))) / 32, out)
  }
  return { mesh, uniforms, beads, joints, spot, measure, at, width, all: [mesh, ...joints, ...beads] }
}

/** A line of light in the seams, through these points, its corners round; `show` says which part of it (0 to 1).
 *  A `ring` ends where it begins, and its parts count from its first corner, both ways at once. */
function makeRay(points, { width = 0.045, bend = 0.15, hex = '#0a8cff', ring = false } = {}) {
  const path = new T.CurvePath()
  let last = points[0]
  points.slice(1).forEach((here, k) => {
    const next = points[k + 2]
    if (!next) return path.add(new T.LineCurve3(last, here))
    const before = here.clone().lerp(last, min(0.5, bend / here.distanceTo(last)))
    const after = here.clone().lerp(next, min(0.5, bend / here.distanceTo(next)))
    path.add(new T.LineCurve3(last, before))
    path.add(new T.QuadraticBezierCurve3(before, here, after))
    last = after
  })
  const long = path.getLength()
  const size = ring ? long / 2 : long
  const uniforms = { hue: { value: color(hex) }, bright: { value: CALM }, thin: { value: 0 }, from: { value: 0 }, to: { value: 0 }, pulse: { value: 0 }, size: { value: size }, before: { value: 0 }, time: { value: 0 } }
  const tube = new T.TubeGeometry(path, Math.ceil(long * 24), width, 10, ring)
  // the line, and close round it a soft light of the same colour
  const [mesh, halo] = [false, true].map((soft) => new T.Mesh(
    tube,
    new T.ShaderMaterial({
      uniforms,
      ...(soft && { transparent: true, depthWrite: false, blending: T.AdditiveBlending }),
      vertexShader: `uniform float thin; varying float u, face; void main() { u = uv.x; face = abs(normalize(normalMatrix * normal).z); gl_Position = projectionMatrix * modelViewMatrix * vec4(position + normal * (${soft ? '0.065 - 2.0 * thin' : '-thin'}), 1.0); }`,
      fragmentShader: `uniform vec3 hue; uniform float bright, from, to, pulse, size, before, time; varying float u, face;
        void main() {
          float far = ${ring ? 'abs(fract(u - 1.0 / 12.0 + 0.5) - 0.5) * 2.0' : 'u'};
          if (far < from || far > to + 0.0005 || to - from < 0.0005) discard;
          float head = exp(-(to - far) * size * 2.2) * step(to, 0.999), run = fract((far * size + before) / 3.2 - time * 0.42);
          float wave = pulse * exp(-pow((run - 0.5) * 7.0, 2.0));
          // its own colour all through, a little darker at the sides
          gl_FragColor = vec4(hue * bright * min(1.0, 0.5 + 0.4 * face + 0.25 * head + 0.2 * wave), ${soft ? '0.45 * pow(clamp(face, 0.0, 1.0), 3.0)' : '1.0'});
        }`,
    }),
  ))
  mesh.add(halo)
  mesh.frustumCulled = halo.frustumCulled = false
  const show = (from, to) => {
    uniforms.from.value = from
    uniforms.to.value = to
    mesh.visible = to - from > 0.02
  }
  return { mesh, uniforms, size, show }
}

const SEAM = 0.3 // how high in the seam the light runs
const corner = ({ x, y }, degrees) => new T.Vector3(x + cos((degrees * PI) / 180), y + sin((degrees * PI) / 180), SEAM)
/** Light round a cell, from its corner at `degrees` both ways until it has closed; with a `start` it comes from there first. */
function makeRing(cell, degrees, look, start) {
  const mid = corner(cell, degrees).lerp(corner(cell, degrees - 60), 0.5)
  const ring = makeRay([mid, ...[0, 1, 2, 3, 4, 5].map((k) => corner(cell, degrees + 60 * k)), mid], { ...look, ring: true })
  if (!start) return { ...ring, meshes: [ring.mesh] }
  // from one ring's round corner to that of the other, a little lower: its ends are under the rings
  const end = corner(cell, degrees)
  const line = makeRay([start.clone().lerp(end, -0.02), end.clone().lerp(start, -0.02)], look)
  line.mesh.position.z = -0.024
  const { hue, bright, thin, pulse, time } = line.uniforms
  Object.assign(ring.uniforms, { hue, bright, thin, pulse, time, before: { value: line.size } })
  const all = line.size + ring.size
  const show = (from, to) => {
    line.show(clamp((from * all) / line.size), clamp((to * all) / line.size))
    ring.show(clamp((from * all - line.size) / ring.size), clamp((to * all - line.size) / ring.size))
  }
  return { meshes: [line.mesh, ring.mesh], uniforms: line.uniforms, show }
}

/** The light and the work inside the hive: the message coming in, its way to the agents and back. */
function makeWork(object) {
  const step = Math.sqrt(3) / 2
  const message = makeRay(Array.from({ length: 15 }, (_, k) => new T.Vector3(-step * (15 - k), k % 2 ? -1 : -0.5, SEAM)), { hex: '#2aa2ff' })
  const halo = makeRing(at.chat, 210, { hex: '#2aa2ff' })
  object.add(message.mesh, ...halo.meshes)
  const agents = AGENTS.map(({ name, turn, sign: which }) => {
    const cell = at[name]
    const [out, back] = [{}, { width: 0.052, hex: '#ff8f0c' }].map((look) => makeRing(cell, turn + 180, look, corner(at.chat, turn)))
    const mark = sign(which, ink, 0.042)
    object.add(mark, ...out.meshes, ...back.meshes)
    return { name, cell, mark, out, back }
  })
  const [blue, honey, pale, some] = ['#1590ff', '#ff8a10', '#2aa2ff', '#fff'].map(color)

  function update(t, time, now) {
    const gone = 1 - rise(t, OUT - 0.72, OUT - 0.4)
    const woken = rise(t, 0.45, 0.98)
    message.show(rise(t, 0.5, 1.02) * 0.999, rise(t, 0.02, 0.62))
    halo.show(0, woken * gone)
    halo.uniforms.hue.value.copy(pale).lerp(honey, rise(t, 3.6, 3.92))
    const lamp = (k, s, up, light, much, reach) => {
      lamps.lampAt.value[k].set(s.x, s.y, s.z + up, 1 / reach)
      lamps.lampLight.value[k].copy(light).multiplyScalar(much * CALM * gone)
    }
    lamp(0, now[0], -0.1, some.copy(pale).lerp(honey, rise(t, 3.6, 3.92)), woken * 0.6, 1.4)
    agents.forEach(({ name, cell, mark, out, back }, k) => {
      const s = now[cell.i]
      const coder = name === 'coder'
      const opened = rise(t, 1.35 + 0.06 * k, 1.75 + 0.06 * k)
      const done = coder ? rise(t, 2.2, 3) : rise(t, 2.3 + 0.1 * k, 2.95 + 0.02 * k)
      // the others are taken in while the coder's work still waits for a yes
      const merged = coder ? rise(t, 4.04, 4.24) : rise(t, 3.35 + 0.08 * k, 3.85 + 0.05 * k)
      out.show(0, rise(t, 1 + 0.06 * k, 1.55 + 0.06 * k) * (merged < 0.995))
      out.uniforms.pulse.value = rise(t, 1.6, 2) * (1 - done)
      // the branch is what shines while it is told of
      out.uniforms.bright.value = CALM * mix(1, 0.6, rise(t, 2.1, 2.6))
      out.uniforms.thin.value = 0.028 * rise(t, 2.1, 2.6)
      out.uniforms.time.value = time
      back.show(1 - merged, gone)
      // blue goes down before the honey comes up: never the grey between them
      const dip = 1 - 0.85 * sin(PI * done)
      if (t < OUT - 1) {
        s.blue = done < 0.5 ? s.blue && 1 : 0
        s.honey = done < 0.5 ? 0 : 1
        s.lit = opened * dip * (1 - 0.18 * (1 - done) * (0.5 + 0.5 * sin(time * 2.1 + k * 1.7)))
        s.full = mix(0.2 + 0.02 * opened * sin(time * 2.1 + k * 1.7), 0.72, done)
      }
      lamp(k + 1, s, 0.5, done < 0.5 ? blue : honey, s.lit * mix(0.7, 0.4, done), 1.1)
      const shown = rise(t, 1.5 + 0.06 * k, 1.8 + 0.06 * k)
      const sunk = rise(t, 4.04, 4.32) // it goes down in the honey
      mark.visible = shown > 0.002 && sunk < 1
      mark.position.set(s.x, s.y, s.z + mix(FLOOR + 0.06, TOP - 0.16, s.full) + mix(0.6, 0.08, done) - 0.45 * sunk)
      mark.scale.setScalar(max(1e-3, mix(2.15, 1.7, done) * shown))
      mark.rotation.z = 0.5 * (1 - shown)
    })
  }
  return { update, coder: agents[0].mark }
}

/** A shader over the whole screen: the night behind the comb, or the dark in front of it where words stand. */
function cover(fragmentShader, uniforms, renderOrder) {
  const vertexShader = 'varying vec2 p; void main() { p = position.xy; gl_Position = vec4(position.xy, 1.0, 1.0); }'
  const material = new T.ShaderMaterial({ vertexShader, fragmentShader: `varying vec2 p; ${NIGHT} ${fragmentShader}`, uniforms: { ...night, ...uniforms }, depthTest: false, depthWrite: false, transparent: renderOrder > 0 })
  const mesh = new T.Mesh(new T.PlaneGeometry(2, 2), material)
  mesh.frustumCulled = false
  mesh.renderOrder = renderOrder
  return mesh
}

function start(canvas) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance' })
  renderer.toneMapping = T.NeutralToneMapping
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = T.PCFShadowMap
  const scene = new T.Scene()
  scene.environment = surroundings(renderer)
  scene.environmentIntensity = 0.5
  scene.fog = new T.Fog('#000', 25, 36) // (its colour is the night's own)
  const camera = new T.PerspectiveCamera(24, 1, 0.5, 110)

  // the night, with a little noise against bands
  scene.add(cover(`void main() {
      float noise = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
      gl_FragColor = vec4(night() + (noise - 0.5) * 0.0016, 1.0);
    }`, {}, -1))
  // Where words stand the picture is dark: two boxes, for the words that go and those that come
  const boxes = { value: [new T.Vector4(), new T.Vector4()] }
  const much = { value: new T.Vector2(1, 1) }
  scene.add(cover(`uniform vec4 boxes[2]; uniform vec2 much;
    float over(vec4 box) {
      vec2 d = max(abs(p - box.xy) - box.zw, 0.0) * vec2(aspect, 1.0);
      float f = 1.0 - smoothstep(0.0, 0.95, length(d));
      return f * f * step(0.001, box.z);
    }
    void main() { gl_FragColor = vec4(night(), 0.95 * max(over(boxes[0]) * much.x, over(boxes[1]) * much.y)); }`, { boxes, much }, 9))

  const sun = new T.DirectionalLight('#fff', 1)
  sun.position.set(-3.5, 14, 9)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  sun.shadow.radius = 2
  sun.shadow.normalBias = 0.03
  sun.shadow.bias = -0.0004
  Object.assign(sun.shadow.camera, { near: 1, far: 42 })
  const cold = new T.DirectionalLight('#fff', 1)
  cold.position.set(10, 3, -5)
  scene.add(sun, cold, new T.HemisphereLight('#8fb4ff', '#3a1c00', 0.25))
  const [moon, day, ice, sky] = ['#e2eaff', '#fff0dc', '#7ba4ff', '#8fb8ff'].map(color)

  const object = new T.Group()
  scene.add(object)
  // what lies under the hive, seen only where the cells leave a gap
  const under = new T.Mesh(new T.PlaneGeometry(18, 16), new T.ShaderMaterial({
    uniforms: seams,
    vertexShader: 'varying vec2 at; void main() { at = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `varying vec2 at; ${SOFT} ${DEEP} void main() { gl_FragColor = vec4(vec3(0.002, 0.004, 0.011) + deep(at), 1.0); }`,
  }))
  under.position.z = -0.95
  object.add(under)
  const n = CELLS.length
  const state = new T.InstancedBufferAttribute(new Float32Array(n * 4), 4)
  const hue = new T.InstancedBufferAttribute(new Float32Array(n * 3), 3)
  const many = (geometry, material) => {
    geometry.setAttribute('state', state)
    geometry.setAttribute('hue', hue)
    const m = new T.InstancedMesh(geometry, material, n)
    m.frustumCulled = false
    object.add(m)
    return m
  }
  const walls = many(wall(), comb(physical('#e6a23a', 0.42, { clearcoat: 0.3, clearcoatRoughness: 0.3 }), 'wall'))
  const honey = many(pool(false), comb(physical('#e07a04', 0.14, { clearcoat: 1, clearcoatRoughness: 0.03 }), 'honey'))
  const lids = many(pool(true), comb(physical('#f1cd8e', 0.5, { clearcoat: 0.25, clearcoatRoughness: 0.35 }), 'lid'))
  const cells = [walls, honey, lids]

  const { bee, wings } = makeBee()
  const things = { claude: terminal('lens'), codex: terminal('code'), copilot: terminal('check'), agy: terminal(), api: key(), local: chip('lines') }
  const { chat, words, become } = makeChat()
  object.add(bee, chat, ...Object.values(things))
  const branch = makeLine(0.02, 0.075)
  const threads = CREW.map(() => makeLine(0.03, 0.08))
  const work = makeWork(object)
  for (const { all } of [branch, ...threads]) object.add(...all)
  object.traverse((o) => { if (o.isMesh) o.castShadow = o.receiveShadow = !o.material.isShaderMaterial })

  const target = new T.WebGLRenderTarget(4, 4, { type: T.HalfFloatType, samples: 4 })
  const composer = new T.EffectComposer(renderer, target)
  const bloom = new T.UnrealBloomPass(new T.Vector2(4, 4), 0.16, 0.7, 0.8)
  composer.addPass(new T.RenderPass(scene, camera))
  composer.addPass(bloom)
  composer.addPass(new T.OutputPass())

  // ---- Where the page is ----
  const parts = [...document.querySelectorAll('[data-shape]')].map((el) => ({
    el, stop: ORDER.indexOf(el.dataset.shape), block: !el.dataset.shape, side: { left: -1, middle: 0 }[el.dataset.side] ?? 1, reach: +el.dataset.reach || 0, tags: [...el.querySelectorAll('[data-at]')],
  }))
  let [width, height, upright, ratio, top] = [0, 0, false, 0, scrollY]
  let [quality, held, rests] = [1, 1, false]
  function measure() {
    width = canvas.clientWidth
    height = canvas.clientHeight
    upright = width < 820 || width < height
    for (const part of parts) {
      const box = part.el.getBoundingClientRect()
      part.from = box.top + scrollY
      part.to = part.from + max(0, box.height - height)
      part.text = part.el.querySelector('.words')
      for (const tag of part.tags) [tag.half, tag.tall] = [tag.offsetWidth / 2 + 8, tag.offsetHeight / 2]
      // the words' own place on the screen while they stand still, where the comb can come behind them
      const words = part.el.querySelector('.words:not(.pair)')
      if (!words) continue
      const [home, all] = [words.getBoundingClientRect(), [...words.children].map((one) => one.getBoundingClientRect())]
      part.wait = parseFloat(getComputedStyle(words).marginTop)
      part.words = { left: min(...all.map((b) => b.left)), right: max(...all.map((b) => b.right)), top: min(...all.map((b) => b.top)) - home.top, bottom: max(...all.map((b) => b.bottom)) - home.top }
    }
    resize()
  }
  function resize() {
    rests = false
    ratio = min(devicePixelRatio, 2) * quality
    composer.setPixelRatio(ratio)
    renderer.setPixelRatio(ratio)
    renderer.setSize(width, height, false)
    composer.setSize(width, height)
    night.aspect.value = width / height
    night.screen.value.set(canvas.width, canvas.height)
    camera.aspect = width / height
  }

  const pointer = { x: 0, y: 0, sx: 0, sy: 0 }
  addEventListener('pointermove', (e) => {
    if (e.pointerType === 'mouse') Object.assign(pointer, { x: e.clientX / width - 0.5, y: e.clientY / height - 0.5 })
  })

  const now = CELLS.map(() => ({ ...NONE }))
  const view = { ...RISE }
  const way = new T.Vector3()
  const [m4, v, q, e, one, w] = [new T.Matrix4(), new T.Vector3(), new T.Quaternion(), new T.Euler(), new T.Vector3(), new T.Vector3()]

  /** The section before and after the page's place, how far the glide between them is, and the change; `lift` is how
   *  far the comb has gone up or down out of sight, in half screens, where a section has none. */
  function place(y) {
    let i = 0
    while (i < parts.length - 1 && y > parts[i].to) i++
    const [a, b] = [parts[max(0, i - 1)], parts[i]]
    if (!i) return { a: b, b, glide: 1, change: 1 }
    const way = b.from - a.to
    const stay = b.to - b.from
    if (b.block) return { a, b: a, glide: 1, change: 1, lift: 2 * clamp((y - a.to) / way) }
    if (a.block) return { a: b, b, glide: 1, change: 1, lift: 2 * clamp((y - a.to) / way) - 2 }
    if (b.reach) {
      const f = clamp((y - a.to) / (way + b.reach * stay))
      return { a, b, glide: f, change: f }
    }
    // the change starts when the comb is half way over, and ends a little after the words stand still
    return { a, b, glide: ease((y - a.to) / way), change: clamp((y - a.to - way * 0.42) / (way * 0.58 + stay * 0.42)) }
  }

  /** The cells, between two stops' shapes. */
  function shape(t, time, { a, b, change }) {
    const count = t < OUT ? n : PIECE.length
    for (const m of cells) m.count = count
    for (let i = 0; i < count; i++) {
      const c = CELLS[i]
      const s = now[i]
      if (a.stop === OUT - 1 && b.stop === OUT) leave(c, change, s)
      else {
        const [from, to] = [POSES[i][a.stop], POSES[i][b.stop]]
        // the chat's cell waits for the message; further on the outer cells move a little after the inner ones
        const first = b.stop === 1 && a !== b
        const late = first ? 0.45 : 0.3 * min(1, c.far / 5.2) * (0.6 + 0.4 * c.chance(7))
        const f = ease((change - late) / (first ? 0.55 : 0.7))
        for (const k in to) s[k] = mix(from[k], to[k], f)
      }
      const breath = sin(time * 0.9 + c.chance(8) * 6.3)
      s.z += 0.03 * breath
      if (s.wave) {
        const way = hypot(c.x - at.agy.x, c.y - at.agy.y)
        const swing = s.wave * exp(-0.16 * way) * sin(way * 1.5 - time * 2.6)
        s.z += 0.24 * swing
        s.lit += 0.3 * max(0, swing)
      }
      s.lit *= 1 + 0.12 * breath
    }
  }
  function draw(time) {
    for (let i = 0; i < walls.count; i++) {
      const c = CELLS[i]
      const s = now[i]
      const level = mix(FLOOR + 0.06, TOP - 0.16, s.full)
      state.setXYZW(i, s.lit, level, i * 3.7, s.soak)
      hue.setXYZ(i, s.honey, s.blue, s.gone)
      m4.compose(v.set(s.x, s.y, s.z), q.setFromEuler(e.set(s.rx, s.ry, s.rz)), one.setScalar(s.fit))
      walls.setMatrixAt(i, m4)
      w.set(0, 0, level * s.fit).applyQuaternion(q).add(v)
      honey.setMatrixAt(i, m4.compose(w, q, one))
      // the wax lid comes up through the honey
      w.set(0, 0, mix(level - 0.16, TOP - 0.1, ease(s.lid))).applyQuaternion(q).add(v)
      lids.setMatrixAt(i, m4.compose(w, q, one.setScalar(s.lid > 0.001 ? s.fit : 1e-4)))
      const thing = things[c.name]
      if (!thing) continue
      const up = ease(s.thing)
      thing.visible = up > 0.002
      w.set(0, 0, mix(-0.1, 1.02, up) + 0.04 * sin(time * 1.3 + i)).applyQuaternion(q).add(v)
      thing.position.copy(w)
      thing.scale.setScalar(max(1e-3, up) * 1.42)
      thing.rotation.set(s.rx + 0.05 * sin(time + i), s.ry + (1 - up) * -2.6 + PI * ease(s.work) + 0.09 * sin(time * 0.8 + i * 2), 0)
    }
    state.needsUpdate = hue.needsUpdate = true
    for (const m of cells) m.instanceMatrix.needsUpdate = true
  }

  /** Where the edge of a thing with round corners faces `to`, in the thing's own plane: the place, and in `way` the
   *  direction out of it. A `form` is the corners' box, their radius and how high in the thing the edge is. */
  function edge({ position, quaternion, scale }, [w, h, r, z], to, out) {
    way.copy(to).sub(position).applyQuaternion(q.copy(quaternion).invert()).setZ(0).normalize()
    let [inner, outer] = [0, 1.2]
    for (let k = 0; k < 14; k++) {
      const half = (inner + outer) / 2
      if (hypot(max(0, abs(way.x) * half - w), max(0, abs(way.y) * half - h)) < r) inner = half
      else outer = half
    }
    out.copy(way).multiplyScalar(inner).setZ(z).multiplyScalar(scale.x).applyQuaternion(quaternion).add(position)
    way.applyQuaternion(quaternion)
  }
  const BUBBLE = [0.48, 0.26, 0.24, -0.09]
  const PLATE = [0.36, 0.25, 0.1, 0]
  const CHIP = [0.3, 0.3, 0.06, 0]
  /** An agent's line, once its first end and the way out of it are set: to the bubble's brass edge. It is drawn from
   *  the agent to the chat (`grown`), and in the end goes into the chat (`taken`). Its steps come the same way and
   *  stand where `stands` says for the line's length, the first the furthest. */
  function tie(line, time, grown, taken, stands) {
    const { uniforms: u, beads, joints } = line
    const [a, m, n, b] = [u.a.value, u.m.value, u.n.value, u.b.value]
    u.from.value = taken
    u.to.value = grown
    u.time.value = time
    joints[0].position.copy(b)
    joints[0].scale.setScalar(max(1e-3, rise(grown, 0.85, 1) * (1 - taken)))
    joints[1].position.copy(a)
    joints[1].scale.setScalar(max(1e-3, rise(grown, 0, 0.15) * (1 - taken)))
    const size = line.measure()
    const places = stands(size)
    beads.forEach((bead, j) => {
      bead.visible &&= j < places.length
      bead.scale.setScalar(max(1e-3, rise(grown, 0.05, 0.3) * (1 - rise(taken, 0.5, 0.95))))
      line.at(mix(min(places[j] ?? 0, grown * size), size, taken), bead.position)
      bead.rotation.set(0.4, 0.3 * sin(time + j), 0)
    })
  }
  const inSight = (line, grown, taken) => {
    for (const one of line.all) one.visible = grown > 0.002 && taken < 0.998
    return line.mesh.visible
  }
  function branches(t, time) {
    const [drawn, taken] = [ease((t - 2.1) / 0.75), rise(t, 4, 4.22)]
    if (inSight(branch, drawn, taken)) {
      // from the end of the terminal's stroke, up over the rim
      const { a, m, n, b } = branch.uniforms
      const { coder } = work
      a.value.set(-0.24, 0.16, 0).multiplyScalar(coder.scale.x).add(coder.position)
      edge(chat, BUBBLE, a.value, b.value)
      n.value.copy(b.value).addScaledVector(way, 0.35 * a.value.distanceTo(b.value))
      m.value.copy(a.value).lerp(b.value, 0.1)
      m.value.z += 0.81
      tie(branch, time, drawn, taken, (size) => [size - 0.25, size / 2 + 0.185, 0.62])
      branch.joints[1].visible = false
    }
    CREW.forEach((name, k) => {
      const thing = things[name]
      // drawn once the thing has turned its symbol to the front, and gone before it turns away
      const grown = rise(now[at[name].i].work, 0.8, 1)
      if (!inSight(threads[k], grown, 0)) return
      const { a, m, n, b } = threads[k].uniforms
      edge(thing, name === 'local' ? CHIP : PLATE, chat.position, a.value)
      m.value.copy(way)
      edge(chat, BUBBLE, thing.position, b.value)
      const far = a.value.distanceTo(b.value)
      m.value.multiplyScalar(0.35 * far).add(a.value)
      n.value.copy(b.value).addScaledVector(way, 0.35 * far)
      m.value.z += 0.12 * far
      n.value.z += 0.12 * far
      // the way to the checks is short: one step
      tie(threads[k], time + k * 1.3, grown, 0, (size) => (t > OUT + 3 ? [0.5 * size] : [0.75 * size, 0.5 * size, 0.25 * size]))
    })
  }

  /** Where it is seen from, and the light that goes with that: night inside, warm once it floats. */
  function look(t, time, { a, b, glide, lift = 0 }) {
    const [p, r] = [VIEWS[a.stop], VIEWS[b.stop]]
    const out = a.stop === OUT - 1 && b.stop === OUT
    const g = out ? ease(glide) * 0.7 + clamp(glide) * 0.3 : glide
    const between = (k, x, y) => (out ? (1 - g) ** 2 * x + 2 * g * (1 - g) * (k === 'away' ? Math.log(RISE.away) : RISE[k]) + g * g * y : mix(x, y, g))
    for (const k of ['x', 'y', 'z', 'pitch', 'yaw', 'roll']) view[k] = between(k, p[k], r[k])
    const far = (one) => Math.log((upright && one.tall) || one.away)
    view.away = exp(between('away', far(p), far(r)))
    view.beside = between('beside', a.side * p.beside, b.side * r.beside)
    const free = rise(t, OUT - 0.6, OUT) // 0 in the hive, 1 afloat
    const full = rise(t, OUT - 0.95, OUT - 0.6) // the hive full of honey, and lit by it
    const crossing = a.side * b.side < 0 ? sin(clamp(glide) * PI) : 0
    // smaller while it crosses, so that it passes between the two texts
    const wide = upright ? 0.52 : clamp(width / height / 1.78, 0.55, 1.12)
    // in the hive it stands further back on a narrow screen, for the words' sake
    const away = view.away / mix(upright ? 1 : min(1, width / height / 1.62), wide * (1 - (upright ? 0 : 0.2) * crossing), free)
    const swing = free * crossing * (b.side - a.side) * 0.12
    // it is never quite still: it sways, and goes on a little with every turn of the wheel
    const slip = sin((top / height) * 1.1)
    object.rotation.set(
      view.pitch + 0.03 * mix(0.4, 1, free) * sin(time * 0.5) + pointer.sy * 0.1,
      view.yaw + 0.05 * free * sin(time * 0.35) + swing + pointer.sx * mix(0.07, 0.16, free),
      view.roll + 0.05 * slip + 0.012 * sin(time * 0.23),
    )
    camera.position.z = away
    object.position.set(-view.x, -view.y, -view.z).applyEuler(object.rotation)
    // (upright the first screen stands a little lower: the chat would be under the bar)
    night.halo.value.set(upright ? 0 : view.beside, upright ? mix(0.34, 0.42, rise(t, 0, 1)) : 0.1 * (1 - abs(view.beside) / 0.46) * free)
    night.halo.value.y += lift
    // the lens is shifted, not the comb: the lights and its perspective stay as they are
    camera.setViewOffset(width, height, (-night.halo.value.x * width) / 2, (night.halo.value.y * height) / 2, width, height)

    night.open.value = rise(t, OUT - 0.45, OUT)
    scene.fog.near = away + mix(-1, 1, free)
    scene.fog.far = away + mix(4 + 0.75 * away, 13, free)
    const morning = mix(0.8, 1, rise(t, 0.4, 1))
    sun.color.copy(moon).lerp(day, full)
    sun.intensity = mix(mix(3.6, 1.9, full), 2.5, free) * morning
    cold.color.copy(ice).lerp(sky, free)
    cold.intensity = mix(2.0, 1.7, free) * morning
    scene.environmentIntensity = mix(1.15, 0.5, free) * morning
    const first = b.stop > 1 ? 0 : b.stop ? 1 - rise(glide, 0.1, 0.95) : 1
    seams.seam.value.set(1.7 * first, time)
    bloom.strength = mix(0.08, 0.3, first)
    bloom.radius = mix(0.2, 0.7, first)
    under.visible = seams.seam.value.x > 0
    const reach = clamp(away * 0.62, 5, 14)
    if (abs(reach - sun.shadow.camera.right) > 0.01) {
      Object.assign(sun.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach })
      sun.shadow.camera.updateProjectionMatrix()
    }
  }

  /** How high the middle's object is to float so that no cell can touch it: over whatever of the comb comes near.
   *  `reach` is half its width, `low` how far its lowest point is under its middle. */
  function over(reach, low) {
    let z = -9
    for (let i = 0; i < PIECE.length; i++) {
      const s = now[i]
      const near = hypot(s.x - now[0].x, s.y - now[0].y) - reach - 0.95
      z = max(z, s.z + TOP * s.fit + 0.9 * (abs(sin(s.rx)) + abs(sin(s.ry))) - 1.5 * max(0, near))
    }
    return z + low + 0.13
  }
  let [begun, then] = [0, 0] // when the message began to be written, and the frame before
  /** The first screen's message: written once, then Send goes down; to one who scrolls it is written at once. */
  function writing(time, k) {
    // (time in which nothing was drawn does not count: the page still loading, the tab out of sight)
    begun = k || top > 8 ? -Infinity : begun + max(0, time - then - 0.05)
    then = time
    const s = time - begun - 1
    const after = s - 0.08 * MESSAGE.length
    words.write(clamp(Math.floor(s / 0.08), 0, MESSAGE.length), after < 0 || (after < 1.4 && after % 0.7 < 0.4))
    return sin(PI * clamp((after - 1.5) / 0.5))
  }
  function live(t, time, { a, b, change, glide }) {
    const home = now[0]
    const big = 1.42
    const lean = 0.2
    bee.visible = b.stop === ORDER.length - 1
    bee.scale.setScalar(big)
    bee.rotation.set(lean, home.ry, 0)
    bee.position.set(home.x, home.y - 0.02, over(0.86 * big, big * (0.94 * sin(lean) + 0.2)) + 0.03 + 0.03 * sin(time * 0.9))
    const k = b.stop > 1 ? 1 : b.stop ? rise(glide, 0.06, 0.74) : 0 // from the bar to the bubble
    const size = mix(CHAT[a.stop], CHAT[b.stop], rise(change, 0.5, 0.95)) * mix(upright ? 0.82 : 1, 1, k)
    chat.visible = size > 0.002
    chat.scale.setScalar(max(1e-3, size))
    const called = rise(t, 0, 0.9) // until the message it is turned to the reader, its dots at rest
    chat.rotation.set(mix(0.42, 0.24, rise(t, OUT - 0.55, OUT)) + 0.2 * (1 - called), home.ry + 0.05 * sin(time * 0.7), 0)
    chat.position.set(home.x, home.y + 0.06, over(0.7 * size, size * (0.75 * sin(chat.rotation.x) + 0.17)) + 0.03 + 0.03 * sin(time * 0.9))
    if (k < 1) {
      chat.rotation.x = mix(0.5, chat.rotation.x, k)
      chat.rotation.y = home.ry + mix(0.02, 0.05, k) * sin(time * 0.7)
      chat.rotation.z = (upright ? -0.19 : -0.215) * (1 - k)
      chat.position.lerp(v.set(home.x + (upright ? 0 : 0.3), home.y - 0.1, over(0.6, 0.3) + 0.025 * sin(time * 0.9)), 1 - k)
    } else chat.rotation.z = 0
    words.mesh.scale.setScalar(upright ? 1.08 : 1)
    become(k, (i) => 0.22 * called * max(0, sin(time * 2.6 - i * 0.8)), writing(time, k))
    const beat = 0.05 * sin(time * 1.7) + 0.1 * max(0, sin(time * 0.55)) ** 12 * sin(time * 34)
    for (const { piece, side, rest } of wings) piece.rotation.y = rest + side * (0.03 + beat)
  }

  const spotOf = (name) => {
    if (name.startsWith('commit')) return w.copy(branch.beads[+name.at(-1)].position)
    const s = now[at[name].i]
    return w.set(s.x, s.y, s.z + (s.thing > 0.5 ? 0.9 : TOP))
  }
  function tags({ a, b, change }) {
    for (const part of parts) {
      const on = part === b && (part === a || change > 0.9)
      for (const tag of part.tags) {
        tag.classList.toggle('on', on)
        if (part !== a && part !== b) continue
        const [name, dx = 0, dy = 0] = tag.dataset.at.split(' ')
        spotOf(name)
        w.set(w.x + +dx, w.y + +dy, w.z).applyMatrix4(object.matrixWorld).project(camera)
        const beside = tag.classList.contains('beside') ? tag.half + 8 : 0 // at the right of its thing, else over it
        const under = tag.classList.contains('card') ? tag.tall : 0 // the card hangs from its place
        tag.style.transform = `translate(${clamp(((w.x + 1) * width) / 2 + beside, tag.half, width - tag.half).toFixed(1)}px,${(((1 - w.y) * height) / 2 + under).toFixed(1)}px) translate(-50%,-50%)`
      }
    }
  }
  function veil({ a, b }) {
    ;[a, b].forEach(({ text, reach, words, from, to, wait }, k) => {
      // words under the comb would go up over it, unless it goes with them: they go out where they stand
      const left = reach || (upright && a !== b) ? 1 - rise((scrollY - to) / height, 0, reach ? 0.22 : 0.14) : 1
      text.style.opacity = left
      much.value.setComponent(k, words ? left : 0)
      if (!words) return
      const y = from + clamp(scrollY - from, wait, to - from) - scrollY // where its .words is now
      const [cx, cy] = [(words.left + words.right) / 2, y + (words.top + words.bottom) / 2]
      boxes.value[k].set((cx / width) * 2 - 1, 1 - (cy / height) * 2, (words.right - words.left) / width, (words.bottom - words.top) / height)
    })
  }
  function render(time, spot) {
    const t = spot.a === spot.b ? spot.b.stop : mix(spot.a.stop, spot.b.stop, spot.change)
    shape(t, time, spot)
    look(t, time, spot)
    work.update(t, time, now)
    draw(time)
    live(t, time, spot)
    branches(t, time)
  }

  // ---- The loop. On a slow machine the picture gets coarser, never the movement ----
  // `slow` is how long a frame takes by now, `was` the same before the last step down
  let [last, slow, seen, before, was, settled] = [0, 16, 0, 0, 0, false]
  function frame(ms) {
    if (!root.classList.contains('may')) return
    requestAnimationFrame(frame)
    const dt = min(0.05, (ms - last) / 1000)
    if (last && !settled) {
      // one long gap alone, as after coming back to the tab, says nothing of the card: the shorter of two counts
      const gap = ms - last
      slow = mix(slow, min(gap, before, 500), 0.05)
      before = gap
      // shortcut: 21 ms fits screens of 60 Hz and more; a 50 Hz one stays sharp by the test that follows
      if (++seen > 20 + 1000 / slow && slow > 21) {
        if (was && slow > was * 0.9) {
          // still pictures are better than ten frames a second
          if (slow > 100) return still()
          // fewer pixels did not help (a browser that saves power, say): back to what it was, and leave it
          quality = held
          settled = true
        } else {
          was = slow
          held = quality
          quality = max(0.4, quality * clamp(21 / slow, 0.6, 0.82))
          settled = quality === held
        }
        seen = 0
        slow = 16
        resize()
      }
    }
    last = ms
    top += (scrollY - top) * (1 - exp(-dt * 9))
    if (abs(scrollY - top) < 0.05) top = scrollY
    pointer.sx += (pointer.x - pointer.sx) * (1 - exp(-dt * 3))
    pointer.sy += (pointer.y - pointer.sy) * (1 - exp(-dt * 3))
    const spot = place(top)
    // out of sight it is drawn once more, and then rests
    const away = abs(spot.lift) === 2
    if (away && rests) return
    rests = away
    render(ms / 1000, spot)
    object.updateMatrixWorld()
    tags(spot)
    veil(spot)
    composer.render(dt)
  }
  measure()
  // once with everything in sight, so that no material is made ready in the middle of a movement
  render(0, place(top))
  object.traverse((o) => (o.visible = true))
  composer.render(0)
  new ResizeObserver(measure).observe(document.body)
  addEventListener('resize', measure)
  document.fonts?.ready.then(measure)
  requestAnimationFrame((ms) => {
    frame(ms)
    root.classList.add('live')
  })
  return { object, camera, bee, chat, things, lines: [branch, ...threads], now, cells: CELLS, end: () => parts.at(-1).to, at: (y, time) => render(time, place(y)) }
}

// index.html's first script says whether it may run (`may`); where it does not, the page shows its still pictures
const root = document.documentElement
function still() {
  const here = document.elementsFromPoint(innerWidth / 2, innerHeight / 2).find((el) => el.matches('main section'))
  root.classList.remove('may', 'live')
  for (const el of document.querySelectorAll('.words')) el.style.opacity = ''
  if (scrollY) here?.scrollIntoView({ behavior: 'instant' })
}
let shown
if (root.classList.contains('may')) {
  const canvas = document.querySelector('.object')
  canvas.addEventListener('webglcontextlost', still)
  try {
    shown = start(canvas)
  } catch (error) {
    console.error(error)
    still()
  }
}
// for scripts/brand/stills.mjs, which puts the cards' things into this scene and measures its gaps
export { T, VIEWS, box, hexagon, honeyLight, ink, light, physical, shown, sign, slab, stroke }
