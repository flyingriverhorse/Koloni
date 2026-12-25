import { STEP } from './body'
import { clamp } from './shapes'
import { MOST_ZOOM } from './spots'

const { PI, abs, exp, hypot, max } = Math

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
  on: { calm: boolean; ask: () => void; zoomed: (zoom: number) => void; focused: (place: string) => void },
) {
  let drag: { x: number; y: number; moved: boolean } | null = null
  let dragged = false
  const zoomTo = (zoom: number) => {
    turning.toZoom = clamp(zoom, 1, MOST_ZOOM)
    lookAt(turning, turning.toY)
    on.zoomed(turning.toZoom)
    on.ask()
  }
  const step = (way: number) => {
    turning.to = { yaw: (turning.to?.yaw ?? turning.yaw) - way * STEP * 1.5, pitch: turning.pitch }
    on.ask()
  }
  const down = (event: PointerEvent) => {
    dragged = false
    if (event.button || (event.target as Element).closest('.hive-tools')) return
    drag = { x: event.clientX, y: event.clientY, moved: false }
  }
  const move = (event: PointerEvent) => {
    if (!drag) return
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
