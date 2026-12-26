// The part of three.js (MIT) that pages/scene.js and the Memory page (frontend/src/memory/hive) use, as one minified
// module. From the repo root:
//   node scripts/brand/three.mjs PATH/TO/node_modules/three
// writes pages/assets/three/three.js and its LICENSE. A new name needed in either goes into USED.
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { resolve } from 'node:path'
import { gzipSync } from 'node:zlib'

const { rolldown } = await import('file:///' + createRequire(resolve('frontend/package.json')).resolve('rolldown'))
const three = resolve(process.argv[2])
const USED = `AdditiveBlending BufferAttribute BufferGeometry CanvasTexture CapsuleGeometry CatmullRomCurve3 Color CurvePath DirectionalLight DoubleSide
  Euler Float32BufferAttribute Fog Group HalfFloatType HemisphereLight InstancedBufferAttribute InstancedMesh LineCurve3
  Matrix4 Mesh MeshBasicMaterial MeshPhysicalMaterial MeshStandardMaterial NeutralToneMapping PCFShadowMap PMREMGenerator
  PerspectiveCamera PlaneGeometry QuadraticBezierCurve3 Quaternion Scene ShaderMaterial SphereGeometry TorusGeometry
  TubeGeometry Vector2 Vector3 Vector4 WebGLRenderTarget WebGLRenderer`
const jsm = (name) => `export { ${name} } from 'three/addons/postprocessing/${name}.js'`
const entry = [
  `export { ${USED.split(/\s+/).join(', ')} } from 'three'`,
  ...['EffectComposer', 'RenderPass', 'UnrealBloomPass', 'OutputPass'].map(jsm),
].join('\n')

const bundle = await rolldown({
  input: 'entry',
  plugins: [
    {
      name: 'three',
      resolveId: (id) =>
        id === 'entry'
          ? id
          : id === 'three'
            ? `${three}/build/three.module.js`
            : id.startsWith('three/addons/')
              ? id.replace('three/addons', `${three}/examples/jsm`)
              : null,
      load: (id) => (id === 'entry' ? entry : null),
    },
  ],
})
const { output } = await bundle.generate({ format: 'es', minify: true })
const { version } = JSON.parse(readFileSync(`${three}/package.json`, 'utf8'))
const code = `/* three.js ${version}, MIT, see LICENSE; made by scripts/brand/three.mjs */\n${output[0].code}`
mkdirSync('pages/assets/three', { recursive: true })
writeFileSync('pages/assets/three/three.js', code)
copyFileSync(`${three}/LICENSE`, 'pages/assets/three/LICENSE')
console.log(version, code.length, 'bytes,', gzipSync(code, { level: 9 }).length, 'packed')
