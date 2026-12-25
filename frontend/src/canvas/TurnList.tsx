import { CaretDown, PencilSimple } from '@phosphor-icons/react'
import { type KeyboardEvent, useEffect, useRef, useState } from 'react'
import { errorText } from '../api/client'
import { StatusLabel } from '../shell/StatusLabel'
import { answeredText, ENDED_COLOR, type TurnRow, when, workText } from './turns'

/** How many of the newest messages "Recent" lists. */
export const RECENT = 5

interface Props {
  /** The conversation's messages as turns, oldest first. */
  rows: TurnRow[]
  /** The message whose work the canvas draws. */
  current: string | null
  onPick: (runId: string) => void
  /** The topic of the message drawn, where the user can rename it. */
  topic?: { id: string; title: string } | null
  /** Give a topic another name. Throws with the server's reason. */
  onRename?: (topicId: string, title: string) => Promise<void>
}

/** A message's row: its time, its first words, its work and how it stands. */
function Row({ row, current, onPick }: { row: TurnRow; current: boolean; onPick: () => void }) {
  const work = workText(row)
  // (Its answer is over, its agents are not.)
  const atWork = row.ended === 'done' && row.atWork > 0
  return (
    <li className="recent-row">
      <button type="button" className="turn-row" aria-current={current ? 'true' : undefined} onClick={onPick}>
        <span className="turn-row-text">
          {row.unattended ? row.triggerName || 'A trigger' : row.text || 'No message'}
        </span>
        <span className="turn-row-meta mono">
          <span>{when(row.at)}</span>
          {work && <span>{work}</span>}
          <StatusLabel color={ENDED_COLOR[atWork ? 'working' : row.ended]}>
            {atWork ? answeredText(row.atWork).toLowerCase() : row.ended}
          </StatusLabel>
        </span>
        {row.waits && <span className="tag tag-warn turn-row-waits">waits for you</span>}
        {row.kept && <span className="tag turn-row-waits">changes kept</span>}
      </button>
    </li>
  )
}

/** The box a topic's name is changed in: Enter saves, Esc leaves it as it was. */
function Rename({
  title,
  onSave,
  onClose,
}: {
  title: string
  onSave: (title: string) => Promise<void>
  onClose: () => void
}) {
  const [draft, setDraft] = useState(title)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    // (The box's own Esc: the list stays open.)
    if (event.key === 'Escape') {
      event.stopPropagation()
      return onClose()
    }
    if (event.key !== 'Enter' || busy) return
    const name = draft.trim()
    // An empty name, or the one it has, is nothing to send.
    if (!name || name === title) return onClose()
    setBusy(true)
    try {
      await onSave(name)
      onClose()
    } catch (err) {
      setError(errorText(err))
      setBusy(false)
    }
  }

  return (
    <div className="topic-rename-box">
      <input
        className="input"
        aria-label="Topic name"
        value={draft}
        maxLength={200}
        autoFocus
        onChange={e => setDraft(e.target.value)}
        onKeyDown={event => void onKeyDown(event)}
        onBlur={() => !busy && !error && onClose()}
      />
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}

/** The list's last section: the topic of the message drawn and its rename - nothing where it cannot be renamed. */
const topicSection = (
  topic: Props['topic'],
  onRename: Props['onRename'],
  renaming: boolean,
  setRenaming: (on: boolean) => void,
) =>
  topic &&
  onRename && (
    <section aria-label="Topic">
      {renaming ? (
        <Rename title={topic.title} onSave={title => onRename(topic.id, title)} onClose={() => setRenaming(false)} />
      ) : (
        <div className="recent-topic">
          <span className="muted turn-list-hint" title={topic.title}>
            Topic: {topic.title}
          </span>
          <button
            type="button"
            className="icon-btn topic-rename"
            aria-label={`Rename ${topic.title}`}
            title="Rename this topic"
            onClick={() => setRenaming(true)}
          >
            <PencilSimple size={12} />
          </button>
        </div>
      )}
    </section>
  )

/**
 * "Recent", in the top bar (slice 107): the last few messages of the conversation, newest
 * first. A row picked is the one whose work the canvas draws.
 * Older ones are in the chat, from a message's ⋯. Picking a row, Esc, the button or a click
 * elsewhere closes the list.
 */
export function TurnList({ rows, current, onPick, topic, onRename }: Props) {
  const [open, setOpen] = useState(false)
  const [renaming, setRenaming] = useState(false)
  // The list closed: its box is not there when it opens again.
  if (!open && renaming) setRenaming(false)
  const box = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const recent = rows.slice(-RECENT).reverse()
  // What waits for you further back: listed too, under them - the dot never points at nothing.
  const older = rows
    .slice(0, -RECENT)
    .filter(row => row.waits)
    .reverse()
  const waiting = rows.some(row => row.waits)

  useEffect(() => {
    if (!open) return
    const onClick = (event: MouseEvent) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener('click', onClick, true)
    return () => document.removeEventListener('click', onClick, true)
  }, [open])

  // A message picked is drawn: the list closes over it, the focus back on its button.
  function pick(runId: string) {
    onPick(runId)
    setOpen(false)
    button.current?.focus()
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key !== 'Escape' || !open) return
    event.stopPropagation()
    setOpen(false)
    button.current?.focus()
  }

  return (
    <div className="turns" ref={box} onKeyDown={onKeyDown}>
      <button
        ref={button}
        type="button"
        className="btn btn-small turns-button"
        aria-expanded={open}
        aria-controls={open ? 'turn-list' : undefined}
        onClick={() => setOpen(!open)}
      >
        Recent
        {waiting && <span className="dot turn-list-dot" role="img" aria-label="something waits for you" />}
        <CaretDown size={12} />
      </button>
      {open && (
        <aside id="turn-list" className="turn-list" aria-label="Recent">
          <h3 className="kicker">Recent · last {RECENT}</h3>
          {rows.length === 0 && <p className="muted turn-list-empty">No message yet.</p>}
          <ul className="turn-rows">
            {recent.map(row => (
              <Row key={row.runId} row={row} current={row.runId === current} onPick={() => pick(row.runId)} />
            ))}
          </ul>
          {older.length > 0 && (
            <section aria-label="Older, waits for you">
              <h3 className="kicker">Older · waits for you</h3>
              <ul className="turn-rows">
                {older.map(row => (
                  <Row key={row.runId} row={row} current={row.runId === current} onPick={() => pick(row.runId)} />
                ))}
              </ul>
            </section>
          )}
          {rows.length > RECENT && <p className="muted turn-list-hint">Older ones: in the chat, from a message’s ⋯</p>}
          {topicSection(topic, onRename, renaming, setRenaming)}
        </aside>
      )}
    </div>
  )
}
