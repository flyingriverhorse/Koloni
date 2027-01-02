import type { Node, NodeProps } from '@xyflow/react'
import { type KeyboardEvent, type PointerEvent, useEffect, useId, useMemo, useRef, useState } from 'react'
import { api } from '../api/client'
import type { CanvasChart, CanvasReading } from '../api/types'
import { clock } from '../views/views'
import { H, W, drawnLine, laidOut, said } from './chartLine'
import { calledChart } from './drawn'
import { Around, type DrawnData } from './DrawnNodes'
import './drawnChart.css'

/** Between two looks at a chart's file, while it is on the page. */
const EVERY = 2_000
/** A series is known by its dashes as well as by its colour. */
const DASHES = [undefined, '7 4', '2 4', '10 3 2 3']
const NONE = 'no number'

interface Drawn {
  chart: CanvasChart
  rows: CanvasReading['rows']
}

const asSaid = (value: number | string | null | undefined) =>
  typeof value === 'number' ? said(value) : (value ?? NONE)
/** Which row it is: by the chart's x, or its number in the file. */
const rowName = ({ x }: CanvasChart, row: CanvasReading['rows'][number]) =>
  x && typeof row[0] === 'string' ? row[0] : `${x ?? 'row'} ${asSaid(row[0]).replaceAll(',', '')}`
/** A column's newest number, and the row it stands in. */
const newest = (rows: Drawn['rows'], n: number) => rows.findLast(row => row[n + 1] !== null)

/** What a line chart says to one who does not see it; each point is read with the arrow keys. */
const inWords = ({ chart, rows }: Drawn) =>
  chart.y
    .map((name, n) => {
      const all = rows.map(row => row[n + 1]).filter(one => typeof one === 'number')
      if (all.length === 0) return `${name}: ${NONE}.`
      const [least, most] = [Math.min(...all), Math.max(...all)]
      return `${name}: first ${said(all[0])}, last ${said(all[all.length - 1])}, least ${said(least)}, most ${said(most)}.`
    })
    .join(' ')

