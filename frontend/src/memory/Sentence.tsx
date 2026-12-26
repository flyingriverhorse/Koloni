import { type ReactNode, useEffect, useId, useRef } from 'react'
import { titleOf } from '../agents/agentStatus'
import type { MemoryRecord } from '../api/types'
import { useApp } from '../state/store'
import {
  alsoSaid,
  checkedHow,
  connectedBy,
  day,
  learnedBy,
  nameOf,
  notGiven,
  ordersSaid,
  placeSaid,
  proofFiles,
  rowId,
  rowSaid,
  sayId,
  summariser,
  triedLines,
  triedSays,
} from './memoryText'
import { type connectedOf, glow, daysOld, kindOf } from './places'
import { Evidence } from './RecordCard'
import { TestRun } from './TestRun'
import { MAX_ABOUT, MAX_TEXT, useAsk } from './useAsk'
import type { Draft } from './useDrafts'
import { Ways } from './Ways'

/** What can be done with a sentence; each that asks the server throws ApiError with its reason. */
export interface Doing {
  onCorrect: (id: string, changes: { text: string; about: string | null }) => Promise<void>
  /** Opens the form, or closes it. */
  onEdit: (record: MemoryRecord) => void
  onDraft: (id: string, to: Partial<Draft>) => void
  onRemove: (id: string) => Promise<void>
  onStillTrue: (id: string) => Promise<void>
}

/** Still true (of one to look at), Correct and Remove, and why one of them was refused. */
function Actions({ record, editing, on }: { record: MemoryRecord; editing: boolean; on: Doing }) {
  const { busy, error, ask } = useAsk()
  // (A list of buttons read aloud says of which sentence each is.)
  const of = (does: string) => `${does}: ${nameOf(record)}`
  return (
    <>
      <div className="sentence-do" role="group" aria-label="What to do with it">
        {kindOf(record) === 'look' && (
          <button
            type="button"
            className="btn btn-small btn-primary"
            aria-label={of('Still true')}
            disabled={busy}
            onClick={() => void ask(() => on.onStillTrue(record.id))}
          >
            Still true
          </button>
        )}
        <button
          type="button"
          className="btn btn-small"
          aria-label={of('Correct')}
          aria-expanded={editing}
          disabled={busy}
          onClick={() => on.onEdit(record)}
        >
          Correct
        </button>
        <button
          type="button"
          className="btn btn-small"
          aria-label={of('Remove')}
          disabled={busy}
          onClick={() => void ask(() => on.onRemove(record.id))}
        >
          Remove
        </button>
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </>
  )
}

/** What happened to the sentence while you wrote; your words stay as they are. */
const meanwhileSays = (draft: Draft, record?: MemoryRecord) =>
  draft.meanwhile === 'gone' || !record
    ? 'This sentence is no longer in effect. Your words are still here: copy them, or add them as a sentence of yours.'
    : 'This sentence was replaced as you wrote: the new one stands above. Your words are still here, and Save puts them in its place.'

/** The sentence and its subject in your words: what is saved is yours from then on. No `record`: it is gone, only your words are left. */
export function CorrectForm({
  record,
  draft,
  onDraft,
  onSave,
  onCancel,
}: {
  record?: MemoryRecord
  draft: Draft
  onDraft: (to: Partial<Draft>) => void
  onSave?: Doing['onCorrect']
  onCancel: () => void
}) {
  const { busy, error, ask } = useAsk()
  const id = useId()
  const box = useRef<HTMLTextAreaElement>(null)
  // It takes the focus as it opens - not from another box.
  useEffect(() => {
    if (document.activeElement?.matches('input, textarea')) return
    box.current?.focus()
    box.current?.setSelectionRange(box.current.value.length, box.current.value.length)
  }, [])
  return (
    <form
      className="sentence-edit"
      aria-label="Correct the sentence"
      onSubmit={event => {
        event.preventDefault()
        if (record && onSave)
          void ask(() => onSave(record.id, { text: draft.text.trim(), about: draft.about.trim() || null }))
      }}
    >
      {draft.meanwhile && (
        <p role="status" className="sentence-look">
          {meanwhileSays(draft, record)}
        </p>
      )}
      <div className="field">
        <label htmlFor={`${id}-text`}>Sentence</label>
        <textarea
          ref={box}
          id={`${id}-text`}
          className="input"
          rows={3}
          maxLength={MAX_TEXT}
          value={draft.text}
          onChange={e => onDraft({ text: e.target.value })}
        />
      </div>
      <div className="field">
        <label htmlFor={`${id}-about`}>Subject</label>
        <input
          id={`${id}-about`}
          className="input"
          maxLength={MAX_ABOUT}
          value={draft.about}
          onChange={e => onDraft({ about: e.target.value })}
        />
      </div>
      {record?.detail && (
        <div className="muted memory-hint">
          What was tried stays behind it, in the agent’s words:
          <div className="keeps-lines">{record.detail}</div>
        </div>
      )}
      <div className="memory-actions">
        {record && (
          <button type="submit" className="btn btn-small btn-primary" disabled={busy || !draft.text.trim()}>
            Save
          </button>
        )}
        <button type="button" className="btn btn-small" disabled={busy} onClick={onCancel}>
          {record ? 'Cancel' : 'Close'}
        </button>
        {record && <span className="muted memory-hint">Once saved, it is yours: no agent replaces it.</span>}
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </form>
  )
}

