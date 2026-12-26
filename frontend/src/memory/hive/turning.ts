import { Euler } from 'three'
import { type Cell, STEP } from './body'
import { clamp } from './shapes'
import { MOST_ZOOM } from './spots'

const { PI, abs, asin, exp, hypot, max, min } = Math

/** How the hive is turned and looked at: where it is, how fast it goes on by itself, and where it is on its way to. */
export function makeTurning() {
  return {
    yaw: -1.9,
    pitch: 0.05,
    speed: { yaw: 0, pitch: 0 },
    to: null as { yaw: number; pitch: number } | null,
    held: false,
    zoom: 1,
    y: 0,
    toZoom: 1,
    toY: 0,
  }
}
export type Turning = ReturnType<typeof makeTurning>

const MOST_PITCH = 0.75
const reach = (turning: Turning) => 2.5 * (1 - 1 / turning.toZoom)

export function lookAt(turning: Turning, y: number) {
  turning.toY = clamp(y, -reach(turning), reach(turning))
}

/** Turns to `yaw` the short way round, and stops there. */
export function turnTo(turning: Turning, yaw: number, pitch: number) {
  const round = Math.round((turning.yaw - yaw) / (2 * PI)) * 2 * PI
  turning.speed = { yaw: 0, pitch: 0 }
  turning.to = { yaw: yaw + round, pitch: clamp(pitch, -0.6, 0.6) }
}

/**
 * Looked at closer, the hive comes round just as far as keeps the nearest of `open` in sight, more with each step
 * closer: however it was turned, one never ends before sealed cells alone. `wide`: the view's width by its height.
 */
export function keepInSight(turning: Turning, open: Pick<Cell, 'turn' | 'size' | 'middle'>[], wide: number) {
  const { toZoom, speed } = turning
  const { yaw, pitch } = turning.to ?? { yaw: turning.yaw + speed.yaw / 0.06, pitch: turning.pitch }
  const [nearest] = open
    .map(({ turn, size, middle }) => {
      const round = (-turn - yaw) % (2 * PI)
      const off = round - Math.round(round / (2 * PI)) * 2 * PI
      const high = middle.clone().applyEuler(new Euler(pitch, -turn, 0)).y - turning.toY
      return { off, high, size, r: hypot(middle.x, middle.z) }
    })
    .sort((a, b) => hypot(a.off * a.r, a.high) - hypot(b.off * b.r, b.high))
  if (!nearest) return
  const { off, high, size, r } = nearest
  // (half of what is seen, as high and as wide, less most of the cell itself)
  const inSight = (half: number) => max(0, half / toZoom - size * 0.8)
  const aside = max(asin(clamp(inSight(3.6 * wide) / r)) * 0.6, PI * (1 - (toZoom - 1) / 0.6))
  if (abs(off) > aside) turnTo(turning, yaw + off - Math.sign(off) * aside, pitch)
  const above = inSight(3.6)
  if (abs(high) > above) lookAt(turning, turning.toY + high - Math.sign(high) * above)
}

/** Where a step to the right (1) or left (-1) ends: a cell and a half on, or, where no open cell would be in sight, before the next one. */
export function stepTo(turning: Turning, open: Pick<Cell, 'turn'>[], way: number): number {
  const yaw = (turning.to?.yaw ?? turning.yaw) - way * STEP * 1.5
  const ahead = open.map(({ turn }) => (((way * (yaw + turn)) % (2 * PI)) + 2 * PI) % (2 * PI))
  const inSight = ahead.some(far => min(far, 2 * PI - far) < 1 / turning.toZoom)
  return inSight || !ahead.length ? yaw : yaw - way * min(...ahead)
}

/** Told how long each frame took, it says so once eight in a row came late: what draws them cannot keep up. */
export function makeLate() {
  let row = 0
  return (took: number): boolean => {
    row = took > 120 ? row + 1 : 0
    if (row < 8) return false
    row = 0
    return true
  }
}

/** The hive let go of turns on and slows down. Whether it still turns. */
export function runOn(turning: Turning): boolean {
  const { speed } = turning
  if (turning.held || abs(speed.yaw) + abs(speed.pitch) <= 0.0004) return false
  turning.yaw += speed.yaw
  turning.pitch = clamp(turning.pitch + speed.pitch, -MOST_PITCH, MOST_PITCH)
  speed.yaw *= 0.94
  speed.pitch *= 0.9
  return true
}

