import { CaretDown, X } from '@phosphor-icons/react'
import { type KeyboardEvent, useEffect, useRef, useState } from 'react'
import type { McpServer } from '../api/types'
import type { Pasted } from './paste'
import { PasteServers } from './PasteServers'
import { type EditorProps, ServerEditor } from './ServerEditor'

/** The two ways to add a server of your own, as the menu names them. (The ready ones are on the page.) */
const WAYS = [
  ['paste', 'A server, from its page', 'paste its setup text'],
  ['hand', 'A server, by hand', ''],
] as const
export type Way = (typeof WAYS)[number][0]

/** "Add your own": a server two ways, or a skill. A menu button: the arrow keys, Home and End move, Esc closes. */
export function AddMenu({ onServer, onSkill }: { onServer: (way: Way) => void; onSkill?: () => void }) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!open) return
    const onClick = (event: MouseEvent) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener('click', onClick, true)
    return () => document.removeEventListener('click', onClick, true)
  }, [open])
  // (The item goes with the menu: the focus is the button's until what was picked takes it.)
  const pick = (act: () => void) => {
    setOpen(false)
    button.current?.focus()
    act()
  }
  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === 'Escape') {
      event.preventDefault()
      event.stopPropagation()
      setOpen(false)
      button.current?.focus()
      return
    }
    const items = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('[role="menuitem"]'))
    const at = items.indexOf(document.activeElement as HTMLElement)
    const to = ({ ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: items.length - 1 } as Record<string, number>)[
      event.key
    ]
    if (to === undefined) return
    event.preventDefault()
    items[(to + items.length) % items.length].focus()
  }
  return (
    <div
      className="att-menu-box"
      ref={box}
      // (Tabbed out of: closed, as a click elsewhere closes it.)
      onBlur={event => {
        if (!box.current?.contains(event.relatedTarget as Node | null)) setOpen(false)
      }}
    >
      <button
        ref={button}
        id="tools-add"
        type="button"
        className="btn"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? 'tools-add-menu' : undefined}
        onClick={() => setOpen(!open)}
      >
        Add your own
        <CaretDown size={11} aria-hidden />
      </button>
      {open && (
        <div
          id="tools-add-menu"
          role="menu"
          aria-label="Add your own"
          className="att-menu tools-add-menu"
          onKeyDown={onKeyDown}
        >
          {WAYS.map(([way, label, note], at) => (
            <button
              key={way}
              type="button"
              role="menuitem"
              tabIndex={-1}
              autoFocus={at === 0}
              onClick={() => pick(() => onServer(way))}
            >
              <span>
                {label}
                {note && <span className="muted"> · {note}</span>}
              </span>
            </button>
          ))}
          {onSkill && (
            <button
              type="button"
              role="menuitem"
              tabIndex={-1}
              className="tools-add-skill"
              onClick={() => pick(onSkill)}
            >
              <span>
                A skill<span className="muted"> · from a folder or GitHub</span>
              </span>
            </button>
          )}
        </div>
      )}
    </div>
  )
}

interface AddProps extends Omit<EditorProps, 'server'> {
  servers: McpServer[]
  way: Way
  /** How many times the form was asked for: each fills it anew. */
  n: number
  /** Chosen from the menu: its heading takes the focus. */
  focus: boolean
  onClose: () => void
  /** By hand, filled from what was pasted. */
  onFill: (from: Pasted) => void
}

/** A server of your own added, which runs nothing: pasted from its page, or by hand. */
export function AddServer({ servers, way, n, focus, onClose, onFill, start, ...rest }: AddProps) {
  const head = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (focus) head.current?.focus()
  }, [n, way, focus])
  return (
    <section className="role-editor tools-editor" aria-labelledby="tools-adding-head">
      <div className="tools-bar">
        <h3 id="tools-adding-head" ref={head} tabIndex={-1} className="kicker">
          {WAYS.find(([id]) => id === way)?.[1]}
        </h3>
        <button type="button" className="icon-btn" aria-label="Stop adding a server" onClick={onClose}>
          <X size={13} />
        </button>
      </div>
      {/* Each is kept while the other way is open, so that what was pasted or typed is still there. */}
      <div hidden={way !== 'paste'}>
        <PasteServers servers={servers} onAdd={rest.onAdd} onEdit={onFill} onDone={rest.onDone} />
      </div>
      <div hidden={way !== 'hand'}>
        <ServerEditor key={n} server={null} start={start} {...rest} />
      </div>
    </section>
  )
}
