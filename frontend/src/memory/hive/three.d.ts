/**
 * What the hive uses of three.js. The code is the website's bundle (`pages/assets/three/three.js`, made by
 * `scripts/brand/three.mjs`), under the name `three` in vite.config.ts; it comes without types.
 */
declare module 'three' {
  type Tuple = [number, number, number]

  export class Vector2 {
    constructor(x?: number, y?: number)
    x: number
    y: number
    set(x: number, y: number): this
  }
  export class Vector3 {
    constructor(x?: number, y?: number, z?: number)
    x: number
    y: number
    z: number
    set(x: number, y: number, z: number): this
    setScalar(n: number): this
    copy(v: Vector3): this
    clone(): Vector3
    sub(v: Vector3): this
    addScaledVector(v: Vector3, n: number): this
    normalize(): this
    negate(): this
    cross(v: Vector3): this
    dot(v: Vector3): number
    distanceTo(v: Vector3): number
    lerp(v: Vector3, n: number): this
    applyMatrix4(m: Matrix4): this
    applyEuler(e: Euler): this
    transformDirection(m: Matrix4): this
    project(camera: PerspectiveCamera): this
  }
  export class Vector4 {
    constructor(x?: number, y?: number, z?: number, w?: number)
    set(x: number, y: number, z: number, w: number): this
  }
  export class Euler {
    constructor(x?: number, y?: number, z?: number)
    set(x: number, y: number, z: number): this
  }
  export class Quaternion {
    setFromEuler(e: Euler): this
  }
  export class Matrix4 {
    copy(m: Matrix4): this
    clone(): Matrix4
    identity(): this
    multiply(m: Matrix4): this
    premultiply(m: Matrix4): this
    makeRotationY(angle: number): this
    makeScale(x: number, y: number, z: number): this
    makeBasis(x: Vector3, y: Vector3, z: Vector3): this
    setPosition(x: number, y: number, z: number): this
    setPosition(v: Vector3): this
    compose(at: Vector3, turned: Quaternion, size: Vector3): this
  }
  export class Color {
    constructor(hex?: string | number)
    set(hex: string): this
    copy(c: Color): this
    clone(): Color
    lerp(c: Color, n: number): this
    multiplyScalar(n: number): this
    toArray(): Tuple
  }

  export class BufferAttribute {
    constructor(array: Float32Array, itemSize: number)
    count: number
    needsUpdate: boolean
    getX(at: number): number
    getY(at: number): number
    getZ(at: number): number
    setX(at: number, x: number): this
    setXY(at: number, x: number, y: number): this
    setXYZ(at: number, x: number, y: number, z: number): this
  }
  export class InstancedBufferAttribute extends BufferAttribute {}
  export class Float32BufferAttribute extends BufferAttribute {
    constructor(array: number[], itemSize: number)
  }
  export class BufferGeometry {
    attributes: Record<string, BufferAttribute>
    setAttribute(name: string, attribute: BufferAttribute): this
    setIndex(index: number[]): this
    setDrawRange(start: number, count: number): void
    dispose(): void
  }
  export class PlaneGeometry extends BufferGeometry {
    constructor(width: number, height: number)
  }
  export class SphereGeometry extends BufferGeometry {
    constructor(radius: number, across: number, down: number)
  }
  export class TorusGeometry extends BufferGeometry {
    constructor(radius: number, tube: number, around: number, along: number)
  }
  export class TubeGeometry extends BufferGeometry {
    constructor(path: Curve, along: number, radius: number, around: number, closed: boolean)
  }

  export abstract class Curve {
    private readonly curve: true
  }
  export class CatmullRomCurve3 extends Curve {
    constructor(points: Vector3[])
  }
  export class LineCurve3 extends Curve {
    constructor(a: Vector3, b: Vector3)
  }
  export class QuadraticBezierCurve3 extends Curve {
    constructor(a: Vector3, b: Vector3, c: Vector3)
  }
  export class CurvePath extends Curve {
    curves: Curve[]
  }

