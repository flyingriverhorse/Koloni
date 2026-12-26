import { type KeyboardEvent, memo, useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import type { MemoryRecord } from '../api/types'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import {
  cellAt,
  type CellKind,
  type CombLayout,
  daysOld,
  hexagon,
  honey,
  kindOf,
  labelLines,
  layout,
} from './combLayout'

/** The honey's rise at the load, with its longest delay: after it nothing moves by itself. */
const RISE_MS = 1700

const GIVEN =
  'At the start of an answer the Orchestrator is given all you wrote and the agents’ newest, up to a hundred sentences; another agent gets those whose subject its work names; any agent can look the rest up. They are information to an agent, never your permission. One whose file changed since is given to no agent at its start until you look; an agent that looks it up still finds it, marked.'

/** How wide an element is, as the window and what is beside it change. */
function useWidth(first: number) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(first)
  useLayoutEffect(() => {
    const element = box.current
    if (!element) return
    const read = () => element.clientWidth && setWidth(element.clientWidth)
    read()
    if (typeof ResizeObserver === 'undefined') return
    const watch = new ResizeObserver(read)
    watch.observe(element)
    return () => watch.disconnect()
  }, [])
  return { box, width }
}

/** The empty comb behind the cells, a cell past each edge. */
function Wax({ comb, filled }: { comb: CombLayout; filled: number }) {
  const places = []
  for (let row = -1; row <= comb.rows; row++)
    for (let column = -1; column <= comb.per; column++) {
      const inside = row >= 0 && column >= 0 && column < comb.per && row * comb.per + column < filled
      if (!inside) places.push(comb.at(row, column))
    }
  return places.map(({ x, y }) => <polygon key={`${x}:${y}`} className="comb-wax" points={hexagon(x, y, comb.r)} />)
}

/** The honey in one cell, its light at the top. */
function Honey({ x, y, r, fill, delay }: { x: number; y: number; r: number; fill: string; delay: number }) {
  const clip = useId()
  return (
    <>
      <clipPath id={clip}>
        <polygon points={hexagon(x, y, r - Math.min(4, r / 6))} />
      </clipPath>
      <g clipPath={`url(#${clip})`}>
        <g className="comb-honey" style={{ animationDelay: `${delay}ms` }}>
          <rect x={x - r} y={y - r} width={2 * r} height={2 * r} fill={fill} />
          <path
            className="comb-light"
            d={`M${x - r} ${y - r * 0.45} Q${x - r * 0.4} ${y - r * 0.72} ${x} ${y - r * 0.5} T${x + r} ${y - r * 0.55} V${y - r} H${x - r}Z`}
          />
        </g>
      </g>
    </>
  )
}

/** A subject in the middle of its cell. */
function Label({ about, x, y, r }: { about: string | null; x: number; y: number; r: number }) {
  const lines = labelLines(about, r)
  const high = r > 50 ? 16 : 13
  return lines.map((line, at) => (
    <text key={at} className={r > 50 ? undefined : 'comb-small'} x={x} y={y + 5 + (at - (lines.length - 1) / 2) * high}>
      {line}
    </text>
  ))
}

const filled = (kind: CellKind) => kind === 'learned' || kind === 'yours'

interface Props {
  /** The sentences, newest first: as many of them are drawn as fit. */
  records: MemoryRecord[]
  /** Those the search leaves out are dimmed, and have no row to open. */
  hit: (record: MemoryRecord) => boolean
  /** With a row open, those not connected to it are dimmed too. */
  near: (record: MemoryRecord) => boolean
  /** The one whose row is open, the one whose row is pointed at, and the one being removed. */
  open: string | null
  lit: string | null
  gone: string | null
  now: number
  onPick: (id: string) => void
}

/**
 * What the project knows at a glance: a cell for each sentence, its subject in it. The list under it says the same in
 * words; the comb is one stop of the Tab key, its cells reached by the arrows.
 */
