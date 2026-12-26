import { Color, Euler, type Group, Matrix4, Quaternion, Vector3 } from 'three'
import type { CellView, Light } from '../places'
import { CELLS, type Cell, SEATS } from './body'
import { LAMPS, type Lamps, makeLamps } from './materials'
import { makeCells, makeEnds, makeFrame, makeLights } from './parts'
import { clamp } from './shapes'
import type { Spots } from './spots'
import { makeStage } from './stage'
import { makeThreads } from './threads'
import { keepInSight, listen, lookAt, makeLate, makeTurning, runOn, type Turning, turnTo } from './turning'

const { sin, cos, min, max, abs, hypot } = Math

/** What the hive shows now: its cells, and the chosen sentence with each of those it goes with. */
export interface Shown {
  cells: CellView[]
  threads: [string, string][]
}

/** A cell as it stands at this moment, on its way to how its folder is. */
interface Live {
  cell: Cell
  view: CellView | null
  out: number
  lit: number
  level: number
  open: number
  base: Matrix4
}
/** A light likewise: how far it has risen, and how big it is. */
interface Bead {
  up: number
  big: number
}
interface Shining {
  light: Light
  at: Vector3
  cell: Cell
}

/** Brings numbers nearer to where they go, a frame at a time; `more` once one is not there yet. */
class Ease {
  more = false
  readonly pace: number
  readonly calm: boolean
  constructor(pace: number, calm: boolean) {
    this.pace = pace
    this.calm = calm
  }
  near<K extends string>(one: Record<K, number>, key: K, to: number, pace = this.pace) {
    const way = to - one[key]
    if (this.calm || abs(way) < 0.0015) one[key] = to
    else {
      one[key] += way * pace
      this.more = true
    }
  }
}

/** What colour each light has: of what kind it is, and how new. As tokens.css has them (`--light-…`), for this light. */
function makeColours(dark: boolean) {
  const [fresh, old] = [new Color(dark ? '#ffc23d' : '#ffdc73'), new Color(dark ? '#d9780c' : '#ffbb45')]
  const kinds = {
    look: new Color('#ff4a1c'),
    yours: new Color('#fff3da'),
    away: new Color(dark ? '#7f8aa3' : '#8b8271'),
  }
  const marked = new Color('#ffd766')
  const now = new Color()
  return ({ kind, mark, glow, dim }: Light) => {
    if (kind !== 'learned') now.copy(kinds[kind])
    else if (mark) now.copy(marked)
    else now.copy(old).lerp(fresh, glow ** 1.4)
    return dim ? now.multiplyScalar(dark ? 0.42 : 0.86) : now
  }
}

/** How big a light is, in a cell with so many. */
const sizeIn = (count: number) => (count > 24 ? 0.056 : count > 9 ? 0.07 : count > 2 ? 0.088 : 0.115)
const RISEN = { chosen: 0.6, near: 0.32 }
const BIG = { chosen: 0.15, near: 0.115 }

/** A number that is always the same for a sentence: how its light lies. */
const lieOf = (id: string) => [...id].reduce((sum, letter) => (sum * 31 + letter.charCodeAt(0)) % 997, 7)

/** How lit the wax of a cell is. */
function litOf(view: CellView | null, chosen: boolean): number {
  if (!view) return 0.03
  if (!view.count) return 0
  return (view.dim ? 0.05 : 0.16 + 0.34 * view.bright) * (chosen && !view.chosen ? 0.5 : 1)
}