/**
 * Turning and looking closer by mouse, finger and keys. A drag chooses nothing; when close, up and down also looks up
 * and down. On a narrow page the wheel scrolls the page.
 */
export function listen(
  host: HTMLElement,
  turning: Turning,
  on: {
    calm: boolean
    ask: () => void
    /** The cells that are open. */
    open: () => Cell[]
    zoomed: (zoom: number) => void
    closer: () => void
    focused: (place: string) => void
  },
) {
  let drag: { x: number; y: number; moved: boolean } | null = null
  let dragged = false
  const zoomTo = (zoom: number) => {
    const closer = zoom > turning.toZoom
    turning.toZoom = clamp(zoom, 1, MOST_ZOOM)
    lookAt(turning, turning.toY)
    // (never against a drag still in the hand)
    if (closer && !turning.held) on.closer()
    on.zoomed(turning.toZoom)
    on.ask()
  }
  const step = (way: number) => {
    turning.to = { yaw: stepTo(turning, on.open(), way), pitch: turning.pitch }
    if (turning.toZoom > 1.05) on.closer()
    on.ask()
  }
  const down = (event: PointerEvent) => {
    dragged = false
    if (event.button || (event.target as Element).closest('.hive-tools')) return
    drag = { x: event.clientX, y: event.clientY, moved: false }
  }
  const move = (event: PointerEvent) => {
    // (let go of outside the hive, which is not told)
    if (!drag || !event.buttons) return up()
    const [dx, dy] = [event.clientX - drag.x, event.clientY - drag.y]
    if (!drag.moved) {
      if (hypot(dx, dy) < 5) return
      drag.moved = dragged = turning.held = true
      turning.to = null
      host.setPointerCapture(event.pointerId)
      host.classList.add('hive-held')
    }
    const by = 2.6 / max(1, host.clientHeight) / turning.zoom
    if (turning.toZoom > 1.05) lookAt(turning, turning.toY + dy * by * 1.6)
    turning.speed = { yaw: dx * by * 1.25, pitch: dy * by * 0.7 }
    turning.yaw += turning.speed.yaw
    turning.pitch = clamp(turning.pitch + turning.speed.pitch, -MOST_PITCH, MOST_PITCH)
    Object.assign(drag, { x: event.clientX, y: event.clientY })
    on.ask()
  }
  const up = () => {
    if (!drag) return
    if (on.calm) turning.speed = { yaw: 0, pitch: 0 }
    drag = null
    turning.held = false
    host.classList.remove('hive-held')
    on.ask()
  }
  // (Heard before what is under it: the end of a drag is no click.)
  const click = (event: MouseEvent) => {
    if (!dragged) return
    dragged = false
    event.stopPropagation()
    event.preventDefault()
  }
  const wheel = (event: WheelEvent) => {
    if (matchMedia('(max-width: 860px)').matches) return
    event.preventDefault()
    zoomTo(turning.toZoom * exp(-clamp(event.deltaY * (event.deltaMode ? 30 : 1), -160, 160) * 0.0022))
  }
  const key = (event: KeyboardEvent) => {
    const way = { ArrowLeft: -1, ArrowRight: 1 }[event.key]
    if (!way) return
    event.preventDefault()
    step(way)
  }
  const focus = (event: FocusEvent) => {
    const cell = (event.target as Element).closest<HTMLElement>('[data-place]')
    if (cell?.matches(':focus-visible')) on.focused(cell.dataset.place!)
  }
  const stop = new AbortController()
  const { signal } = stop
  host.addEventListener('pointerdown', down, { signal })
  host.addEventListener('pointermove', move, { signal })
  host.addEventListener('pointerup', up, { signal })
  host.addEventListener('pointercancel', up, { signal })
  host.addEventListener('keydown', key, { signal })
  host.addEventListener('focusin', focus, { signal })
  host.addEventListener('wheel', wheel, { signal, passive: false })
  host.addEventListener('click', click, { signal, capture: true })
  return {
    step,
    /** Closer (1) or further (-1). */
    zoom: (way: number) => zoomTo(turning.toZoom * 1.45 ** way),
    stop: () => stop.abort(),
  }
}
