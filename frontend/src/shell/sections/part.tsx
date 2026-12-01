import { type KeyboardEvent, type ReactNode, useEffect, useId, useRef, useState } from 'react'
import { Cell, type CellFill, type CellTone } from '../Cell'
import { type GuidePlace } from '../guide'
import { Hint } from '../Hint'
import type { Project } from '../../api/types'
import type { ProjectSettingsValues } from '../ProjectSettings'

/**
 * A row of a section kept by an endpoint of its own (0.1.11: the app's flags - Answer in, the step limit, …): saved by
 * the section's Save after its `PATCH /api/settings`, named by its label in the save bar.
 */
export interface Other {
  name: string
  changed: boolean
  /** What is typed cannot be sent. */
  bad: boolean
  save: () => Promise<void>
}

/**
 * One section of Settings (or a group of the Project page), as its hook keeps it: what its Save sends (`P`: the app's
 * values, or a project's) and the rows it saves through their own endpoints (`others`), whether that can be sent,
 * whether anything of it is not saved yet, and its fields. Every section's hook is called each time, so what is typed
 * in one stays while another is shown.
 */
export interface Part<P extends object = ProjectSettingsValues> {
  patch: P
  valid: boolean
  changed: boolean
  view: ReactNode
  others?: Other[]
  /** The project as "Use them" saved it: its fields show that. */
  take?: (now: Project) => void
}

/** A section whose Save sends `patch` (and its `others`): changed when there is anything to send, or when something of
 *  it cannot be sent. */
export const part = <P extends object = ProjectSettingsValues>(
  patch: P,
  valid: boolean,
  view: ReactNode,
  more: Partial<Part<P>> = {},
): Part<P> => {
  const others = more.others ?? []
  const sendable = valid && others.every(one => !one.bad)
  return {
    ...more,
    patch,
    valid: sendable,
    changed: !sendable || Object.keys(patch).length > 0 || others.some(one => one.changed),
    view,
  }
}

/** Enter in a field of what saves itself (a list inside a section's form): never the section's Save. A textarea keeps
 *  its new line. */
export const noSubmit = (event: KeyboardEvent) => {
  if (event.key === 'Enter' && event.target instanceof HTMLInputElement) event.preventDefault()
}

export type Setter<T> = (value: T) => void

/**
 * A field as typed, from what is saved (`saved`). Where that changes elsewhere - the level menu, a card, another page,
 * the event every chat is told - a field not touched since takes the new value: a Save never sends an old one back over
 * it. A field typed in keeps what was typed (shown as not saved where it differs).
 */
export function useField<T>(saved: T): [T, Setter<T>] {
  const [field, setField] = useState({ base: saved, now: saved })
  if (field.base !== saved) {
    const next = { base: saved, now: field.now === field.base ? saved : field.now }
    setField(next)
    return [next.now, now => setField(was => ({ ...was, now }))]
  }
  return [field.now, now => setField(was => ({ ...was, now }))]
}

/** A whole number from `min` to `max` as typed, else undefined: nothing else is sent. */
export function within(text: string, min: number, max: number): number | undefined {
  return /^\d+$/.test(text.trim()) && Number(text) >= min && Number(text) <= max ? Number(text) : undefined
}
/** The same, where empty is no limit (null). */
export const limitOf = (text: string, max: number) => (text.trim() === '' ? null : within(text, 1, max))
export const typed = (value: number | null | undefined) => (value == null ? '' : String(value))
/** Sent only where it can be and is not what is saved. */
export const sent = <K extends string, T>(key: K, value: T | undefined, kept: T) =>
  value !== undefined && value !== kept ? ({ [key]: value } as Record<K, T>) : {}

/**
 * Where a setting's value comes from (0.1.10's Settings), as its cell says it: yours - not its default - (full
 * honey), its default (an empty rim), or changed and not saved yet (light honey).
 */
export type From = 'here' | 'usual' | 'dirty'
const FROM: Record<From, { tone: CellTone; fill: CellFill; label: string }> = {
  here: { tone: 'honey', fill: 'full', label: 'yours' },
  usual: { tone: 'plain', fill: 'none', label: 'the default' },
  dirty: { tone: 'honey', fill: 'soft', label: 'changed, not saved' },
}
export const Mark = ({ from, hidden }: { from: From; hidden?: boolean }) => <Cell {...FROM[from]} hidden={hidden} />

/** Changed (and not saved) where it differs from what is saved; else yours where that is not its default. */
export const fromOf = (now: unknown, kept: unknown, usual: unknown): From =>
  !same(now, kept) ? 'dirty' : same(kept, usual) ? 'usual' : 'here'
/** (An empty text is no value: a server keeps it as null.) */
const same = (a: unknown, b: unknown) => JSON.stringify(a === '' ? null : a) === JSON.stringify(b === '' ? null : b)

