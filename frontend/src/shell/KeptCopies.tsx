import { titleOf } from '../agents/agentStatus'
import { useState } from 'react'
import { api, errorText } from '../api/client'
import type { Storage } from '../api/types'
import { when } from '../canvas/turns'
import { OPEN_CANVAS } from '../git/scm'
import { useApp } from '../state/store'
import { useConfirm } from './Confirm'

/**
 * Over this many MB of kept copies, a warning: none goes by itself -
 * 1 GB is some 20 copies of a mid-size project's files.
 */
export const KEPT_WARN_MB = 1024

/**
 * Settings › Your data: the working copies kept for your word - how many, what they take, and each one's
 * Discard (its card's own: the copy's folder is deleted). KOLONİ deletes none unasked.
 */
export function KeptCopies({ storage, onChanged }: { storage: Storage; onChanged: () => void }) {
  const confirm = useConfirm()
  const [error, setError] = useState<string | null>(null)
  const kept = storage.kept ?? []
  if (kept.length === 0) return null
  const size = storage.kept_mb ?? null
  const discard = (mergeId: string, title: string, agent: string) =>
    confirm.ask(
      `Delete ${agent}'s copy kept from “${title}”? What it holds is not in the project, and goes with it.`,
      'Discard',
      () => {
        setError(null)
        api.post(`/merges/${mergeId}/reject`).then(onChanged, err => setError(errorText(err)))
      },
      'Keep it',
      true,
    )
  /** On the canvas, where its card is: Settings closes. */
  const openChat = (id: string) =>
    useApp
      .getState()
      .openConversation(id)
      .then(
        () => void window.dispatchEvent(new Event(OPEN_CANVAS)),
        (err: unknown) => setError(errorText(err)),
      )
  return (
    <section className="st-card" aria-label="Kept copies">
      <h3>Work kept for your word</h3>
      <p>
        {kept.length === 1 ? '1 copy' : `${kept.length} copies`} ({size === null ? 'size not counted' : `${size} MB`}),
        not in the project yet. Take one in on its card in its chat, or discard it here.
      </p>
      {size !== null && size > KEPT_WARN_MB && (
        <p role="alert" className="alert">
          Kept copies take over {KEPT_WARN_MB / 1024} GB: discard the ones you no longer need.
        </p>
      )}
      <ul>
        {kept.map(one => (
          <li key={one.merge_id} className="st-row">
            <div>
              <div className="st-name">{one.title}</div>
              <p>
                {titleOf(one.agent)}, kept {when(one.kept_at)}
              </p>
            </div>
            <div className="st-control">
              <button
                type="button"
                className="btn btn-small"
                aria-label={`Open the chat of ${one.title}`}
                onClick={() => void openChat(one.conversation_id)}
              >
                Open chat
              </button>
              <button
                type="button"
                className="btn btn-small"
                aria-label={`Discard ${one.title}`}
                onClick={() => discard(one.merge_id, one.title, one.agent)}
              >
                Discard
              </button>
            </div>
          </li>
        ))}
      </ul>
      {confirm.shown()}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </section>
  )
}
