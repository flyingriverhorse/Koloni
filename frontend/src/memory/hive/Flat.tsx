import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { CellView, Light } from '../places'
import { diamond, flatSpots, hexagon, layout, threadBetween } from './flatComb'
import type { HiveProps } from './Hive'
import { Overlay, type Put } from './Overlay'

/** How big an element is, as the window and what is beside it change. */
function useSize() {
  const box = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState({ width: 700, height: 600 })
  useLayoutEffect(() => {
    const element = box.current!
    const read = () =>
      element.clientWidth && setSize({ width: element.clientWidth, height: element.clientHeight || 600 })
    read()
    if (typeof ResizeObserver === 'undefined') return
    const watch = new ResizeObserver(read)
    watch.observe(element)
    return () => watch.disconnect()
  }, [])
  return { box, ...size }
}

/** The empty comb behind the cells, past every edge. */
function Wax({ comb, count }: { comb: ReturnType<typeof layout>; count: number }) {
  const { r, per, rows, at } = comb
  const places = []
  for (let row = -4; row < rows + 4; row++)
    for (let column = -5; column < per + 5; column++) {
      const taken = row >= 0 && column >= 0 && column < per && row * per + column < count
      if (!taken) places.push(at(row, column))
    }
  return places.map(({ x, y }) => <polygon key={`${x}:${y}`} className="comb-wax" points={hexagon(x, y, r)} />)
}

const lightClass = ({ kind, mark, dim }: Light) =>
  ['comb-light', `comb-${kind}`, mark && `comb-${mark}`, dim && 'comb-dim'].filter(Boolean).join(' ')

function Cell({ view, over, x, y, r }: { view: CellView; over: boolean; x: number; y: number; r: number }) {
  const { count, chosen, dim, bright, lights, level } = view
  const marks = ['comb-cell', !count && 'comb-none', chosen && 'comb-on', over && 'comb-over', dim && 'comb-dim']
  const size = Math.max(2.4, (count > 18 ? 4 : 5) * Math.min(1, r / 80))
  const spots = flatSpots([view], { r, per: 1, rows: 1, at: () => ({ x, y }) }).lights
  return (
    <g className={marks.filter(Boolean).join(' ')}>
      <polygon className="comb-wall" points={hexagon(x, y, r - 1.5)} />
      {count > 0 && (
        <polygon points={hexagon(x, y, r - 3)} fill="url(#comb-glow)" opacity={bright * (0.35 + 0.4 * level)} />
      )}
      {lights.map(light => {
        const [cx, cy] = spots.get(light.id)!.at
        const style = light.kind === 'learned' && !light.mark ? { fillOpacity: light.glow } : undefined
        const r = light.mark ? size + 1.5 : size
        const how = { className: lightClass(light), style }
        return light.kind === 'yours' ? (
          <polygon key={light.id} points={diamond(cx, cy, r * 1.3)} {...how} />
        ) : (
          <circle key={light.id} cx={cx} cy={cy} r={r} {...how} />
        )
      })}
    </g>
  )
}

/** The hive as a flat comb, where there is no graphics card to draw it with: the same cells, lights and lines. */
export function Flat({ cells, threads, titles, chosen, lit, onPick, onPlace }: HiveProps) {
  const { box, width, height } = useSize()
  const comb = useMemo(() => layout(cells.length, width, height), [cells.length, width, height])
  const spots = useMemo(() => flatSpots(cells, comb), [cells, comb])
  const put = useRef<Put>(null)
  const [over, setOver] = useState<string | null>(null)
  useLayoutEffect(() => put.current!(spots), [spots])
  const at = (id: string) => spots.lights.get(id)?.at
  const middle = chosen && at(chosen)
  return (
    <div ref={box} className="hive hive-flat" role="group" aria-label="The hive: a cell for each folder">
      <svg aria-hidden="true" width={width} height={height} viewBox={`0 0 ${width} ${height}`}>
        <defs>
          <radialGradient id="comb-glow" cx=".5" cy=".55" r=".58">
            <stop offset="0" stopOpacity="1" />
            <stop offset=".55" stopOpacity=".45" />
            <stop offset="1" stopOpacity=".08" />
          </radialGradient>
        </defs>
        <Wax comb={comb} count={cells.length} />
        {cells.map((view, i) => (
          <Cell
            key={view.name}
            view={view}
            over={over === view.name}
            r={comb.r}
            {...comb.at(Math.floor(i / comb.per), i % comb.per)}
          />
        ))}
        {threads.map(([from, to]) => {
          const [a, b] = [at(from), at(to)]
          if (!a || !b) return null
          const d = threadBetween(a, b, 8)
          return (
            <g key={`${from} ${to}`}>
              <path className="comb-thread-case" d={d} />
              <path className="comb-thread" pathLength="1" d={d} />
            </g>
          )
        })}
        {middle && <circle className="comb-ring" cx={middle[0]} cy={middle[1]} r="11" />}
      </svg>
      <Overlay
        cells={cells}
        titles={titles}
        chosen={chosen}
        lit={lit}
        put={put}
        onPick={onPick}
        onPlace={onPlace}
        onOver={setOver}
      />
    </div>
  )
}
