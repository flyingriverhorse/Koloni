import { ArrowUUpLeft, ArrowUUpRight, BoundingBox, NotePencil } from '@phosphor-icons/react'
import {
  ControlButton,
  Handle,
  type Node,
  type NodeProps,
  NodeResizeControl,
  NodeToolbar,
  Panel,
  Position,
} from '@xyflow/react'
import { type ReactNode, useEffect, useMemo, useRef } from 'react'
import type { CanvasThing } from '../api/types'
import { Markdown } from '../chat/Markdown'
import { DoThis } from './DoThis'
import { leastOf, MOST } from './drawn'
import { ADD, type Shown, type useDrawn } from './useDrawn'

export interface DrawnData extends Record<string, unknown> {
  thing: CanvasThing
  /** Where what a chart's file holds is read. */
  reading: string
  /** Its words are being written. */
  open: boolean
  /** As big as it was made: longer words scroll in it. */
  sized: boolean
  /** Of a folded group: how many of what it holds are not seen. */
  away: number
  /** It alone is picked: its buttons are shown. */
  alone: boolean
  /** An arrow begins at it, and waits for the thing it goes to. */
  linking: boolean
  link(): void
  /** "Do this", for what is picked. */
  make(): void
  fold(): void
  edit(): void
  remove(): void
  write(said: string): void
  /** The words as they were. */
  drop(): void
}

const LONG_HINT = 'Write a note. Markdown works: tables, lists, a mermaid diagram.'

/** The words, written in place: kept when left or at Ctrl+Enter, dropped at Esc. */
function Words({ data, label }: { data: DrawnData; label: string }) {
  const box = useRef<HTMLTextAreaElement>(null)
  // Done with by a key: a browser may still say that it lost the focus as it goes.
  const done = useRef(false)
  // (The canvas moves to it by itself: the browser's own scroll would push the whole canvas aside.)
  // (And words that come back refused take it from no others that are being written.)
  useEffect(() => {
    if (!document.activeElement?.closest('.drawn-edit')) box.current?.focus({ preventScroll: true })
  }, [])
  const title = data.thing.title != null
  return (
    <textarea
      ref={box}
      className="drawn-edit nodrag nopan nowheel nokey"
      aria-label={label}
      placeholder={title ? undefined : data.sized ? 'What goes here' : LONG_HINT}
      rows={title ? 1 : 6}
      maxLength={title ? 200 : 8000}
      defaultValue={data.thing.title ?? data.thing.text ?? ''}
      onBlur={event => {
        // (Another window in front is no end of the writing.)
        if (!done.current && document.hasFocus()) data.write(event.target.value)
      }}
      onKeyDown={event => {
        event.stopPropagation()
        const node = event.currentTarget.closest<HTMLElement>('.react-flow__node')
        const keeps = event.key === 'Enter' && (title || event.ctrlKey || event.metaKey)
        if (!keeps && event.key !== 'Escape') return
        event.preventDefault()
        done.current = true
        if (keeps) data.write(event.currentTarget.value)
        else data.drop()
        // Back to the thing itself, for the next key - gone, or about to be: to the button that adds one.
        const stays = !keeps || event.currentTarget.value.trim()
        requestAnimationFrame(() => {
          // (Not from another one opened meanwhile: left without words it would be gone.)
          if (document.activeElement?.closest('.drawn-edit')) return
          const back = stays && node?.isConnected ? node : document.querySelector<HTMLElement>(`.${ADD}`)
          back?.focus({ preventScroll: true })
        })
      }}
    />
  )
}

const SIDES = [Position.Left, Position.Right, Position.Top, Position.Bottom]

/** What every drawn thing has: where arrows meet it, and, picked, its buttons and the corner that resizes it. */
export function Around({ data, selected }: { data: DrawnData; selected?: boolean }) {
  const isGroup = data.thing.title != null
  return (
    <>
      {SIDES.flatMap(side => [
        // (An arrow is drawn by dragging from here to another thing; CanvasView.tsx keeps it.)
        <Handle key={`out-${side}`} id={`out-${side}`} type="source" position={side} className="drawn-out" />,
        <Handle key={`in-${side}`} id={`in-${side}`} type="target" position={side} className="found-handle" />,
      ])}
      {/* (A group lies under the work: its buttons would lie under the canvas itself.) */}
      <NodeToolbar
        isVisible={!!selected && data.alone && !data.open}
        align="end"
        offset={6}
        className="drawn-tools"
        style={{ zIndex: 1001 }}
      >
        {/* (Drawn apart from its node, yet a click in it would count as one on the node.) */}
        <span role="presentation" onClick={event => event.stopPropagation()}>
          {!data.thing.chart && (
            <button type="button" className="ag-pill" onClick={data.edit}>
              Edit
            </button>
          )}
          {isGroup && (
            <button type="button" className="ag-pill" aria-pressed={!!data.thing.fold} onClick={data.fold}>
              Fold
            </button>
          )}
          <button
            type="button"
            className="ag-pill"
            aria-pressed={data.linking}
            title="Draw an arrow: then pick the thing it goes to (C)"
            onClick={data.link}
          >
            Connect
          </button>
          {isGroup && (
            <button type="button" className="ag-pill" title="Have the Orchestrator make this" onClick={data.make}>
              Do this
            </button>
          )}
          <button type="button" className="ag-pill" onClick={data.remove}>
            Delete
          </button>
        </span>
      </NodeToolbar>
      {selected && !data.open && !data.thing.fold && (
        <NodeResizeControl
          minWidth={leastOf(data.thing).width}
          minHeight={leastOf(data.thing).height}
          maxWidth={MOST}
          maxHeight={MOST}
          className="drawn-corner"
        />
      )}
    </>
  )
}