/**
 * One setting on one line (tek-ev): its cell (where its value comes from), its name, the why behind ⓘ, its control -
 * and what it runs or spends in sight under the control, never behind ⓘ. `from` null: a row with no value of its own
 * (a list saved row by row), in line with those that have a cell.
 */
export function Row({
  label,
  htmlFor,
  why,
  whyId,
  doc,
  warn,
  from,
  children,
}: {
  label: string
  htmlFor?: string
  why?: ReactNode
  whyId?: string
  doc?: GuidePlace
  warn?: ReactNode
  from?: From | null
  children: ReactNode
}) {
  return (
    <div className={`set-row${from === undefined ? '' : ' set-row-marked'}`}>
      {from === null ? <span aria-hidden="true" /> : from && <Mark from={from} />}
      <span className="set-name">
        {htmlFor ? <label htmlFor={htmlFor}>{label}</label> : label}
        {why && (
          <Hint id={whyId} doc={doc}>
            {why}
          </Hint>
        )}
      </span>
      <span className="set-value">
        {children}
        {warn}
      </span>
    </div>
  )
}

/** A setting that is its own label (a checkbox, a choice of radios): its cell beside it - never inside the label, whose
 *  words are the control's name. */
export const Marked = ({ from, children }: { from: From | null; children: ReactNode }) => (
  <div className="set-line">
    {from ? <Mark from={from} /> : <span aria-hidden="true" />}
    {children}
  </div>
)

/**
 * A section's head (0.1.10): its name, then what it does now in one sentence - made from the values as they stand on
 * the page, so it changes as they are changed. Its name takes the focus where a link or Ctrl+K opens the section.
 */
export const Said = ({ title, children }: { title: string; children: ReactNode }) => (
  <>
    <h2 tabIndex={-1}>{title}</h2>
    <p className="set-said">{children}</p>
  </>
)

/** What the cells mean, once under a section. */
export const Legend = () => (
  <p className="set-legend muted">
    {(['here', 'usual', 'dirty'] as const).map(from => (
      <span key={from}>
        <Mark from={from} hidden /> {FROM[from].label}
      </span>
    ))}
  </p>
)

/**
 * The settings few change, folded under More (the user, 26 Nov: "under an expander, not deleted"): a button that says
 * how many there are and names what of them is yours (`set`) - a folded value is never unsaid. Closed unless asked
 * open (a link, Ctrl+K - each time with a new count). `bad`: a value in it cannot be saved - it opens and stays open,
 * saying so, so the field that says why is in sight while Save is off, and is not shut under the cursor once it is fixed.
 */
export function More({
  label = 'More',
  count,
  set,
  bad = false,
  asked,
  children,
}: {
  label?: string
  count: number
  set: string[]
  bad?: boolean
  asked?: number
  children: ReactNode
}) {
  const [open, setOpen] = useState(asked !== undefined)
  const [seen, setSeen] = useState(asked)
  if (asked !== seen) {
    setSeen(asked)
    if (asked !== undefined) setOpen(true)
  }
  if (bad && !open) setOpen(true)
  const id = useId()
  return (
    <div className="set-more">
      <button
        type="button"
        className="link-btn set-more-button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => !bad && setOpen(!open)}
      >
        {label}{' '}
        <span className="muted">
          · {count} setting{count === 1 ? '' : 's'},{' '}
          {set.length ? `${set.length} yours: ${set.join(', ')}` : 'all at their defaults'}
          {bad && ' - open while a value in it cannot be saved'}
        </span>
      </button>
      <div id={id} className="set-more-rows" hidden={!open}>
        {children}
      </div>
    </div>
  )
}

/**
 * A section's Save (0.1.10): a bar at the foot of the section only while something in it is changed, saying what - or
 * that a value in it cannot be saved - in a status line, so it is heard as it changes. Once saved the bar and its Save
 * go, and what the save said stays in that line; the focus, left on nothing, goes to it.
 */
export function SaveBar({
  changed,
  valid,
  busy,
  said,
  saved,
}: {
  changed: boolean
  valid: boolean
  busy: boolean
  said: string[]
  saved: string
}) {
  const status = useRef<HTMLSpanElement>(null)
  useEffect(() => {
    if (saved && (!document.activeElement || document.activeElement === document.body)) status.current?.focus()
  }, [saved])
  const what = !valid
    ? 'A value here cannot be saved yet: see the field that says why.'
    : `${said.length || 'A'} change${said.length > 1 ? 's' : ''} not saved${said.length ? `: ${said.join(', ')}` : ''}`
  return (
    <div className={`role-actions save-bar${changed ? ' save-bar-on' : ''}`}>
      <span ref={status} role="status" tabIndex={-1} className={changed ? 'save-bar-what' : 'muted'}>
        {changed ? what : saved}
      </span>
      {changed && (
        <button type="submit" className="btn btn-primary" disabled={busy || !valid}>
          Save
        </button>
      )}
    </div>
  )
}
