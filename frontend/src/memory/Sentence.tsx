import { type ReactNode, useEffect, useId, useRef } from 'react'
import { titleOf } from '../agents/agentStatus'
import type { MemoryRecord } from '../api/types'
import { useApp } from '../state/store'
import { daysOld, kindOf } from './combLayout'
import { CellMark } from './Comb'
import {
  checkedHow,
  connectedBy,
  day,
  nameOf,
  ordersSaid,
  proofFiles,
  proofTest,
  rowId,
  saidOf,
  sayId,
  summariser,
  triedSays,
} from './memoryText'
import { Evidence } from './RecordCard'
import { MAX_ABOUT, MAX_TEXT, useAsk } from './useAsk'
import type { Draft } from './useDrafts'

interface Props {
  record: MemoryRecord
  /** Of the open one: the sentences connected to it, the nearest first. */
  connected?: MemoryRecord[]
  open: boolean
  /** Your correction of it, while its form is open. */
  draft?: Draft
  now: number
  onOpen: (id: string) => void
  /** The row is pointed at, or left (null): its cell in the comb lights up. */
  onLit: (id: string | null) => void
  /** Each throws ApiError with the server's reason. */
  onCorrect: (id: string, changes: { text: string; about: string | null }) => Promise<void>
  /** Opens the form, or closes it. */
  onEdit: () => void
  onDraft: (to: Partial<Draft>) => void
  onRemove: (id: string) => Promise<void>
  onStillTrue: (id: string) => Promise<void>
  onOpenChat?: (id: string) => void
  /** Opens the row of a connected sentence. */
  onGo: (id: string) => void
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

/** What stands behind a sentence: what was tried, KOLONİ's own record of that answer, its lines, its chat. */
function Behind({
  record,
  connected = [],
  onOpenChat,
  onGo,
}: Pick<Props, 'record' | 'connected' | 'onOpenChat' | 'onGo'>) {
  const chat = useApp(s => s.conversations.find(one => one.id === record.conversation_id))
  return (
    <dl className="sentence-more">
      <Said name={triedSays(record)}>{record.detail && <span className="keeps-lines">{record.detail}</span>}</Said>
      <Said name="Checked with">{record.proof && proofTest(record.proof)}</Said>
      <Said name="Changed then">{record.proof && proofFiles(record.proof)}</Said>
      <Said name="Subject">{record.about ?? 'none: another agent only finds it by looking it up'}</Said>
      <Said name="Rests on">{record.source && <Lines record={record} />}</Said>
      <Said name="Written by">{record.origin === 'auto' && summariser(record)}</Said>
      <Said name="From">
        {chat && onOpenChat ? (
          <button type="button" className="link-btn" onClick={() => onOpenChat(chat.id)}>
            {chat.title}
          </button>
        ) : (
          chat?.title
        )}
      </Said>
      <Said name="Connected to">
        {connected.length > 0 && (
          <ul className="sentence-connected">
            {connected.map(other => (
              <li key={other.id}>
                <button type="button" className="link-btn" title={other.text} onClick={() => onGo(other.id)}>
                  {nameOf(other)}
                </button>
                , {connectedBy(record, record.connected.find(one => one.id === other.id)!.why)}
              </li>
            ))}
          </ul>
        )}
      </Said>
    </dl>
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
  onDraft: Props['onDraft']
  onSave?: Props['onCorrect']
  onCancel: () => void
}) {
  const { busy, error, ask } = useAsk()
  const id = useId()
  const box = useRef<HTMLTextAreaElement>(null)
  // It takes the focus as it opens - not from another box, as when a search that hid its row is emptied.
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
        {record && <span className="muted memory-hint">Saved, it is yours: no agent replaces it.</span>}
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </form>
  )
}

/** One sentence of the list: what it says, a plain line on it, and what can be done about it in one click. */
export function Sentence({ record, connected, open, draft, now, onOpen, onLit, ...on }: Props) {
  const { busy, error, ask } = useAsk()
  const kind = kindOf(record)
  const leaves = () => onLit(null)
  const editing = draft !== undefined
  // (A list of buttons read aloud says of which sentence each is.)
  const of = (does: string) => `${does}: ${nameOf(record)}`
  return (
    <li
      id={rowId(record.id)}
      className={open ? 'sentence sentence-on' : 'sentence'}
      onMouseEnter={() => onLit(record.id)}
      onMouseLeave={leaves}
    >
      <CellMark kind={kind} days={daysOld(record.observed_at, now)} />
      <div className="sentence-words">
        <button
          id={sayId(record.id)}
          type="button"
          className="sentence-say"
          aria-expanded={open}
          onClick={() => onOpen(record.id)}
        >
          {record.text}
        </button>
        <p className={kind === 'look' ? 'sentence-facts sentence-look' : 'sentence-facts'}>{saidOf(record, now)}</p>
        {/* (kept, not refused: `memory.orders`) */}
        {!!record.injection?.length && <p className="sentence-facts">{ordersSaid(record.injection)}</p>}
      </div>
      <div className="sentence-do" role="group" aria-label="What to do with it">
        {kind === 'look' && (
          <button
            type="button"
            className="sentence-look"
            aria-label={of('Still true')}
            disabled={busy}
            onClick={() => void ask(() => on.onStillTrue(record.id))}
          >
            Still true
          </button>
        )}
        <button type="button" aria-label={of('Correct')} disabled={busy} onClick={on.onEdit} aria-expanded={editing}>
          Correct
        </button>
        <button
          type="button"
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
      {draft && (
        <CorrectForm record={record} draft={draft} onDraft={on.onDraft} onSave={on.onCorrect} onCancel={on.onEdit} />
      )}
      {open && !editing && <Behind record={record} connected={connected} onOpenChat={on.onOpenChat} onGo={on.onGo} />}
    </li>
  )
}
