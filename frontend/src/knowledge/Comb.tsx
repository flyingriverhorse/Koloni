import {
  type CSSProperties,
  Fragment,
  type KeyboardEvent,
  type PointerEvent,
  type RefObject,
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from 'react'
import { Bee } from '../tools/Flower'
import {
  type Box,
  CLOSEST,
  FURTHEST,
  HEXAGON,
  type Point,
  TALL,
  type View,
  fitted,
  held,
  nextTo,
  placesOf,
  shown,
  sizeOf,
  stackedOf,
  stepOf,
  tallOf,
  zoomed,
} from './cells'
import type { Standing } from './fresh'
import { KINDS, type Kind } from './kind'

export interface CombCell {
  id: string
  name: string
  kind: Kind
  standing: Standing
  /** Learned once: its honey stands while it is read again. */
  learned: boolean
  /** Its line under the name, and the whole of it for a screen reader. */
  said: string
  label: string
}

/** How full of honey: whole when learned, about half when its source has changed since. Never a number of its own. */
const fullOf = ({ learned, standing }: CombCell) => (!learned ? 0 : standing === 'changed' ? 0.42 : 1)

/** One source as a cell. */
function SourceCell({
  cell,
  place,
  size,
  chosen,
  stop,
  onChoose,
  onSeen,
}: {
  cell: CombCell
  place: Point
  size: number
  chosen: boolean
  /** The comb's one stop of the Tab key: the arrows go on from it. */
  stop: boolean
  onChoose: () => void
  onSeen: () => void
}) {
  const clip = useId()
  const { icon: Mark } = KINDS[cell.kind]
  const full = fullOf(cell)
  const top = 115.47 * (1 - full)
  return (
    <button
      type="button"
      className={`source-cell${cell.standing === 'new' ? ' source-cell-off' : ''}`}
      style={{ left: place.x - size / 2, top: place.y - (size * TALL) / 2, width: size, height: size * TALL }}
      tabIndex={stop ? 0 : -1}
      aria-pressed={chosen}
      aria-label={cell.label}
      onClick={onChoose}
      onFocus={onSeen}
    >
      <svg className="source-cell-wall" viewBox="0 0 100 115.47" aria-hidden="true">
        <clipPath id={clip}>
          <path d={HEXAGON} />
        </clipPath>
        <path className="source-focus" d={HEXAGON} />
        <path className="source-wax" d={HEXAGON} />
        {full > 0 && (
          <path
            className="source-honey"
            clipPath={`url(#${clip})`}
            d={`M0 ${top}${full < 1 ? 'q25 -7 50 0t50 0' : 'h100'}V116H0Z`}
          />
        )}
        <path className="source-rim" d={HEXAGON} />
        {cell.standing !== 'new' && <path className="source-glint" d="M9 36.5v22" />}
      </svg>
      {cell.standing === 'learning' ? <Bee /> : <Mark className="source-mark" aria-hidden="true" />}
      <span className="source-name" title={cell.name}>
        {/* (An address breaks after a dot or a slash, not in a word.) */}
        {cell.name.split(/(?<=[./_-])/).map((part, at) => (
          <Fragment key={at}>
            {part}
            <wbr />
          </Fragment>
        ))}
      </span>
      <span className="source-said">{cell.said}</span>
    </button>
  )
}

/** The empty cells behind, one pattern that is pulled and zoomed with the comb: it never ends. */
function EmptyCells({ view, size, box }: { view: View; size: number; box: Box }) {
  const id = useId()
  const { across, down } = stepOf(size)
  const corners = [
    [0, 0],
    [across, 0],
    [across / 2, down],
    [0, down * 2],
    [across, down * 2],
  ]
  return (
    <svg className="source-empty-cells" aria-hidden="true">
      <pattern
        id={id}
        patternUnits="userSpaceOnUse"
        width={across}
        height={down * 2}
        patternTransform={`translate(${box.width / 2 + view.x} ${box.height / 2 + view.y}) scale(${view.z})`}
      >
        {corners.map(([x, y]) => (
          <path
            key={`${x} ${y}`}
            d={HEXAGON}
            transform={`translate(${x - size / 2} ${y - (size * TALL) / 2}) scale(${size / 100})`}
          />
        ))}
      </pattern>
      <rect width="100%" height="100%" fill={`url(#${id})`} />
    </svg>
  )
}

/** Pulled by the mouse or a finger: a press that moves less than this chooses a cell. */
const PULLED = 5

/** Whether the page scrolls under the comb: sources.css says so by the comb's touch-action. */
const isStacked = (pile: HTMLElement) => getComputedStyle(pile).touchAction === 'pan-y'

/** The comb's place in its box: every cell in sight until the person has moved it, then as they left it. */
function useView(pile: RefObject<HTMLDivElement | null>, count: number, chosen: number) {
  const [view, setView] = useState<View & { eased?: boolean }>({ x: 0, y: 0, z: 1 })
  const [box, setBox] = useState<Box>({ width: 0, height: 0 })
  const [moved, setMoved] = useState(false)
  const stackedIn = box.stacked ? box.width : null
  const places = useMemo(() => (stackedIn === null ? placesOf(count) : stackedOf(count, stackedIn)), [count, stackedIn])
  // What a listener or an observer made once reads: as it stands now.
  const now = useRef({ places, chosen, moved, box, view })
  useLayoutEffect(() => {
    now.current = { places, chosen, moved, box, view }
  })

  useLayoutEffect(() => {
    const el = pile.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const read = () => {
      const size = { width: el.clientWidth, height: el.clientHeight, stacked: isStacked(el) }
      if (!size.width || !size.height) return // (its tab is not shown)
      setBox(size)
      const at = now.current
      setView(was => (at.moved ? held(was, at.places) : fitted(at.places, size, at.chosen)))
    }
    read()
    const watch = new ResizeObserver(read)
    watch.observe(el)
    return () => watch.disconnect()
  }, [pile])

  // One more cell, or one less: all in sight again, unless the person moved the comb.
  useLayoutEffect(() => {
    const at = now.current
    if (at.box.width) setView(was => (at.moved ? held(was, places) : fitted(places, at.box, at.chosen)))
  }, [places])

  const see = (at: number) => {
    const { box: size, places: all } = now.current
    if (size.width) setView(was => ({ ...shown(was, at, all, size), eased: true }))
  }
  // Chosen, by a press or from elsewhere (a source just added, a chat's link): into sight.
  useEffect(() => see(chosen), [chosen, places])

  const move = useCallback((to: (was: View) => View, eased = false) => {
    setMoved(true)
    setView(was => ({ ...to(was), eased }))
  }, [])
  // (Stacked, the box has the height of every cell: only sideways is there more of them to pull into it.)
  return { places, view: box.stacked ? { ...view, y: 0 } : view, box, see, move, now }
}

/** What KOLONİ has learned, a cell for each source: pulled about, zoomed with the wheel, one chosen. */
export function Comb({
  cells,
  chosen,
  onChoose,
  empty,
}: {
  /** The oldest first: it stands in the middle, so a new one moves none. */
  cells: CombCell[]
  chosen: string
  onChoose: (id: string) => void
  /** No source at all yet: said in the comb. */
  empty: boolean
}) {
  const pile = useRef<HTMLDivElement>(null)
  const size = sizeOf(cells.length)
  const at = cells.findIndex(cell => cell.id === chosen)
  const { places, view, box, see, move, now } = useView(pile, cells.length, at)
  // Where the focus is in the comb; null: not in it.
  const [focused, setFocused] = useState<number | null>(null)
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (focused === null || event.altKey || event.ctrlKey || event.metaKey || !event.key.startsWith('Arrow')) return
    event.preventDefault()
    const to = nextTo(places, focused, event.key)
    if (to !== null) event.currentTarget.querySelectorAll<HTMLElement>('.source-cell')[to].focus()
  }

  // (Not React's onWheel: it is told too late to hold the page still.)
  useEffect(() => {
    const el = pile.current!
    const zoom = (event: WheelEvent) => {
      const by = Math.exp(-Math.max(-160, Math.min(160, event.deltaY * (event.deltaMode ? 30 : 1))) * 0.0016)
      const { view: was, places: all } = now.current
      // The browser's own zoom, a turn sideways, one that would change nothing, and one where the page
      // scrolls under the comb are the page's.
      if (event.ctrlKey || zoomed(was, by, all).z === was.z || isStacked(el)) return
      event.preventDefault()
      const on = el.getBoundingClientRect()
      const about = { x: event.clientX - on.left - on.width / 2, y: event.clientY - on.top - on.height / 2 }
      move(last => zoomed(last, by, now.current.places, about))
    }
    el.addEventListener('wheel', zoom, { passive: false })
    return () => el.removeEventListener('wheel', zoom)
  }, [move, now])

  const pull = useRef<{ id: number; from: Point; view: View } | null>(null)
  const [pulling, setPulling] = useState(false)
  // A press that ended a pull is no choice; the keyboard's (no press at all) always is.
  const pulled = useRef(false)
  const onPointerDown = (event: PointerEvent) => {
    if (event.button !== 0 || pull.current) return
    pulled.current = false
    pull.current = { id: event.pointerId, from: { x: event.clientX, y: event.clientY }, view }
  }
  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    const by = pull.current
    if (!by || by.id !== event.pointerId) return
    // (Let go where it was not told: over another window, or as a menu opened.)
    if (!event.buttons) {
      pulled.current = false
      return onPointerEnd(event)
    }
    const [x, y] = [event.clientX - by.from.x, event.clientY - by.from.y]
    if (!pulled.current && Math.hypot(x, y) < PULLED) return
    if (!pulled.current) {
      pulled.current = true
      setPulling(true)
      event.currentTarget.setPointerCapture?.(event.pointerId)
    }
    move(was => held({ x: by.view.x + x, y: by.view.y + y, z: was.z }, places))
  }
  const onPointerEnd = (event: PointerEvent) => {
    if (pull.current?.id !== event.pointerId) return
    pull.current = null
    setPulling(false)
  }
  const nearer = (by: number) => move(was => zoomed(was, by, places), true)
  // (The cell with the focus may be gone: the stop is the chosen one's again.)
  const stop = focused !== null && focused < cells.length ? focused : at
  const tall = box.stacked ? ({ '--comb-tall': `${tallOf(places, view.z)}px` } as CSSProperties) : undefined
  return (
    <div className="source-desk" style={tall}>
      <div
        ref={pile}
        role="group"
        aria-label="What KOLONİ has learned"
        className={`source-pile${pulling ? ' source-pulling' : ''}`}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerEnd}
        onPointerCancel={onPointerEnd}
        onKeyDown={onKeyDown}
        onBlur={event => !event.currentTarget.contains(event.relatedTarget) && setFocused(null)}
        onClickCapture={event => {
          if (pulled.current && event.detail > 0) event.stopPropagation()
        }}
      >
        <EmptyCells view={view} size={size} box={box} />
        <div
          className={`source-comb${view.eased ? ' source-eased' : ''}${size < 142 ? ' source-comb-many' : ''}`}
          style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.z})` }}
        >
          {cells.map((cell, index) => (
            <SourceCell
              key={cell.id}
              cell={cell}
              place={places[index]}
              size={size}
              chosen={cell.id === chosen}
              stop={index === stop}
              onChoose={() => onChoose(cell.id)}
              onSeen={() => {
                setFocused(index)
                if (!pull.current) see(index)
              }}
            />
          ))}
        </div>
      </div>
      {empty ? (
        <p className="source-none">
          <b>Nothing learned yet</b>
          Write a site or a folder above, or say it in a chat.
        </p>
      ) : (
        <span className="source-tip">Drag to move, scroll to zoom</span>
      )}
      <div className="source-zoom">
        <button type="button" aria-label="Closer" disabled={view.z >= CLOSEST} onClick={() => nearer(1.25)}>
          +
        </button>
        <button type="button" aria-label="Further" disabled={view.z <= FURTHEST} onClick={() => nearer(0.8)}>
          −
        </button>
      </div>
    </div>
  )
}
