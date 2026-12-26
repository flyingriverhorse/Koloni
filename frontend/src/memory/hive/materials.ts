import {
  Color,
  DoubleSide,
  Mesh,
  MeshBasicMaterial,
  MeshPhysicalMaterial,
  PlaneGeometry,
  PMREMGenerator,
  Scene,
  ShaderMaterial,
  Vector4,
  type WebGLRenderer,
  type WebGLRenderTarget,
} from 'three'
import { release } from './release'

/** How many of the chosen lights throw light on what is near them. */
export const LAMPS = 5

const vec = (hex: string) => `vec3(${new Color(hex).toArray().map(c => c.toFixed(4))})`

const SOFT = `
  float hash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
  float soft(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
      mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z); }`

type Kind = 'wall' | 'honey' | 'lid'

/** What differs between the hive's three materials: the colour of its light and how that comes through, and, of the
 *  honey, what a lamp seen in it looks like - it has the honey's colour, and does not wipe it out. */
const KINDS: Record<Kind, { light: string; shine: string; mirrored?: string }> = {
  wall: {
    light: '#ff7600',
    shine: 'glow * (vBaked.y * (0.05 + 0.8 * exp(-max(vAt.z - vState.y, 0.0) * 3.0)) + 0.1 * edge * edge)',
  },
  honey: {
    light: '#ff8400',
    shine: 'glow * (0.12 + 0.5 * vBaked.y * cloud)',
    mirrored: `vec3 gold = mix(vec3(1.0), vec3(1.0, 0.6, 0.2), vFilled);
        reflectedLight.directSpecular *= gold; reflectedLight.indirectSpecular *= gold;
        clearcoatSpecularIndirect *= gold; clearcoatSpecularDirect *= gold;`,
  },
  lid: { light: '#ff7a10', shine: 'glow * 0.05' },
}

/** What the lights throw on what is near them: where each is, how far it reaches (1 / its square), and its colour. */
export const makeLamps = () => ({
  lampAt: { value: Array.from({ length: LAMPS }, () => new Vector4(0, 0, -50, 1)) },
  lampLight: { value: Array.from({ length: LAMPS }, () => new Color(0)) },
})
export type Lamps = ReturnType<typeof makeLamps>

/** A material of the hive. Each cell has its own `state` (how lit, how high its honey stands, a number of its own) and
 *  `filled` (honey, or the dry floor of an empty cell); `baked` is what the shape knows: how open to the sky a place is,
 *  and how near to the light within. */
