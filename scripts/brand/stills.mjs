// The website's still pictures and its share card, taken from the page's own live scene (pages/scene.js):
//
//   node scripts/brand/stills.mjs [NAME ...]      (from the repo root; the frontend's Playwright and a graphics card)
//
// pages/assets/stills/ stands where the live scene does not run (reduced motion, no WebGL, no script): one picture for
// each stop, wide and `-tall` for a phone, with the tags in it. `new-*` are the cards of "New in". `og` is the share
// card, pages/assets/og.jpg. `gaps`, only when named, takes no picture: it goes through the whole page both ways and
// measures how near a cell or a thing comes to what floats in the middle, and that no thread lies over a plate. Take the pictures anew after changing the scene or a stop's words.
import { createServer } from 'node:http'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { extname, join, normalize } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from '../../frontend/node_modules/playwright/index.mjs'

const root = fileURLToPath(new URL('../../pages/', import.meta.url))
const wanted = process.argv.slice(2)
const want = (name) => !wanted.length || wanted.includes(name)
const types = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.webp': 'image/webp', '.png': 'image/png', '.jpg': 'image/jpeg' }
const server = createServer((ask, answer) => {
  const file = join(root, normalize(new URL(ask.url, 'http://x').pathname).replace(/[\\/]$/, '/index.html'))
  try {
    const body = readFileSync(file)
    answer.writeHead(200, { 'content-type': types[extname(file)] ?? 'application/octet-stream' }).end(body)
  } catch {
    answer.writeHead(404).end()
  }
}).listen(0, '127.0.0.1')
await new Promise((ready) => server.once('listening', ready))
const browser = await chromium.launch({ args: ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist'] })
mkdirSync(join(root, 'assets/stills'), { recursive: true })
const keep = (name, bytes) => {
  writeFileSync(join(root, 'assets', name), bytes)
  console.log(name, bytes.length >> 10, 'KB')
}

/** The page at this size, live, without what is not to be in the picture. */
async function open(width, height, deviceScaleFactor, css) {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor })
  page.on('pageerror', (error) => { throw error })
  await page.goto(`http://127.0.0.1:${server.address().port}/`)
  await page.addStyleTag({ content: `html{scroll-behavior:auto!important}${css}` })
  await page.waitForFunction(() => document.documentElement.classList.contains('live'), null, { timeout: 15000 })
  return page
}
/** To where this stop's words stand still and its change is over; then the picture settles. */
async function go(page, stop) {
  await page.evaluate((name) => {
    const { top, height } = document.querySelector(`[data-shape=${name}]`).getBoundingClientRect()
    scrollTo(0, scrollY + top + (height - innerHeight) * 0.9)
  }, stop)
  await page.waitForTimeout(stop === 'rest' ? 6000 : 2600) // (on the first screen the message is written first)
}
const webp = async (page, clip) => {
  const png = (await page.screenshot({ clip })).toString('base64')
  const base64 = await page.evaluate(async (source) => {
    const picture = await createImageBitmap(await (await fetch(source)).blob())
    const canvas = new OffscreenCanvas(picture.width, picture.height)
    canvas.getContext('2d').drawImage(picture, 0, 0)
    const blob = await canvas.convertToBlob({ type: 'image/webp', quality: 0.82 })
    return new Promise((done) => {
      const read = new FileReader()
      read.onload = () => done(read.result.split(',')[1])
      read.readAsDataURL(blob)
    })
  }, `data:image/png;base64,${png}`)
  return Buffer.from(base64, 'base64')
}