export const Comb = memo(function Comb({ records, hit, near, open, lit, gone, now, onPick }: Props) {
  const { box, width } = useWidth(1120)
  const comb = layout(records.length, width)
  const [still, setStill] = useState(false)
  useEffect(() => {
    const over = setTimeout(() => setStill(true), RISE_MS)
    return () => clearTimeout(over)
  }, [])
  const [at, setAt] = useState(0)
  const stop = Math.min(at, comb.drawn - 1)
  // (A dimmed one has no row to open.)
  const pick = (record: MemoryRecord) => hit(record) && onPick(record.id)
  const onKey = (event: KeyboardEvent<SVGGElement>, index: number) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      pick(records[index])
      return
    }
    const to = cellAt(event.key, index, comb.drawn, comb.per)
    if (to === null) return
    event.preventDefault()
    setAt(to)
    box.current?.querySelectorAll<SVGGElement>('.comb-cell')[to]?.focus()
  }
  const cell = (record: MemoryRecord, index: number) => {
    const [row, column] = [Math.floor(index / comb.per), index % comb.per]
    const { x, y } = comb.at(row, column)
    const kind = kindOf(record)
    const marks = [
      (open === record.id || lit === record.id) && 'comb-on',
      gone === record.id && 'comb-gone',
      !(near(record) || lit === record.id) && 'comb-off',
    ]
    return (
      <g
        key={record.id}
        className={['comb-cell', `comb-${kind}`, ...marks].filter(Boolean).join(' ')}
        role="button"
        aria-label={record.text}
        aria-pressed={open === record.id}
        aria-disabled={!hit(record)}
        tabIndex={index === stop ? 0 : -1}
        onFocus={() => setAt(index)}
        onClick={() => pick(record)}
        onKeyDown={event => onKey(event, index)}
      >
        <title>{record.about ? `${record.about}: ${record.text}` : record.text}</title>
        <polygon className="comb-ground" points={hexagon(x, y, comb.r)} />
        {filled(kind) && (
          <Honey
            x={x}
            y={y}
            r={comb.r}
            fill={honey(daysOld(record.observed_at, now))}
            delay={Math.min(700, (row * 3 + column) * 32)}
          />
        )}
        <polygon className="comb-wall" points={hexagon(x, y, comb.r - 1)} />
        {kind === 'yours' && <polygon className="comb-lid" points={hexagon(x, y, comb.r - Math.min(8, comb.r / 4))} />}
        <Label about={record.about} x={x} y={y} r={comb.r} />
      </g>
    )
  }
  return (
    <>
      <div ref={box} className="memory-comb">
        <svg
          role="group"
          aria-label="The comb: a cell for each sentence"
          className={still ? 'comb-still' : undefined}
          width={width}
          height={comb.height}
          viewBox={`0 0 ${width} ${comb.height}`}
        >
          <Wax comb={comb} filled={comb.drawn} />
          {records.slice(0, comb.drawn).map(cell)}
        </svg>
      </div>
      <div className="memory-under-comb">
        <CombLegend older={records.length - comb.drawn} />
        <Hint doc={GUIDE.memoryKinds}>{GIVEN}</Hint>
      </div>
    </>
  )
})

/** One sentence's cell beside its words, or in the legend: the words say the same. */
export function CellMark({ kind, days }: { kind: CellKind; days: number }) {
  return (
    <svg className={`comb-mark comb-${kind}`} viewBox="0 0 30 34" aria-hidden="true">
      <polygon className="comb-wall" points={hexagon(15, 17, 15)} fill={filled(kind) ? honey(days) : 'none'} />
      {kind === 'yours' && <polygon className="comb-lid" points={hexagon(15, 17, 9.5)} />}
    </svg>
  )
}

const LEGEND: [string, CellKind, number][] = [
  ['Learned lately', 'learned', 0],
  ['Learned long ago', 'learned', 30],
  ['Written by you', 'yours', 8],
  ['Not given at the start until you look', 'look', 0],
]

/** What the cells say, in words. */
function CombLegend({ older }: { older: number }) {
  return (
    <p className="comb-legend">
      {LEGEND.map(([words, kind, days]) => (
        <span key={words}>
          <CellMark kind={kind} days={days} />
          {words}
        </span>
      ))}
      {older > 0 && <span>and {older} older, in the list</span>}
    </p>
  )
}
