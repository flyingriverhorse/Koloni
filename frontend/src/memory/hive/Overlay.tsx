import { type MouseEvent, type Ref, useImperativeHandle, useRef, useState } from 'react'
import type { CellView } from '../places'
import type { CellSpot, Spots } from './spots'

/** Puts the names, the buttons and the lights' places where the hive now shows them. */
export type Put = (spots: Spots) => void

function move(element: HTMLElement | undefined, [x, y]: [number, number], shown: number) {
  if (!element) return
  element.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,-50%)`
  element.style.opacity = String(Math.min(1, Math.max(0, shown)))
  element.style.pointerEvents = shown > 0.4 ? '' : 'none'
}

/** How much of something is seen that goes out of sight at `least`: soon whole, as a half seen name cannot be read. */
const seen = (facing: number, least: number) => (facing - least) / 0.07

function putCell(at: Map<string, HTMLElement>, name: string, { middle, wide, high, facing, size, ...of }: CellSpot) {
  const button = at.get(`cell ${name}`)
  move(button, middle, facing > 0.2 ? 1 : 0)
  if (button) Object.assign(button.style, { width: `${wide * 2}px`, height: `${high * 2}px` })
  const said = at.get(`name ${name}`)
  move(said, of.name, seen(facing, 0.55))
  if (said) Object.assign(said.style, { fontSize: `${size}px`, maxWidth: `${wide * 2.1}px` })
  const count = at.get(`count ${name}`)
  move(count, of.count, seen(facing, 0.6))
  if (count) count.style.fontSize = `${Math.min(14, size)}px`
}

const howMany = (n: number) => `${n || 'no'} ${n === 1 ? 'sentence' : 'sentences'}`

/**
 * Over the hive, drawn or flat: each cell a button with its name and its number, each light a place to press. The
 * lights are for the pointer; by the keyboard, and read aloud, their sentences are in the list beside the hive.
 */
export function Overlay({
  cells,
  titles,
  chosen,
  lit,
  put,
  onPick,
  onPlace,
  onOver,
}: {
  cells: CellView[]
  /** The sentences' words, by id. */
  titles: Map<string, string>
  chosen: string | null
  lit: string | null
  put: Ref<Put>
  onPick: (id: string) => void
  onPlace: (name: string) => void
  /** The cell pointed at; null once none is. */
  onOver: (name: string | null) => void
}) {
  const at = useRef(new Map<string, HTMLElement>())
  const [tip, setTip] = useState<{ id: string; x: number; y: number; low: boolean } | null>(null)
  useImperativeHandle(
    put,
    () => (spots: Spots) => {
      for (const [name, spot] of spots.cells) putCell(at.current, name, spot)
      for (const [id, { at: spot, facing }] of spots.lights)
        move(at.current.get(`light ${id}`), spot, seen(facing, 0.12))
    },
    [],
  )
  const keep = (key: string) => (element: HTMLElement | null) => {
    if (element) at.current.set(key, element)
    else at.current.delete(key)
  }
  const point = (id: string) => (event: MouseEvent<HTMLElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    const host = event.currentTarget.parentElement!.getBoundingClientRect()
    const [x, y] = [box.x + box.width / 2 - host.x, box.y + box.height / 2 - host.y]
    setTip({ id, x: Math.max(145, Math.min(host.width - 145, x)), y, low: y < 120 })
  }
  return (
    <div className="hive-over" onMouseLeave={() => onOver(null)}>
      {cells.map(({ name, count, chosen: on }) => (
        <button
          key={name}
          ref={keep(`cell ${name}`)}
          type="button"
          className="hive-cell"
          data-place={name}
          aria-label={`${name}: ${howMany(count)}`}
          aria-pressed={on}
          onClick={() => onPlace(name)}
          onMouseEnter={() => onOver(name)}
        />
      ))}
      {cells.map(({ name, count, dim }) => (
        <span
          key={name}
          ref={keep(`name ${name}`)}
          aria-hidden="true"
          className={['hive-name', !count && 'hive-name-none', dim && 'hive-name-dim'].filter(Boolean).join(' ')}
        >
          {name}
        </span>
      ))}
      {cells.map(
        ({ name, count, hits }) =>
          (count > 1 || hits < count) && (
            <span key={name} ref={keep(`count ${name}`)} aria-hidden="true" className="hive-count">
              {hits < count ? `${hits} of ${count}` : count}
            </span>
          ),
      )}
      {cells.flatMap(({ lights }) =>
        lights.map(({ id }) => (
          <i
            key={id}
            ref={keep(`light ${id}`)}
            className={lit === id ? 'hive-light hive-light-lit' : 'hive-light'}
            data-sentence={id}
            onClick={() => onPick(id)}
            onMouseEnter={point(id)}
            onMouseLeave={() => setTip(null)}
          />
        )),
      )}
      {tip && tip.id !== chosen && titles.has(tip.id) && (
        <div
          className={tip.low ? 'hive-tip hive-tip-low' : 'hive-tip'}
          style={{ left: tip.x, top: tip.y }}
          aria-hidden="true"
        >
          {titles.get(tip.id)}
        </div>
      )}
    </div>
  )
}