/** The cells and the lights in them, eased to what is shown. */
function makeBody(hive: Group, dark: boolean, lamps: Lamps, most: number) {
  const cells = makeCells(hive, dark, lamps)
  makeEnds(hive, dark)
  const lights = makeLights(hive, dark, most)
  const frame = makeFrame(hive, dark)
  const colourOf = makeColours(dark)
  const live: Live[] = CELLS.map(cell => ({ cell, view: null, out: 0, lit: 0, level: 0, open: 0, base: new Matrix4() }))
  const beads = new Map<string, Bead>()
  const [m, turned, lie, size] = [new Matrix4(), new Quaternion(), new Euler(), new Vector3()]
  let born = 0
  let over: string | null = null

  const stand = (one: Live, ease: Ease, now: number, chosen: boolean) => {
    const { view, cell } = one
    const aside = view && over === view.name ? 0.15 : 0
    ease.near(one, 'out', view?.chosen ? 0.46 : aside)
    ease.near(one, 'lit', litOf(view, chosen))
    ease.near(one, 'open', view ? 1 : 0)
    // (The honey rises first where one looks.)
    if (now >= born + (1 - cell.out.z) * 260) ease.near(one, 'level', view?.level ?? 0, ease.pace * 0.5)
    else ease.more = true
    const level = -0.36 + one.level * 0.62
    one.base = cells.set(cell, { out: one.out, lit: one.lit, level, open: one.open, honey: !!view?.count })
    return level
  }
  const shine = ({ view, cell, base, level: full }: Live, level: number, ease: Ease): Shining[] => {
    if (!view) return []
    const shown = min(1, full / (view.level * 0.75 || 1))
    return view.lights.map(light => {
      const bead = beads.get(light.id) ?? { up: 0, big: 0.05 }
      beads.set(light.id, bead)
      ease.near(bead, 'up', light.mark ? RISEN[light.mark] : 0)
      ease.near(bead, 'big', light.mark ? BIG[light.mark] : sizeIn(view.count))
      const z = level + 0.035 + bead.up
      const at = new Vector3(light.x * (1 + z * cell.wide[0]), light.y * (1 + z * cell.wide[1]), z)
      const n = lieOf(light.id)
      // (a diamond stands on its corner)
      const spin = light.kind === 'yours' ? 0 : n * 1.3
      turned.setFromEuler(lie.set(sin(n * 7.3) * 0.22, cos(n * 3.1) * 0.22, spin))
      size.setScalar(max(1e-3, bead.big * shown))
      lights.put(light.kind, m.compose(at, turned, size).premultiply(base), colourOf(light))
      return { light, at: at.applyMatrix4(base), cell }
    })
  }
  return {
    live,
    fill(views: CellView[], wake: boolean, now: number) {
      if (wake) born = now
      for (const one of live) one.view = null
      views.forEach((view, i) => (live[SEATS[i]].view = view))
      const here = new Set(views.flatMap(view => view.lights.map(light => light.id)))
      for (const id of beads.keys()) if (!here.has(id)) beads.delete(id)
    },
    lift: (name: string | null) => {
      over = name
    },
    move(ease: Ease, now: number): Shining[] {
      const chosen = live.some(({ view }) => view?.chosen || view?.lights.some(light => light.mark))
      lights.clear()
      const shining = live.flatMap(one => shine(one, stand(one, ease, now, chosen), ease))
      cells.done()
      lights.done()
      const at = live.find(({ view }) => view?.chosen)
      frame(at?.cell ?? null, at?.base)
      return shining
    },
  }
}

/** The chosen light, and those it goes with, throw light on the honey round them. */
function throwLight({ lampAt, lampLight }: Lamps, shining: Shining[]) {
  const marked = shining.filter(({ light }) => light.mark).slice(0, LAMPS)
  lampAt.value.forEach((lamp, i) => {
    const one = marked[i]
    if (!one) return lamp.set(0, 0, -50, 1)
    const at = one.at.clone().addScaledVector(one.cell.out, 0.12)
    const chosen = one.light.mark === 'chosen'
    lampLight.value[i].set(chosen ? '#ffb347' : '#3d9dff').multiplyScalar(chosen ? 0.9 : 0.5)
    lamp.set(at.x, at.y, at.z, 9)
  })
}

/** Turns, and comes nearer, by a frame. */
function turnOn(turning: Turning, ease: Ease) {
  const { to } = turning
  if (to) {
    ease.near(turning, 'yaw', to.yaw, ease.pace * 0.5)
    ease.near(turning, 'pitch', to.pitch, ease.pace * 0.5)
    if (turning.yaw === to.yaw && turning.pitch === to.pitch) turning.to = null
  } else if (runOn(turning)) ease.more = true
  ease.near(turning, 'zoom', turning.toZoom, ease.pace * 0.7)
  ease.near(turning, 'y', turning.toY, ease.pace * (turning.held ? 1 : 0.6))
}

/**
 * The hive one turns by hand, in `host`, on a context that is there already. It draws only while something moves, so
 * a still one costs nothing, nor one in a tab out of sight. `onDrawn` is told after each frame where on the page each
 * cell and light stands.
 */