/** One sentence in a list: what it says, its place, and whose it is. */
export function Row({
  record,
  place,
  now,
  onOpen,
  onLit,
}: {
  record: MemoryRecord
  /** Said where the list is of more places than one. */
  place: string | null
  now: number
  onOpen: (id: string) => void
  /** The row is pointed at, or left (null): its light is marked in the hive. */
  onLit: (id: string | null) => void
}) {
  const kind = kindOf(record)
  const not = { look: 'its file changed: look again', away: 'not in the project yet', learned: null, yours: null }[kind]
  return (
    <li id={rowId(record.id)} onMouseEnter={() => onLit(record.id)} onMouseLeave={() => onLit(null)}>
      <button id={sayId(record.id)} type="button" className="sentence-row" onClick={() => onOpen(record.id)}>
        <i
          className={`bead bead-${kind}`}
          style={kind === 'learned' ? { opacity: glow(daysOld(record.observed_at, now)) } : undefined}
        />
        <span className="sentence-say">{record.text}</span>
        <span className="sentence-facts">{[place, rowSaid(record, now), not].filter(Boolean).join(' · ')}</span>
        {!!record.injection?.length && <span className="sentence-facts">{ordersSaid(record.injection)}</span>}
      </button>
    </li>
  )
}

/** One whose file changed or is gone, asked about before anything else. */
export function LookAgain({
  record,
  onOpen,
  onLit,
  on,
}: {
  record: MemoryRecord
  onOpen: (id: string) => void
  onLit: (id: string | null) => void
  on: Doing
}) {
  return (
    <li
      id={rowId(record.id)}
      className="sentence-ask"
      onMouseEnter={() => onLit(record.id)}
      onMouseLeave={() => onLit(null)}
    >
      <b>Is this still true?</b>
      <button id={sayId(record.id)} type="button" className="sentence-say" onClick={() => onOpen(record.id)}>
        {record.text}
      </button>
      <p className="sentence-facts">{notGiven(record)}</p>
      <Actions record={record} editing={false} on={on} />
    </li>
  )
}

/** One line of what stands behind a sentence; none where there is nothing to say. */
function Said({ name, children }: { name: string; children: ReactNode }) {
  if (!children) return null
  return (
    <div>
      <dt>{name}</dt>
      <dd>{children}</dd>
    </div>
  )
}

/** The lines a sentence rests on, how the agent looked at them, and who changed the file last. */
function Lines({ record }: { record: MemoryRecord }) {
  const change = record.last_change
  return (
    <>
      <Evidence record={record} />
      {record.checked_how && <p className="muted">{checkedHow(record.checked_how)}</p>}
      {change && (
        <p className="muted">
          last changed by {titleOf(change.agent_name)}, {day(change.at)}
        </p>
      )}
    </>
  )
}

/** What was tried, a step a line, each with how it ended where its own words say so. */
function Tried({ record }: { record: MemoryRecord }) {
  if (!record.detail) return null
  return (
    <>
      <h4>{triedSays(record)}</h4>
      <ol className="sentence-tried">
        {triedLines(record.detail).map(({ text, ended }, at) => (
          <li key={at} className={ended ? `tried-${ended}` : undefined}>
            {text}
          </li>
        ))}
      </ol>
    </>
  )
}