function Lines({ chart, rows }: Drawn) {
  const room = useRef<HTMLDivElement>(null)
  const [[width, height], setSize] = useState([W, H])
  // (Drawn as large as its box: stretched, its letters and lines would grow with it.)
  useEffect(() => {
    const el = room.current!
    const watch = new ResizeObserver(() => setSize([el.clientWidth || W, el.clientHeight || H]))
    watch.observe(el)
    return () => watch.disconnect()
  }, [])
  const series = chart.y.length
  const inPlot = useId()
  const { plot, off, x, points, xMarks, yMarks } = useMemo(
    () => laidOut(rows, series, width, height),
    [rows, series, width, height],
  )
  const [picked, setPicked] = useState<number | null>(null)
  const last = rows.length - 1
  const at = picked === null ? null : Math.min(picked, last)
  const row = rows[at ?? last]
  const read = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    const here = ((event.clientX - box.left) / box.width) * width
    const far = x.map(one => (one === null ? Infinity : Math.abs(one - here)))
    setPicked(far.indexOf(Math.min(...far)))
  }
  const key = (event: KeyboardEvent) => {
    const now = at ?? last
    const to = { ArrowLeft: now - 1, ArrowRight: now + 1, Home: 0, End: last }[event.key]
    if (to === undefined) return
    // (Else the arrow keys would move the chart itself.)
    event.preventDefault()
    event.stopPropagation()
    setPicked(Math.max(0, Math.min(last, to)))
  }
  return (
    <>
      <p className="visually-hidden">{inWords({ chart, rows })}</p>
      {/* (Each line's name, and its number where one looks: the newest where nobody does.) */}
      <div className="chart-key">
        {chart.y.map((name, n) => (
          <span key={n} className={`chart-series chart-${n + 1}`}>
            <svg width="22" height="8" aria-hidden>
              <line x1="0" y1="4" x2="22" y2="4" strokeDasharray={DASHES[n]} />
            </svg>
            <span className="chart-name">{name}</span>{' '}
            <b>{asSaid((at === null ? newest(rows, n) : row)?.[n + 1] ?? '–')}</b>
          </span>
        ))}
        <span className="chart-row muted">{at === null ? 'Newest numbers' : rowName(chart, row)}</span>
      </div>
      <div
        ref={room}
        role="slider"
        tabIndex={0}
        className="chart-plot nokey"
        aria-label={`The rows of ${calledChart(chart)}`}
        aria-valuemin={1}
        aria-valuemax={rows.length}
        aria-valuenow={(at ?? last) + 1}
        aria-valuetext={`${rowName(chart, row)}: ${chart.y.map((name, n) => `${name} ${asSaid(row[n + 1])}`).join(', ')}`}
        onKeyDown={key}
        onBlur={() => setPicked(null)}
      >
        <svg viewBox={`0 0 ${width} ${height}`} onPointerMove={read} onPointerLeave={() => setPicked(null)}>
          {yMarks.map((mark, n) => (
            <g key={n}>
              <line className="chart-grid" x1={plot.left} x2={plot.right} y1={mark.at} y2={mark.at} />
              <text x={plot.left - 6} y={mark.at + 4} textAnchor="end">
                {mark.text}
              </text>
            </g>
          ))}
          {xMarks.map((mark, n) => (
            <text key={n} x={mark.at} y={height - 6} textAnchor={mark.at > width - 30 ? 'end' : 'middle'}>
              {mark.text}
            </text>
          ))}
          {off && (
            <text x={plot.right} y={off.at} textAnchor="end">
              {off.text}
            </text>
          )}
          <clipPath id={inPlot}>
            <rect width={width} height={plot.bottom + 4} />
          </clipPath>
          {at !== null && x[at] !== null && (
            <line className="chart-cross" x1={x[at]} x2={x[at]} y1={plot.top} y2={plot.bottom} />
          )}
          {points.map((all, n) => {
            const { path, alone } = drawnLine(all)
            const spot = all[at ?? all.findLastIndex(Boolean)]
            return (
              <g key={n} className={`chart-series chart-${n + 1}`} clipPath={`url(#${inPlot})`}>
                <path d={path} strokeDasharray={DASHES[n]} />
                {alone.map((one, i) => (
                  <circle key={i} cx={one.x} cy={one.y} r="2.5" />
                ))}
                {spot && <circle className="chart-spot" cx={spot.x} cy={spot.y} r="4" />}
              </g>
            )
          })}
        </svg>
      </div>
    </>
  )
}

