// The website's still pictures and its share card, taken from the page's own live scene (pages/scene.js):
//
//   node scripts/brand/stills.mjs [NAME ...]      (from the repo root; the frontend's Playwright and a graphics card)
//
// pages/assets/stills/ stands where the live scene does not run (reduced motion, no WebGL, no script): one picture for
// each stop, wide and `-tall` for a phone, with the tags in it. `new-*` are the cards of "New in". `og` is the share
// card, pages/assets/og.jpg. Take them anew after changing the scene or a stop's words.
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
  await page.waitForTimeout(2600)
}
const webp = async (page, clip) => {
  const png = (await page.screenshot({ clip })).toString('base64')
  const base64 = await page.evaluate(async (source) => {
    const picture = await createImageBitmap(await (await fetch(source)).blob())
    const canvas = new OffscreenCanvas(picture.width, picture.height)
    canvas.getContext('2d').drawImage(picture, 0, 0)
    const blob = await canvas.convertToBlob({ type: 'image/webp', quality: 0.84 })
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

  /* The cards: each has its thing over the lit cell, where the bee is else */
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
      shown.bee.visible = false
      Object.assign(VIEWS[1], { x: 0, y: 0.1, z: 0.9, away: 8.2, beside: 0 })
    }, name)
    await go(page, 'message')
    keep(`stills/${name}.webp`, await webp(page))
    await page.close()
  }

  /* The share card: the page's own first screen */
  if (want('og')) {
    const page = await open(1200, 630, 1, '.bar nav,.go{display:none!important}.brand{font-size:26px}.brand img{width:42px;height:42px}.words small{font-size:23px!important}.words p{font-size:23px}')
    await page.evaluate(() => (document.querySelector('.first small').textContent = 'koloni.skyulf.com'))
    await page.waitForTimeout(2600)
    keep('og.jpg', await page.screenshot({ type: 'jpeg', quality: 88 }))
  }
} finally {
  await browser.close()
  server.close()
  server.closeAllConnections()
}