function waxen(material: MeshPhysicalMaterial, kind: Kind, dark: boolean, lamps: Lamps): MeshPhysicalMaterial {
  const { light, shine, mirrored = '' } = KINDS[kind]
  material.onBeforeCompile = shader => {
    Object.assign(shader.uniforms, lamps)
    shader.vertexShader = shader.vertexShader
      .replace(
        '#include <common>',
        `#include <common>
        attribute vec2 baked; attribute float filled; attribute vec3 state;
        varying vec2 vBaked; varying float vFilled; varying vec3 vState, vAt, vIn, vUp;`,
      )
      .replace(
        '#include <begin_vertex>',
        `#include <begin_vertex>
        vBaked = baked; vFilled = filled; vState = state; vAt = position;
        vIn = (instanceMatrix * vec4(position, 1.0)).xyz; vUp = mat3(instanceMatrix) * objectNormal;`,
      )
    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
        uniform vec4 lampAt[${LAMPS}]; uniform vec3 lampLight[${LAMPS}];
        varying vec2 vBaked; varying float vFilled; varying vec3 vState, vAt, vIn, vUp; ${SOFT}`,
      )
      .replace(
        '#include <color_fragment>',
        `float cloud = soft((vAt + vState.z) * 2.2) * 0.6 + soft((vAt + vState.z) * 6.0) * 0.4;
        diffuseColor.rgb = mix(${vec(dark ? '#10172e' : '#b9a57c')}, diffuseColor.rgb * mix(vec3(0.72, 0.6, 0.45), vec3(1.12, 1.1, 1.05), cloud), vFilled);`,
      )
      .replace(
        '#include <roughnessmap_fragment>',
        'float roughnessFactor = roughness * mix(4.4, 0.75 + 0.5 * cloud, vFilled);',
      )
      .replace(
        '#include <lights_physical_fragment>',
        `#include <lights_physical_fragment>
        material.clearcoat *= vFilled * vFilled;`,
      )
      .replace(
        '#include <emissivemap_fragment>',
        `float edge = 1.0 - abs(dot(normal, normalize(vViewPosition)));
        vec3 glow = ${vec(light)} * vState.x;
        totalEmissiveRadiance += ${shine};
        for (int i = 0; i < ${LAMPS}; i++) {
          vec3 way = lampAt[i].xyz - vIn; float far = length(way);
          float lit = max(0.0, dot(normalize(vUp), way / far) * 0.75 + 0.25) / (0.35 + far * far * lampAt[i].w);
          totalEmissiveRadiance += lampLight[i] * lit * (diffuseColor.rgb + 0.03) * mix(0.35, 1.0, vBaked.x);
        }`,
      )
      .replace(
        '#include <aomap_fragment>',
        `reflectedLight.indirectDiffuse *= vBaked.x;
        reflectedLight.indirectSpecular *= mix(vBaked.x, 1.0, 0.25 * vFilled);
        reflectedLight.directDiffuse *= mix(vBaked.x, 1.0, 0.5);
        reflectedLight.directSpecular = min(reflectedLight.directSpecular, vec3(0.25));
        reflectedLight.indirectSpecular = min(reflectedLight.indirectSpecular, vec3(0.2));
        clearcoatSpecularIndirect = min(clearcoatSpecularIndirect, vec3(0.3));
        clearcoatSpecularDirect = min(clearcoatSpecularDirect, vec3(0.5)); ${mirrored}`,
      )
  }
  material.customProgramCacheKey = () => kind // else the three would share the first one's program
  return material
}

export function makeWax(dark: boolean, lamps: Lamps) {
  const wall = { color: dark ? '#d08a2a' : '#e7ad52', roughness: 0.42, clearcoat: 0.3, clearcoatRoughness: 0.3 }
  const honey = { color: dark ? '#a34a02' : '#e07a04', roughness: 0.14, clearcoat: 1, clearcoatRoughness: 0.03 }
  const lid = { color: dark ? '#e3b565' : '#f3d49a', roughness: 0.62, clearcoat: 0.06, clearcoatRoughness: 0.6 }
  return {
    wall: waxen(new MeshPhysicalMaterial(wall), 'wall', dark, lamps),
    honey: waxen(new MeshPhysicalMaterial(honey), 'honey', dark, lamps),
    lid: waxen(new MeshPhysicalMaterial({ ...lid, envMapIntensity: 0.5 }), 'lid', dark, lamps),
  }
}

/** The lights that stand for sentences: they shine in their own colour. */
export function makeGlow(dark: boolean): MeshPhysicalMaterial {
  const glow = new MeshPhysicalMaterial({
    color: '#ffffff',
    roughness: 0.55,
    envMapIntensity: 0.35,
    specularIntensity: 0.4,
  })
  glow.onBeforeCompile = shader => {
    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <emissivemap_fragment>',
      `totalEmissiveRadiance += vColor.rgb * ${dark ? '0.95' : '0.45'};`,
    )
  }
  return glow
}

/** What is behind the hive: the night with a soft light in it, or a warm day. */
export function makeBackdrop(dark: boolean) {
  const aspect = { value: 1 }
  // (The tone mapping takes most of the grey out of what is this dark; `kept` gives it back.)
  const night = `
    vec3 kept(vec3 c) { float least = min(c.r, min(c.g, c.b)); return c + 0.4 * sqrt(least) - least; }
    vec3 behind() { vec2 d = vAt * vec2(aspect, 1.0);
      return kept(vec3(0.0021, 0.0037, 0.0110) + vec3(0.0063, 0.0201, 0.0713) * exp(-dot(d, d) * 1.5)); }`
  const material = new ShaderMaterial({
    vertexShader: 'varying vec2 vAt; void main() { vAt = position.xy; gl_Position = vec4(position.xy, 1.0, 1.0); }',
    fragmentShader: `varying vec2 vAt; uniform float aspect;
      ${dark ? night : 'vec3 behind() { return vec3(0.83, 0.745, 0.58); }'}
      void main() { float n = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
        gl_FragColor = vec4(behind() + (n - 0.5) * 0.0016, 1.0); }`,
    uniforms: { aspect },
    depthTest: false,
    depthWrite: false,
  })
  const mesh = new Mesh(new PlaneGeometry(2, 2), material)
  mesh.frustumCulled = false
  mesh.renderOrder = -1
  return { mesh, aspect }
}

/** What the wax mirrors: a photographer's room, with a large soft lamp above, a cold one behind at the right and a warm
 *  strip below. */
export function makeSurroundings(renderer: WebGLRenderer, dark: boolean): WebGLRenderTarget {
  const room = new Scene()
  room.background = new Color(dark ? '#0a1430' : '#cdbb98')
  const lamp = (hex: string, power: number, [w, h]: number[], [x, y, z]: number[]) => {
    const color = new Color(hex).multiplyScalar(power)
    const sheet = new Mesh(new PlaneGeometry(w, h), new MeshBasicMaterial({ color, side: DoubleSide }))
    sheet.position.set(x, y, z)
    sheet.lookAt(0, 0, 0)
    room.add(sheet)
  }
  lamp('#fff3e0', 10, [3.4, 6], [-9, -1.5, 3])
  lamp('#dfeaff', 4, [8, 2.4], [0, 9, -4.5])
  lamp('#6ea4ff', 0.7, [3, 8], [8, 2, -3])
  lamp('#5a8dff', 0.8, [9, 2], [0, 6, -7])
  lamp('#ffb04a', 1.1, [8, 1.4], [2, -7, 3])
  const maker = new PMREMGenerator(renderer)
  const seen = maker.fromScene(room, 0.02)
  maker.dispose()
  release(room)
  return seen
}
