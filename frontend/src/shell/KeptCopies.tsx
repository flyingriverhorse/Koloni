import { titleOf } from '../agents/agentStatus'
import { useRef, useState } from 'react'
import { api, errorText } from '../api/client'
import type { DiscardedAll, Storage } from '../api/types'
import { when } from '../canvas/turns'
import { OPEN_CANVAS } from '../git/scm'
import { useApp } from '../state/store'
import { useConfirm } from './Confirm'
import { useSaid } from './useSaid'

/**
 * Over this many MB of kept copies, a warning: none goes by itself -
 * 1 GB is some 20 copies of a mid-size project's files.
 */
export const KEPT_WARN_MB = 1024

const copies = (count: number) => (count === 1 ? '1 copy' : `${count} copies`)

/** How Throw all away went: how many are gone, how many stay, and each reason once. */
function wentHow({ discarded, left }: DiscardedAll) {
  const gone = `${copies(discarded)} deleted.`
  if (!left.length) return gone
  return `${gone} ${left.length} left: ${[...new Set(left.map(one => one.why))].join('; ')}.`
}

/**
 * Throw all away: those in the list as it is pressed, each as its own does it; asked once. That it is at work is
 * said: a folder is deleted for each, which takes a while for many.
 */
function DiscardAll({
  ids,
  onStart,
  onDone,
}: {
  ids: string[]
  onStart: (said: string) => void
  onDone: (said: string, bad?: boolean) => Promise<void>
}) {
  const confirm = useConfirm()
  const button = useRef<HTMLButtonElement>(null)
  const [busy, setBusy] = useState(false)
  async function discard() {
    button.current?.focus()
    setBusy(true)
    onStart(`Deleting ${copies(ids.length)}. This can take a while.`)
    await api.post<DiscardedAll>('/merges/discard-all', { merge_ids: ids }).then(
      went => onDone(wentHow(went)),
      (err: unknown) => onDone(errorText(err), true),
    )
    setBusy(false)
  }
  const ask = () =>
    confirm.ask(
      `Delete all ${copies(ids.length)} for good? What they hold is not in the project, and cannot be brought back.`,
      'Delete them',
      () => void discard(),
      'Keep them',
      true,
    )
  return (
    <>
      <div className="st-control">
        <button
          ref={button}
          type="button"
          className="btn"
          aria-disabled={busy}
          onClick={() => !busy && !confirm.asking && ask()}
        >
          {busy ? 'Deleting…' : 'Throw all away'}
        </button>
      </div>
      {confirm.asking && <div className="st-full">{confirm.shown()}</div>}
    </>
  )
}

/**
 * Settings › Your data: the working copies kept for your word - how many, what they take, and each one's
 * Throw it away (its card's own: the copy's folder is deleted), or all of theirs at once. KOLONİ deletes none unasked.
 */
export function KeptCopies({ storage, onChanged }: { storage: Storage; onChanged: () => Promise<Storage | null> }) {
  const confirm = useConfirm()
  const [error, setError] = useState<string | null>(null)
  const { say, shown } = useSaid()
  const kept = storage.kept ?? []
  if (kept.length === 0 && !shown) return null
  const size = storage.kept_mb ?? null
  const discard = (mergeId: string, title: string, agent: string) =>
    confirm.ask(
      `Delete ${agent}'s copy kept from “${title}”? What it holds is not in the project, and goes with it.`,
      'Throw it away',
      () => {
        setError(null)
        say(null)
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
      {kept.length > 0 && (
        <div className="st-row">
          <p>
            {copies(kept.length)} ({size === null ? 'size not counted' : `${size} MB`}), not in the project yet. Put one
            in on its card in its chat, or throw it away here.
          </p>
          {kept.length > 1 && (
            <DiscardAll
              ids={kept.map(one => one.merge_id)}
              onStart={say}
              onDone={async (said, bad) => {
                await onChanged()
                say(said, bad)
              }}
            />
          )}
        </div>
      )}
      {shown}
      {size !== null && size > KEPT_WARN_MB && (
        <p role="alert" className="alert">
          Kept copies take over {KEPT_WARN_MB / 1024} GB: throw away the ones you no longer need.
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
                aria-label={`Throw away ${one.title}`}
                onClick={() => discard(one.merge_id, one.title, one.agent)}
              >
                Throw it away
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
