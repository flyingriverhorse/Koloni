import { FolderOpen, GitBranch } from '@phosphor-icons/react'
import { api } from '../api/client'
import type { Message } from '../api/types'
import { MemoryLine } from '../memory/MemoryLine'
import { useAsk } from '../memory/useAsk'
import { useApp } from '../state/store'

// KOLONİ's own words for a line suggest_preference added or set aside (`app/memory/preference_words.py`: ADDED,
// KEPT_HERE, UNDONE, NOT_KEPT, ON_A_CARD).
const ADDED = 'Added to your preferences: '
const KEPT_HERE = 'Kept for this project: '
const UNDONE = ' · undone'
const NOT_KEPT = 'Not kept, for this task only: '
const ON_A_CARD = ' · on a card'

/** A line of KOLONİ's own in the chat, which no agent wrote: on git, on where a turn's work is, or another. */
export function KoloniLine({ message, onShowGit }: { message: Message; onShowGit?: () => void }) {
  if (message.role === 'git') {
    // What a turn did to the project's git (slice 70): a branch switched, a worktree opened.
    return (
      <div className="msg msg-from git-said" role="note">
        <GitBranch size={13} aria-hidden />
        <span className="git-said-text">{message.content}</span>
        {onShowGit && (
          <button type="button" className="btn btn-small" onClick={onShowGit}>
            Show git
          </button>
        )}
      </div>
    )
  }
  if (message.role === 'landed') {
    // B-205: under the answer, where the turn's work is - from KOLONİ's records, not the model's words.
    return (
      <p className="msg msg-from landed-said" role="note" title="From KOLONİ's records, not the model's words">
        <FolderOpen size={13} aria-hidden />
        <span>
          <span className="landed-by">KOLONİ:</span> {message.content}
        </span>
      </p>
    )
  }
  if (message.memory?.length) return <MemoryLine message={message} ids={message.memory} />
  const way = WAYS.find(one => message.content.startsWith(one.said))
  if (way) return <WayBackLine message={message} way={way} />
  // A role a Lead's answer named but never opened this turn (K-lead-andigi-rol); at Take in, what stays in a copy (B-383).
  // Above the answer it follows (`answerLast`).
  return (
    <p className="msg msg-from muted" role="note">
      {message.content}
    </p>
  )
}

/** suggest_preference's own lines, each with its one way back, which goes once (its line then ends with `done`). */
const WAYS = [
  // Kept at once (Add them, tell me), for every project or this one: Undo takes exactly that line out of where it is kept.
  { said: ADDED, done: UNDONE, label: 'Undo', path: 'undo' },
  { said: KEPT_HERE, done: UNDONE, label: 'Undo', path: 'undo' },
  // Not kept (the Orchestrator heard a wish for this task alone): Keep it anyway puts it on its card - never added by itself.
  { said: NOT_KEPT, done: ON_A_CARD, label: 'Keep it anyway', path: 'keep' },
]

function WayBackLine({ message, way }: { message: Message; way: (typeof WAYS)[number] }) {
  const { busy, error, ask } = useAsk()
  const done = message.content.endsWith(way.done)
  return (
    <p className="msg msg-from muted" role="note">
      <span>
        {message.content}
        {!done && (
          <>
            {' · '}
            <button
              type="button"
              className="usage-open"
              disabled={busy}
              onClick={() =>
                void ask(async () => {
                  await api.post(`/preference-lines/${message.id}/${way.path}`)
                  await useApp.getState().loadMemory()
                })
              }
            >
              {way.label}
            </button>
          </>
        )}
      </span>
      {error && (
        <span role="alert" className="alert">
          {error}
        </span>
      )}
    </p>
  )
}
