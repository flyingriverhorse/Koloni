import { memo, type ReactNode, useId, useState } from 'react'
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
} from './memoryText'
import { Evidence } from './RecordCard'
import { MAX_ABOUT, MAX_TEXT, useAsk } from './useAsk'

interface Props {
  record: MemoryRecord
  /** Of the open one: the sentences connected to it, the nearest first. */
  connected?: MemoryRecord[]
  open: boolean
  now: number
  onOpen: (id: string) => void
  /** The row is pointed at, or left (null): its cell in the comb lights up. */
  onLit: (id: string | null) => void
  /** Each throws ApiError with the server's reason. */
  onCorrect: (id: string, changes: { text: string; about: string | null }) => Promise<void>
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
      <Said name={record.kind === 'works' ? 'More' : 'What was tried'}>
        {record.detail && <span className="keeps-lines">{record.detail}</span>}
      </Said>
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

/** The sentence and its subject in your words: what is saved is yours from then on. */
function CorrectForm({
  record,
  onSave,
  onCancel,
}: {
  record: MemoryRecord
  onSave: Props['onCorrect']
  onCancel: () => void
}) {
  const { busy, error, ask } = useAsk()
  const [text, setText] = useState(record.text)
  const [about, setAbout] = useState(record.about ?? '')
  const id = useId()
  return (
    <form
      className="sentence-edit"
      aria-label="Correct the sentence"
      onSubmit={event => {
        event.preventDefault()
        void ask(() => onSave(record.id, { text: text.trim(), about: about.trim() || null }))
      }}
    >
      <div className="field">
        <label htmlFor={`${id}-text`}>Sentence</label>
        <textarea
          id={`${id}-text`}
          autoFocus
          className="input"
          rows={3}
          maxLength={MAX_TEXT}
          value={text}
          onChange={e => setText(e.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor={`${id}-about`}>Subject</label>
        <input
          id={`${id}-about`}
          className="input"
          maxLength={MAX_ABOUT}
          value={about}
          onChange={e => setAbout(e.target.value)}
        />
      </div>
      <div className="memory-actions">
        <button type="submit" className="btn btn-small btn-primary" disabled={busy || !text.trim()}>
          Save
        </button>
        <button type="button" className="btn btn-small" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
        <span className="muted memory-hint">Saved, it is yours: no agent replaces it.</span>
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
export const Sentence = memo(function Sentence({ record, connected, open, now, onOpen, onLit, ...on }: Props) {
  const { busy, error, ask } = useAsk()
  const [editing, setEditing] = useState(false)
  const kind = kindOf(record)
  const leaves = () => onLit(null)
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
            disabled={busy}
            onClick={() => void ask(() => on.onStillTrue(record.id))}
          >
            Still true
          </button>
        )}
        <button type="button" disabled={busy} onClick={() => setEditing(!editing)} aria-expanded={editing}>
          Correct
        </button>
        <button type="button" disabled={busy} onClick={() => void ask(() => on.onRemove(record.id))}>
          Remove
        </button>
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      {editing && <CorrectForm record={record} onSave={on.onCorrect} onCancel={() => setEditing(false)} />}
      {open && !editing && <Behind record={record} connected={connected} onOpenChat={on.onOpenChat} onGo={on.onGo} />}
    </li>
  )
})
