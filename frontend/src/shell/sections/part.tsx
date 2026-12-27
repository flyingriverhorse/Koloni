import { type KeyboardEvent, type ReactNode, useEffect, useRef } from 'react'
import { Cell, type CellFill, type CellTone } from '../Cell'
import { type GuidePlace } from '../guide'
import { Hint } from '../Hint'
import type { ProjectSettingsValues } from '../ProjectSettings'

/** A group of the Project page, as its hook keeps it: what the page's Save sends, whether that can be sent, whether
 *  anything of it is not saved yet, and its fields. */
export interface Part {
  patch: ProjectSettingsValues
  valid: boolean
  changed: boolean
  view: ReactNode
}

/** A group whose part of the Save is `patch`: changed when there is anything to send, or when it cannot be sent. */
export const part = (patch: ProjectSettingsValues, valid: boolean, view: ReactNode): Part => ({
  patch,
  valid,
  changed: !valid || Object.keys(patch).length > 0,
  view,
})

/** Enter in a field of what saves itself (a list inside a section's form): never the section's Save. A textarea keeps
 *  its new line. */
export const noSubmit = (event: KeyboardEvent) => {
  if (event.key === 'Enter' && event.target instanceof HTMLInputElement) event.preventDefault()
}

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