export function DrawnText({ data, selected }: NodeProps<Node<DrawnData>>) {
  const { text } = data.thing
  // (Drawn anew only for other words: a move hands every thing its data again.)
  const words = useMemo(() => <Markdown written>{text}</Markdown>, [text])
  return (
    <div className={`drawn-text${data.sized ? ' drawn-sized' : ''}`} onDoubleClick={data.edit}>
      <Around data={data} selected={selected} />
      {data.open ? (
        <Words data={data} label="Note" />
      ) : (
        <div className={`markdown${data.sized ? ' nowheel' : ''}`}>{words}</div>
      )}
    </div>
  )
}

export function DrawnGroup({ data, selected }: NodeProps<Node<DrawnData>>) {
  const { title, fold } = data.thing
  return (
    <div className="drawn-group" onDoubleClick={data.edit}>
      <Around data={data} selected={selected} />
      {data.open ? (
        <Words data={data} label="Title" />
      ) : (
        <div className="drawn-title">
          {title}
          {fold && data.away > 0 && <span className="muted"> · {data.away} folded</span>}
        </div>
      )}
    </div>
  )
}

/** Among the canvas's own buttons while a chat is open, whether anything was drawn yet or not. */
export const AddNote = ({ chat, onAdd }: { chat: object | null; onAdd: (box?: 'box') => void }) =>
  chat && (
    <>
      <ControlButton
        className={ADD}
        title="Add a note of your own to the Canvas"
        aria-label="Add a note"
        onClick={() => onAdd()}
      >
        <NotePencil />
      </ControlButton>
      <ControlButton
        title="Add a box: draw what you want made, then press Do this"
        aria-label="Add a box"
        onClick={() => onAdd('box')}
      >
        <BoundingBox />
      </ControlButton>
    </>
  )

/** While an arrow waits for where it goes: what to do, and the way out. */
const Linking = ({ drawn }: { drawn: ReturnType<typeof useDrawn> }) =>
  drawn.linking && (
    <span role="status" className="drawn-hint">
      Pick the thing the arrow goes to
      <button type="button" className="ag-pill" onClick={drawn.unlink}>
        Cancel
      </button>
    </span>
  )

const SHOWN: [Shown, ReactNode, string][] = [
  ['both', 'Everything', 'Shows the agents’ work and all that was drawn.'],
  [
    'work',
    <span>
      Agents <span className="drawn-show">at work</span>
    </span>,
    'Shows only the steps and the agents, and what each does now.',
  ],
  ['drawings', 'Drawings', 'Shows only what the Orchestrator and you drew: notes, charts and groups.'],
]

type BarProps = { drawn: ReturnType<typeof useDrawn>; onShow: (shown: Shown) => void }
/** Undo, Redo, what is shown, and "Do this" once the user drew something: on the Canvas once something was drawn there,
 *  over the part the chat leaves free. */
export const DrawnBar = (its: BarProps) =>
  its.drawn.used || its.drawn.error ? (
    <div className="drawn-over">
      <Bar {...its} />
    </div>
  ) : null

function Bar({ drawn, onShow }: BarProps) {
  const part = drawn.isPart ? 'picked' : 'all'
  return (
    <Panel position="top-right" className="drawn-bar">
      <span className="drawn-row">
        {drawn.error && <span role="alert">{drawn.error}</span>}
        <button
          type="button"
          className="ag-pill"
          aria-label="Undo"
          title="Undo the last change on the Canvas, yours or the Orchestrator’s. No file changes."
          disabled={!drawn.undo}
          onClick={() => drawn.undo?.()}
        >
          <ArrowUUpLeft aria-hidden />
        </button>
        <button
          type="button"
          className="ag-pill"
          aria-label="Redo"
          title="Redo"
          disabled={!drawn.redo}
          onClick={() => drawn.redo?.()}
        >
          <ArrowUUpRight aria-hidden />
        </button>
        <span role="group" aria-label="Show on the Canvas" className="drawn-switch">
          <span className="drawn-show muted" aria-hidden>
            Show:
          </span>
          {SHOWN.map(([shown, label, title]) => (
            <button
              key={shown}
              type="button"
              className="ag-pill"
              title={title}
              aria-pressed={drawn.shown === shown}
              onClick={() => onShow(shown)}
            >
              {label}
            </button>
          ))}
        </span>
        {drawn.shown !== 'work' && drawn.sketch(part).boxes.length > 0 && (
          <button
            type="button"
            className="ag-pill"
            aria-expanded={drawn.making !== null}
            title="Have the Orchestrator make the real thing from your drawing"
            onClick={() => drawn.make(drawn.making ? null : part)}
          >
            Do this
          </button>
        )}
      </span>
      {drawn.making && <DoThis drawn={drawn} />}
      <Linking drawn={drawn} />
    </Panel>
  )
}