const STOPS = ['rest', 'message', 'agents', 'branch', 'merge', 'whole', 'team', 'apart', 'keeps', 'speaks', 'end']
try {
  for (const [width, height, scale, ending, clip] of [
    [1600, 900, 1.5, ''],
    [430, 932, 2, '-tall', { x: 0, y: 40, width: 430, height: 500 }],
  ]) {
    const stops = STOPS.filter((name) => want(name + ending))
    if (!stops.length) continue
    // the words are not seen, but the dark they stand on is
    const page = await open(width, height, scale, '.bar,.words,.block{visibility:hidden!important}.part{opacity:1!important}')
    for (const name of stops) {
      await go(page, name)
      keep(`stills/${name}${ending}.webp`, await webp(page, clip))
    }
    await page.close()
  }

  /* The cards: each has its thing over the lit cell, where the chat is else */
  for (const name of ['new-plan', 'new-computer', 'new-voice'].filter(want)) {
    const page = await open(1200, 750, 1, 'header,main>*>*,footer{display:none!important}')
    await page.evaluate(async (name) => {
      const { T, VIEWS, box, hexagon, honeyLight, ink, light, physical, shown, sign, slab, stroke } = await import('/scene.js')
      const thing = new T.Group()
      const add = (one, x = 0, y = 0, z = 0) => {
        one.position.set(x, y, z)
        thing.add(one)
        return one
      }
      const plate = (outline, half, material) => new T.Mesh(slab(outline, half, 0.03, 0.05), material)
      const sheet = physical('#1d2c5c', 0.35, { clearcoat: 0.5 })
      const paper = physical('#dfe6f8', 0.4)
      const amber = physical('#ffa516', 0.3, { clearcoat: 0.6, emissive: '#ff7a00', emissiveIntensity: 0.25 })
      const line = (x, y, long, material, z = 0.085, width = 0.036) => {
        const one = stroke([x, y], [x + long, y], width, material)
        one.position.z = z
        thing.add(one)
      }
      if (name === 'new-plan') {
        add(plate(box(0.56, 0.7), 0.05, sheet))
        ;[[0.46, 0.66, honeyLight], [0.24, 0.5, light], [0.02, 0.72, light], [-0.2, 0.42, light]].forEach(([y, long, material]) => line(-0.4, y, long, material))
        const yes = add(plate(hexagon(0.4, 0.05), 0.08, amber), 0.52, -0.42, 0.24)
        const mark = sign('check', ink, 0.045)
        mark.position.z = 0.12
        mark.scale.setScalar(1.25)
        yes.add(mark)
      } else if (name === 'new-computer') {
        add(plate(box(0.86, 0.6), 0.06, sheet))
        add(plate(box(0.76, 0.41), 0.02, ink), 0, -0.1, 0.07)
        for (const x of [-0.72, -0.6, -0.48]) add(new T.Mesh(new T.SphereGeometry(0.036, 24, 16), paper), x, 0.48, 0.08)
        line(-0.58, 0.14, 0.9, sheet, 0.11, 0.045)
        line(-0.58, -0.06, 0.6, sheet, 0.11, 0.045)
        line(0.2, -0.32, 0.34, honeyLight, 0.12, 0.085)
        const pointer = new T.Group()
        for (const outline of [[[0, 0], [0, -0.64], [0.45, -0.45]], [[0.12, -0.45], [0.26, -0.76], [0.37, -0.71], [0.24, -0.4]]]) pointer.add(new T.Mesh(slab(outline, 0.045, 0.02, 0.02), paper))
        add(pointer, 0.42, -0.27, 0.24)
      } else {
        add(plate(box(0.84, 0.5), 0.06, sheet))
        ;[0.16, 0.42, 0.24, 0.66, 0.36, 0.56, 0.2, 0.32, 0.12].forEach((long, k) => {
          const one = stroke([(k - 4) * 0.165, -long / 2], [(k - 4) * 0.165, long / 2], 0.036, k > 2 && k < 6 ? honeyLight : light)
          one.position.z = 0.085
          thing.add(one)
        })
      }
      thing.traverse((one) => { if (one.isMesh) one.castShadow = one.receiveShadow = true })
      thing.position.set(0, 0.06, 1.4)
      thing.rotation.set(0.5, 0.06, 0.12)
      thing.scale.setScalar(0.95)
      shown.object.add(thing)
      shown.bee.removeFromParent()
      shown.chat.removeFromParent()
      Object.assign(VIEWS[1], { x: 0, y: 0.1, z: 0.9, away: 8.2, beside: 0 })
    }, name)
    await go(page, 'message')
    keep(`stills/${name}.webp`, await webp(page))
    await page.close()
  }

  /* The gaps: points all over the middle's object against each cell as a solid (wall, and what it holds), and against
     the points of every other thing; at 1200 places down the page and up again, each at another moment of the sway */
  if (wanted.includes('gaps')) {
    const page = await open(1440, 810, 1, '')
    const found = await page.evaluate(async () => {
      const { T, shown } = await import('/scene.js')
      const { object, camera, bee, chat, things, lines, now, cells, end, at } = shown
      /** Points on a group's surfaces, no two neighbours further apart than `step`, in the group's own space. */
      const points = (group, step) => {
        const out = []
        const [a, b, c] = [new T.Vector3(), new T.Vector3(), new T.Vector3()]
        const target = new T.Vector3()
        group.updateWorldMatrix(true, true)
        const back = group.matrixWorld.clone().invert()
        group.traverse((one) => {
          if (!one.isMesh || !one.visible) return
          // the chat between the bar and the bubble
          const [other] = one.geometry.morphAttributes.position ?? []
          const place = (v, i) => {
            v.fromBufferAttribute(one.geometry.attributes.position, i)
            return other ? v.lerp(target.fromBufferAttribute(other, i), one.morphTargetInfluences[0]) : v
          }
          const [index, m] = [one.geometry.index, back.clone().multiply(one.matrixWorld)]
          for (let i = 0; i < index.count; i += 3) {
            ;[a, b, c].forEach((v, k) => place(v, index.getX(i + k)).applyMatrix4(m))
            const n = Math.max(1, Math.ceil(Math.max(a.distanceTo(b), b.distanceTo(c), c.distanceTo(a)) / step))
            for (let u = 0; u <= n; u++) for (let v = 0; v <= n - u; v++) out.push(new T.Vector3().addScaledVector(a, u / n).addScaledVector(b, v / n).addScaledVector(c, 1 - (u + v) / n))
          }
        })
        const seen = new Set()
        return out.filter((v) => { const key = v.toArray().map((x) => Math.round((x / step) * 1.5)).join(); return !seen.has(key) && seen.add(key) })
      }
      for (const one of [bee, chat, ...Object.values(things)]) one.scale.setScalar(1)
      const middle = [['bee', bee], ['chat', chat]].map(([name, group]) => ({ name, group }))
      const others = Object.entries(things).map(([name, group]) => ({ name, group, own: points(group, 0.09) }))
      const hex = (x, y) => Math.max(Math.abs(x), Math.abs(x / 2 + (y * Math.sqrt(3)) / 2), Math.abs(x / 2 - (y * Math.sqrt(3)) / 2))
      const worst = {}
      const note = (key, gap, y, way) => { if (!worst[key] || gap < worst[key].gap) worst[key] = { gap: +gap.toFixed(3), y: +(y / innerHeight).toFixed(2), way } }
      const turn = new T.Quaternion()
      const p = new T.Vector3()
      const STEPS = 1200
      for (let i = 0; i <= 2 * STEPS; i++) {
        const [way, f] = i > STEPS ? ['up', 2 - i / STEPS] : ['down', i / STEPS]
        const y = f * end()
        at(y, i * 0.137)
        for (const one of middle) {
          const { name, group } = one
          if (!group.visible || group.scale.x < 0.02) continue
          const bar = group.userData.bar ?? 0
          if (bar !== one.bar) [one.own, one.bar] = [points(group, 0.05), bar]
          const { own } = one
          group.updateMatrix()
          const here = own.map((v) => v.clone().applyMatrix4(group.matrix))
          const size = 1.25 * group.scale.x
          cells.forEach((c, k) => {
            const s = now[k]
            if (Math.hypot(s.x - group.position.x, s.y - group.position.y) > size + 1.2 || s.gone > 0.99) return
            turn.setFromEuler(new T.Euler(s.rx, s.ry, s.rz)).invert()
            const top = Math.max(s.lid > 0.001 ? 0.42 : -9, -0.36 + 0.7 * s.full) + 0.08 // what the cell holds, drawn up at the wall
            for (const v of here) {
              p.set(v.x - s.x, v.y - s.y, v.z - s.z).applyQuaternion(turn).divideScalar(s.fit)
              const h = hex(p.x, p.y)
              const solid = (side, up) => (side > 0 && up > 0 ? Math.hypot(side, up) : Math.max(side, up))
              note(`${name}${bar ? ' (bar)' : ''} - ${k ? 'cells beside it' : 'its own cell'}`, s.fit * Math.min(solid(Math.max(h - 0.846, 0.672 - h), p.z - 0.5), solid(h - 0.672, p.z - top)), y, way)
            }
          })
          for (const { name: other, group: thing, own: its } of others) {
            if (!thing.visible || thing.scale.x < 0.02) continue
            if (thing.position.distanceTo(group.position) > size + thing.scale.x + 1) continue
            thing.updateMatrix()
            let least = 99
            for (const v of its) { p.copy(v).applyMatrix4(thing.matrix); for (const u of here) least = Math.min(least, p.distanceToSquared(u)) }
            note(`${name} - ${other}`, Math.sqrt(least), y, way)
          }
        }
        // the lines and the steps on them: nowhere through a cell, the honey under a symbol included
        lines.forEach((line, l) => {
          if (!line.mesh.visible) return
          const { from, to } = line.uniforms
          const its = Array.from({ length: 81 }, (_, k) => [line.spot(from.value + ((to.value - from.value) * k) / 80, new T.Vector3()), line.width, 'line'])
            .concat(line.beads.map((one) => [one.position, one.scale.x * 0.08, 'step']))
          // and nothing of a thread lies over its plate's face, as the camera sees it (the ends sit on the edge)
          if (l) {
            object.updateWorldMatrix(true, true)
            const plate = things[['claude', 'codex', 'copilot', 'local'][l - 1]]
            const [w, h, r] = l === 4 ? [0.3, 0.3, 0.06] : [0.36, 0.25, 0.1]
            const eye = plate.worldToLocal(camera.getWorldPosition(new T.Vector3()))
            for (const [place, thick] of its.slice(4)) {
              const v = plate.worldToLocal(object.localToWorld(place.clone()))
              if (eye.z < 0 && v.z > -0.078) continue // behind its face
              const f = (-0.078 - eye.z) / (v.z - eye.z)
              const [px, py] = [eye.x + (v.x - eye.x) * f, eye.y + (v.y - eye.y) * f]
              const [dx, dy] = [Math.abs(px) - w, Math.abs(py) - h]
              note('thread - its plate as seen', (Math.hypot(Math.max(dx, 0), Math.max(dy, 0)) + Math.min(Math.max(dx, dy), 0) - r) * plate.scale.x - thick, y, way)
            }
            note('thread there: plate faces the reader (cos)', eye.clone().normalize().z * -1, y, way)
          }
          for (const [at, thick, what] of its) cells.forEach((c, k) => {
            const s = now[k]
            if (s.gone > 0.99 || Math.hypot(s.x - at.x, s.y - at.y) > 1.6) return
            turn.setFromEuler(new T.Euler(s.rx, s.ry, s.rz)).invert()
            p.set(at.x - s.x, at.y - s.y, at.z - s.z).applyQuaternion(turn).divideScalar(s.fit)
            const h = hex(p.x, p.y)
            const solid = (side, up) => (side > 0 && up > 0 ? Math.hypot(side, up) : Math.max(side, up))
            const level = Math.max(s.lid > 0.001 ? 0.42 : -9, -0.36 + 0.7 * s.full)
            note(`${l ? 'thread' : 'branch'} ${what} - cells`, s.fit * Math.min(solid(Math.max(h - 0.846, 0.672 - h), p.z - 0.5), solid(h - 0.672, p.z - level)) - thick, y, way)
          })
        })
      }
      return worst
    })
    console.table(found)
    if (Object.values(found).some(({ gap }) => gap <= 0)) process.exitCode = 1
    await page.close()
  }

  /* The share card: the page's own first screen */
  if (want('og')) {
    const page = await open(1200, 630, 1, '.bar nav,.go{display:none!important}.brand{font-size:26px}.brand img{width:42px;height:42px}.words small{font-size:23px!important}.words p{font-size:23px}')
    await page.evaluate(() => (document.querySelector('.first small').textContent = 'koloni.skyulf.com'))
    await page.waitForTimeout(6000) // until the message is written and sent
    keep('og.jpg', await page.screenshot({ type: 'jpeg', quality: 88 }))
  }
} finally {
  await browser.close()
  server.close()
  server.closeAllConnections()
}