function Bars({ chart, rows }: Drawn) {
  const all = rows.map(row => row[1]).filter(one => typeof one === 'number')
  const [low, high] = [Math.min(0, ...all), Math.max(0, ...all)]
  const part = (n: number) => `${(n / (high - low || 1)) * 100}%`
  return (
    <table className="chart-bars">
      <tbody>
        {rows.map((row, n) => (
          <tr key={n}>
            <th scope="row">{chart.x ? (row[0] ?? '') : asSaid(row[0])}</th>
            <td className="chart-bar">
              {typeof row[1] === 'number' && (
                <span style={{ marginLeft: part(Math.min(0, row[1]) - low), width: part(Math.abs(row[1])) }} />
              )}
            </td>
            <td className={row[1] === null ? 'muted' : undefined}>{asSaid(row[1])}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

const Numbers = ({ chart, rows }: Drawn) => (
  <dl className="chart-numbers">
    {chart.y.map((name, n) => {
      const row = newest(rows, n)
      return (
        <div key={n}>
          <dt>{name}</dt>
          <dd>{asSaid(row?.[n + 1])}</dd>
          {row && <dd className="muted">{rowName(chart, row)}</dd>}
        </div>
      )
    })}
  </dl>
)

const Table = ({ chart, rows }: Drawn) => (
  <table className="chart-table">
    <thead>
      <tr>
        {[chart.x ?? 'row', ...chart.y].map((name, n) => (
          <th key={n} scope="col">
            {name}
          </th>
        ))}
      </tr>
    </thead>
    <tbody>
      {rows.map((row, n) => (
        <tr key={n}>
          {row.map((cell, i) => (
            <td key={i}>{cell}</td>
          ))}
        </tr>
      ))}
    </tbody>
  </table>
)

const FORMS = { line: Lines, bars: Bars, numbers: Numbers, table: Table }

/** Under a chart, where it is from: with the file's name and the columns' a wrong one is seen. */
function From({ chart, read }: { chart: CanvasChart; read: CanvasReading | null }) {
  const shown = read?.rows.length ?? 0
  const part = chart.as === 'line' ? `${shown} drawn` : `the last ${shown} shown`
  return (
    <div className="chart-from">
      <div>
        From <code>{chart.file}</code>
        {read?.whose && <> in {read.whose}’s working copy</>}: {chart.y.join(', ')}
        {chart.x && ` by ${chart.x}`}
      </div>
      {read?.read_at && (
        <div>
          Last read {clock(read.read_at)}
          {chart.as !== 'numbers' && read.total > shown && ` · ${said(read.total)} rows, ${part}`}
        </div>
      )}
      {!!read?.passed && (
        <div className="chart-wrong">Rows left out, with more cells than the header: {said(read.passed)}.</div>
      )}
      {read?.open && <div>Its last line is not finished: left out.</div>}
      {!!read?.missing.length && (
        <div className="chart-wrong">
          No column {read.missing.join(', ')} in it. It has {read.columns.join(', ')}.
        </div>
      )}
      {read?.why && <div className="chart-wrong">Not read now: {read.why}.</div>}
    </div>
  )
}

/** A chart of a file, read again as it grows; no model is asked for it (app/canvas_chart.py). */
function Chart({ chart, path }: { chart: CanvasChart; path: string }) {
  const [read, setRead] = useState<CanvasReading | null>(null)
  const title = useRef<HTMLDivElement>(null)
  useEffect(() => {
    let live = true
    let asked = false
    const look = async () => {
      // (Not while the last look is on its way, nor where Settings or another tab covers it.)
      if (asked || document.hidden || title.current?.closest('[hidden]')) return
      asked = true
      // (KOLONİ not reached for a moment: what was read stays.)
      const got = await api.get<CanvasReading>(path).catch(() => null)
      asked = false
      if (live && got) setRead(was => (JSON.stringify(was) === JSON.stringify(got) ? was : got))
    }
    void look()
    const timer = setInterval(look, EVERY)
    return () => {
      live = false
      clearInterval(timer)
    }
  }, [path])
  const Form = FORMS[chart.as]
  return (
    <>
      <div className="chart-title" ref={title}>
        {calledChart(chart)}
      </div>
      {read && read.rows.length > 0 && <Form chart={chart} rows={read.rows} />}
      {read?.rows.length === 0 && (
        <p className="muted">
          {read.read_at ? 'No rows in it yet.' : 'Not there yet: drawn once the file is written.'}
        </p>
      )}
      <From chart={chart} read={read} />
    </>
  )
}

export function DrawnChart({ data, selected }: NodeProps<Node<DrawnData>>) {
  const chart = data.thing.chart!
  const { title: _title, ...of } = chart
  return (
    <div className={`drawn-text drawn-chart${data.sized ? ' drawn-sized' : ''}`}>
      <Around data={data} selected={selected} />
      <div className={`chart-in${data.sized ? ' nowheel' : ''}`}>
        {/* (Of other columns, it is another chart: nothing of the one before is drawn as its.) */}
        <Chart key={JSON.stringify(of)} chart={chart} path={data.reading} />
      </div>
    </div>
  )
}
