import {
  DirectionalLight,
  EffectComposer,
  Group,
  HalfFloatType,
  HemisphereLight,
  NeutralToneMapping,
  OutputPass,
  PCFShadowMap,
  PerspectiveCamera,
  RenderPass,
  Scene,
  UnrealBloomPass,
  Vector2,
  WebGLRenderer,
  WebGLRenderTarget,
} from 'three'
import { makeBackdrop, makeSurroundings } from './materials'
import { release } from './release'

const HALF_ANGLE = Math.tan((12.5 * Math.PI) / 180)

function lights(dark: boolean) {
  const sun = new DirectionalLight('#ffe9cc', dark ? 2.5 : 1.9)
  sun.position.set(-7, 8, 10)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  Object.assign(sun.shadow, { radius: 3, normalBias: 0.03, bias: -0.0004 })
  Object.assign(sun.shadow.camera, { left: -5, right: 5, top: 5, bottom: -5, near: 1, far: 30 })
  const cold = new DirectionalLight('#5f95ff', dark ? 1.9 : 0.4)
  cold.position.set(8, 3, -7)
  const low = new DirectionalLight('#ff8a1e', dark ? 0.8 : 0.2)
  low.position.set(0, -8, 4)
  return [sun, cold, low]
}

/** Where the hive hangs: the light, the camera and what draws them, on a context that is there already. */
export function makeStage(
  host: HTMLElement,
  canvas: HTMLCanvasElement,
  context: WebGL2RenderingContext,
  dark: boolean,
) {
  const renderer = new WebGLRenderer({ canvas, context })
  renderer.toneMapping = NeutralToneMapping
  Object.assign(renderer.shadowMap, { enabled: true, type: PCFShadowMap })
  const scene = new Scene()
  const camera = new PerspectiveCamera(25, 1, 1, 90)
  const hive = new Group()
  const room = makeSurroundings(renderer, dark)
  const suns = lights(dark)
  const { mesh: backdrop, aspect } = makeBackdrop(dark)
  scene.environment = room.texture
  scene.environmentIntensity = dark ? 0.55 : 0.8
  scene.add(hive, backdrop, ...suns, new HemisphereLight('#8fb4ff', '#3a1c00', dark ? 0.22 : 0.7))

  const composer = new EffectComposer(renderer, new WebGLRenderTarget(4, 4, { type: HalfFloatType, samples: 4 }))
  composer.addPass(new RenderPass(scene, camera))
  const bloom = new UnrealBloomPass(new Vector2(4, 4), dark ? 0.36 : 0.05, 0.5, dark ? 0.66 : 1)
  composer.addPass(bloom)
  composer.addPass(new OutputPass())

  let density = 1
  /** Fits the hive into its place on the page; false while that is not shown. */
  const fit = (): boolean => {
    const [w, h] = [host.clientWidth, host.clientHeight]
    if (!w || !h) return false
    const ratio = Math.min(2, devicePixelRatio) * density
    composer.setPixelRatio(ratio)
    renderer.setPixelRatio(ratio)
    renderer.setSize(w, h, false)
    composer.setSize(w, h)
    aspect.value = camera.aspect = w / h
    camera.position.z = Math.max(3.62 / HALF_ANGLE, 3.05 / (HALF_ANGLE * camera.aspect)) + 1.6
    return true
  }

  return {
    camera,
    hive,
    draw: () => composer.render(),
    fit,
    /** Less to draw, for a card that cannot keep up: no bloom, and fewer points. */
    lighten() {
      bloom.enabled = false
      density = 0.6
      fit()
    },
    dispose() {
      release(scene)
      for (const sun of suns) sun.dispose()
      for (const pass of composer.passes) pass.dispose()
      composer.dispose()
      room.dispose()
      renderer.dispose()
      if (!context.isContextLost()) renderer.forceContextLoss()
    },
  }
}
export type Stage = ReturnType<typeof makeStage>