export function startHive(
  host: HTMLElement,
  canvas: HTMLCanvasElement,
  context: WebGL2RenderingContext,
  most: number,
  on: {
    dark: boolean
    calm: boolean
    onZoomed: (zoom: number) => void
    onDrawn: (spots: Spots) => void
    /** Too slow, also with less to draw. */
    onSlow: () => void
  },
) {
  const { dark, calm } = on
  const stage = makeStage(host, canvas, context, dark)
  const { hive, camera } = stage
  const lamps = makeLamps()
  const body = makeBody(hive, dark, lamps, most)
  const threads = makeThreads(hive, dark)
  const turning = makeTurning()
  let [frame, last, seen, woken, lighter] = [0, 0, false, false, false]
  const late = makeLate()
  let chosen: string | null = null

  const ask = () => {
    frame ||= requestAnimationFrame(draw)
  }
  function draw(now: number) {
    frame = 0
    if (!seen) return
    const ease = new Ease(calm ? 1 : clamp(((now - (last || now - 16)) / 1000) * 9, 0.12), calm)
    if (late(last && now - last)) {
      if (lighter) return on.onSlow()
      lighter = true
      stage.lighten()
    }
    last = now
    turnOn(turning, ease)
    camera.zoom = turning.zoom
    camera.position.y = 0.35 + turning.y
    camera.lookAt(0, turning.y - 0.02, 0)
    camera.updateProjectionMatrix()
    hive.rotation.set(turning.pitch, turning.yaw, 0)
    const shining = body.move(ease, now)
    throwLight(lamps, shining)
    const at = new Map(shining.map(({ light, at }) => [light.id, at]))
    if (threads.lay(at, now, 0.024 / turning.zoom ** 0.75, calm)) ease.more = true
    camera.updateMatrixWorld()
    hive.updateMatrixWorld(true)
    stage.draw()
    on.onDrawn(spotsOf(shining))
    if (ease.more) ask()
    else last = 0
  }

  /** Where a point of the hive is seen on the page; and how much a side of it is turned to the eye, from -1 to 1. */
  const seenAt = (p: Vector3): [number, number] => {
    const { x, y } = p.clone().applyMatrix4(hive.matrixWorld).project(camera)
    return [((x + 1) / 2) * host.clientWidth, ((1 - y) / 2) * host.clientHeight]
  }
  const facing = (out: Vector3, at: Vector3) => {
    const eye = at.clone().applyMatrix4(hive.matrixWorld).sub(camera.position).normalize().negate()
    return out.clone().transformDirection(hive.matrixWorld).dot(eye)
  }
  const spotsOf = (shining: Shining[]): Spots => ({
    lights: new Map(shining.map(({ light, at, cell }) => [light.id, { at: seenAt(at), facing: facing(cell.out, at) }])),
    cells: new Map(
      body.live.flatMap(({ view, cell, base }) => {
        if (!view) return []
        const of = (x: number, y: number, z: number) => seenAt(new Vector3(x, y, z).applyMatrix4(base))
        const [middle, side, top] = [of(0, 0, 0.2), of(0.72, 0, 0.2), of(0, 0.72, 0.2)]
        const far = ([x, y]: [number, number]) => max(1, hypot(x - middle[0], y - middle[1]))
        const wide = far(side)
        const size = clamp(wide * (wide > 60 ? 0.22 : 0.27), 11, 17)
        const spot = { middle, name: of(0, 0.56, 0.3), count: of(0, -0.66, 0.42), wide, high: far(top), size }
        return [[view.name, { ...spot, facing: facing(cell.out, cell.middle) }] as const]
      }),
    ),
  })

  const face = (name: string) => {
    const cell = body.live.find(({ view }) => view?.name === name)?.cell
    if (!cell) return
    turnTo(turning, -cell.turn, Math.asin(cell.out.y) * 0.75)
    const { pitch, yaw } = turning.to!
    lookAt(turning, cell.middle.clone().applyEuler(new Euler(pitch, yaw, 0)).y)
    ask()
  }
  const open = () => body.live.filter(({ view }) => view).map(({ cell }) => cell)
  const closer = () => {
    keepInSight(turning, open(), host.clientWidth / host.clientHeight)
  }
  const hands = listen(host, turning, { calm, ask, open, zoomed: on.onZoomed, closer, focused: face })
  const watch = new ResizeObserver(() => {
    seen = stage.fit()
    if (seen) ask()
  })
  watch.observe(host)

  return {
    show({ cells, threads: wanted }: Shown) {
      const now = performance.now()
      body.fill(cells, !woken, now)
      if (!woken) {
        woken = true
        if (calm) turning.yaw = 0
        turning.to = { yaw: 0, pitch: 0.06 }
      }
      threads.show(wanted, now)
      const at = cells.find(cell => cell.chosen)
      const key = at ? `${at.name}:${at.lights.find(light => light.mark === 'chosen')?.id ?? ''}` : null
      if (at && key !== chosen) face(at.name)
      chosen = key
      ask()
    },
    /** The cell pointed at comes forward a little. */
    lift(name: string | null) {
      body.lift(name)
      ask()
    },
    step: hands.step,
    zoom: hands.zoom,
    stop() {
      watch.disconnect()
      cancelAnimationFrame(frame)
      hands.stop()
      stage.dispose()
    },
  }
}
export type Solid = ReturnType<typeof startHive>