  /** A shader before it is built (`onBeforeCompile`). */
  export interface Shader {
    uniforms: Record<string, { value: unknown }>
    vertexShader: string
    fragmentShader: string
  }
  export class Material {
    onBeforeCompile: (shader: Shader) => void
    customProgramCacheKey: () => string
    dispose(): void
  }
  interface Look {
    color?: string | Color
    roughness?: number
    side?: number
    envMapIntensity?: number
    clearcoat?: number
    clearcoatRoughness?: number
    specularIntensity?: number
  }
  export class MeshBasicMaterial extends Material {
    constructor(look: Look)
  }
  export class MeshStandardMaterial extends Material {
    constructor(look: Look)
  }
  export class MeshPhysicalMaterial extends Material {
    constructor(look: Look)
  }
  export class ShaderMaterial extends Material {
    constructor(look: {
      vertexShader: string
      fragmentShader: string
      uniforms: Shader['uniforms']
      depthTest?: boolean
      depthWrite?: boolean
    })
  }

  export class Object3D {
    position: Vector3
    scale: Vector3
    rotation: { x: number; set(x: number, y: number, z: number): void }
    matrix: Matrix4
    matrixWorld: Matrix4
    matrixAutoUpdate: boolean
    visible: boolean
    castShadow: boolean
    receiveShadow: boolean
    frustumCulled: boolean
    renderOrder: number
    add(...children: Object3D[]): this
    remove(...children: Object3D[]): this
    lookAt(x: number, y: number, z: number): void
    traverse(each: (one: Object3D) => void): void
    updateMatrixWorld(force?: boolean): void
  }
  export class Group extends Object3D {}
  export class Scene extends Object3D {
    background: Color | null
    environment: Texture | null
    environmentIntensity: number
  }
  export class Mesh extends Object3D {
    constructor(geometry: BufferGeometry, material: Material)
    geometry: BufferGeometry
    material: Material
  }
  export class InstancedMesh extends Mesh {
    constructor(geometry: BufferGeometry, material: Material, count: number)
    count: number
    instanceMatrix: InstancedBufferAttribute
    instanceColor: InstancedBufferAttribute | null
    setMatrixAt(at: number, m: Matrix4): void
    setColorAt(at: number, c: Color): void
    dispose(): void
  }
  export class PerspectiveCamera extends Object3D {
    constructor(angle: number, aspect: number, near: number, far: number)
    aspect: number
    zoom: number
    updateProjectionMatrix(): void
  }
  export class DirectionalLight extends Object3D {
    constructor(color: string, power: number)
    shadow: {
      mapSize: Vector2
      radius: number
      bias: number
      normalBias: number
      camera: { left: number; right: number; top: number; bottom: number; near: number; far: number }
    }
    dispose(): void
  }
  export class HemisphereLight extends Object3D {
    constructor(sky: string, ground: string, power: number)
  }

  export interface Texture {
    dispose(): void
  }
  export class WebGLRenderTarget {
    constructor(width: number, height: number, how?: { type: number; samples: number })
    texture: Texture
    dispose(): void
  }
  export class WebGLRenderer {
    constructor(how: { canvas: HTMLCanvasElement; context: WebGL2RenderingContext })
    toneMapping: number
    shadowMap: { enabled: boolean; type: number }
    setPixelRatio(ratio: number): void
    setSize(width: number, height: number, style?: boolean): void
    forceContextLoss(): void
    dispose(): void
  }
  export class PMREMGenerator {
    constructor(renderer: WebGLRenderer)
    fromScene(scene: Scene, blur: number): WebGLRenderTarget
    dispose(): void
  }
  export interface Pass {
    dispose(): void
  }
  export class RenderPass implements Pass {
    constructor(scene: Scene, camera: PerspectiveCamera)
    dispose(): void
  }
  export class UnrealBloomPass implements Pass {
    constructor(size: Vector2, strength: number, radius: number, threshold: number)
    enabled: boolean
    dispose(): void
  }
  export class OutputPass implements Pass {
    dispose(): void
  }
  export class EffectComposer {
    constructor(renderer: WebGLRenderer, target: WebGLRenderTarget)
    passes: Pass[]
    addPass(pass: Pass): void
    setPixelRatio(ratio: number): void
    setSize(width: number, height: number): void
    render(): void
    dispose(): void
  }

  export const DoubleSide: number
  export const HalfFloatType: number
  export const NeutralToneMapping: number
  export const PCFShadowMap: number
}