/** What stands behind a sentence: what was tried, KOLONİ's own record of that answer, its lines. */
function Behind({ record }: { record: MemoryRecord }) {
  return (
    <>
      <Tried record={record} />
      <Ways ways={record.ways} />
      <dl className="sentence-more">
        <Said name="Checked with">{record.proof?.test && <TestRun proof={record.proof} />}</Said>
        <Said name="Changed then">{record.proof && proofFiles(record.proof)}</Said>
        <Said name="Rests on">{record.source && <Lines record={record} />}</Said>
        <Said name="Subject">{record.about ?? 'none: another agent only finds it by looking it up'}</Said>
        <Said name="Written by">{record.origin === 'auto' && summariser(record)}</Said>
      </dl>
    </>
  )
}

type Connected = ReturnType<typeof connectedOf>

/** The sentences it goes with, and why. */
function GoesWith({
  record,
  connected,
  onOpen,
  onLit,
}: {
  record: MemoryRecord
  connected: Connected
  onOpen: (id: string) => void
  onLit: (id: string | null) => void
}) {
  if (connected.length === 0) return null
  return (
    <>
      <h4>Goes with</h4>
      <ul className="sentence-rows sentence-connected" aria-label="Goes with">
        {connected.map(({ record: other, why }) => (
          <li key={other.id} onMouseEnter={() => onLit(other.id)} onMouseLeave={() => onLit(null)}>
            <button type="button" className="sentence-row" onClick={() => onOpen(other.id)}>
              <i className="bead bead-tie" />
              <span className="sentence-say">{other.text}</span>
              <span className="sentence-facts">{connectedBy(record, why)}</span>
            </button>
          </li>
        ))}
      </ul>
    </>
  )
}

/** How often agents looked it up, and the way to the chat it was learned in. */
function Used({ record, onOpenChat }: { record: MemoryRecord; onOpenChat?: (id: string) => void }) {
  const chat = useApp(s => s.conversations.find(one => one.id === record.conversation_id))
  const opened = record.opened ?? 0
  return (
    <span className="sentence-used">
      {opened > 0 && `Agents opened it ${opened} ${opened === 1 ? 'time' : 'times'}. `}
      {chat && onOpenChat && (
        <button type="button" className="link-btn" title={chat.title} onClick={() => onOpenChat(chat.id)}>
          Open its chat
        </button>
      )}
    </span>
  )
}

/** One sentence, whole: what it says, whose it is, what stands behind it, and what can be done with it. */
export function Sentence({
  record,
  place,
  connected,
  draft,
  now,
  on,
  onOpen,
  onPlace,
  onLit,
  onOpenChat,
  title,
}: {
  record: MemoryRecord
  place: string
  connected: Connected
  /** Your correction of it, while its form is open. */
  draft?: Draft
  now: number
  on: Doing
  onOpen: (id: string) => void
  onPlace: () => void
  onLit: (id: string | null) => void
  onOpenChat?: (id: string) => void
  title: ReactNode
}) {
  const not = notGiven(record)
  return (
    <>
      {title}
      <p className="sentence-facts">
        {learnedBy(record, now)}, in{' '}
        <button type="button" className="link-btn" onClick={onPlace}>
          {placeSaid(place)}
        </button>
        {!not && alsoSaid(record, now).map(said => `, ${said}`)}
      </p>
      {not && <p className="sentence-facts sentence-look">{not}</p>}
      {/* (kept, not refused: `memory.orders`) */}
      {!!record.injection?.length && <p className="sentence-facts">{ordersSaid(record.injection)}</p>}
      {draft ? (
        <CorrectForm
          record={record}
          draft={draft}
          onDraft={to => on.onDraft(record.id, to)}
          onSave={on.onCorrect}
          onCancel={() => on.onEdit(record)}
        />
      ) : (
        <Behind record={record} />
      )}
      <GoesWith record={record} connected={connected} onOpen={onOpen} onLit={onLit} />
      <div className="reading-foot">
        <Actions record={record} editing={draft !== undefined} on={on} />
        <Used record={record} onOpenChat={onOpenChat} />
      </div>
    </>
  )
}
