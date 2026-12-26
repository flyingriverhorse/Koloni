import { Play, Stop } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { Hold } from '../api/types'

const many = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`
const OWN = 'Your own messages still run: only what starts by itself is held.'
/** The answer as the server gives it, or null: anything else is taken for not held, and nothing is shown. */
const shaped = (found: unknown) =>
  found && typeof found === 'object' && Array.isArray((found as Record<string, unknown>).stopped)
    ? (found as Hold)
    : null
/** What Stop everything holds. */
export const HELD_NOW = 'What starts by itself is held until you resume.'

/** One line for each chat, however many of its turns stopped. */
function chatsOf(stopped: Hold['stopped']) {
  const chats = new Map<string, { title: string; turns: number; project: string | null; at: string }>()
  for (const { conversation_id, title, project, created_at } of stopped) {
    const was = chats.get(conversation_id)
    // (Listed by when they ended, last first: a chat's line keeps the time of its turn that ended last.)
    chats.set(conversation_id, { title, project, at: was?.at ?? created_at, turns: (was?.turns ?? 0) + 1 })
  }
  return chats
}

/**
 * What is held and what runs, read as often as the Board, and again as a panel opens and as `stamp` moves (an answer of the
 * open chat began or ended): `read` once it was read, `fresh` once for this one, `failed` after two reads in a row with no
 * answer.
 */
export function useHold(every: number, stamp: string, open: boolean) {
  const [hold, setHold] = useState<Hold | null>(null)
  const [readFor, setReadFor] = useState<string | null>(null)
  const [misses, setMisses] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let live = true
    const read = () =>
      void api.get<Hold>('/hold').then(
        found => {
          if (!live) return
          setHold(shaped(found))
          setReadFor(stamp)
          setMisses(0)
        },
        () => live && setMisses(n => n + 1),
      )
    read()
    const timer = setInterval(() => document.hidden || read(), every)
    return () => {
      live = false
      clearInterval(timer)
    }
  }, [every, stamp, open])

  /** Stop everything or Resume; `done`: nothing is held after it. */
  async function ask(path: string, done: () => void) {
    setBusy(true)
    setError(null)
    try {
      const found = await api.post<Hold>(path)
      setHold(shaped(found))
      if (!shaped(found)?.held) done()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return { hold, read: readFor !== null, fresh: readFor === stamp, failed: misses > 1, busy, error, ask }
}

interface PanelProps extends Pick<ReturnType<typeof useHold>, 'busy' | 'error' | 'ask'> {
  hold: Hold
  onOpen: (conversationId: string) => void
  close: () => void
}

/** Stop everything's question, saying what runs and what will be held; held, what it stopped and holds, with Resume. */
export function HoldPanel({ hold, busy, error, ask, onOpen, close }: PanelProps) {
  const chats = chatsOf(hold.stopped)
  const time = (at: string, second = false) =>
    new Date(at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', ...(second && { second: '2-digit' }) })
  // B-175: chats of one title are told apart by their projects where those differ, else by when the turn was sent -
  // to the second where two were sent in one minute (B-180).
  // shortcut: two sent in one second still read alike; number them if that is seen.
  const apart = (chat: { title: string; project: string | null; at: string }) => {
    const same = [...chats.values()].filter(other => other.title === chat.title)
    if (same.length < 2) return null
    const minute = same.filter(other => time(other.at) === time(chat.at)).length > 1
    return (new Set(same.map(other => other.project)).size === same.length && chat.project) || time(chat.at, minute)
  }
  const told = new Map([...chats].map(([cid, chat]) => [cid, apart(chat)]))

  /** Held: what it stopped and what it holds, with Resume. */
  const heldPanel = () => {
    const since = hold.since && time(hold.since)
    return (
      <>
        <div className="kicker">Everything is held{since && ` since ${since}`}</div>
        <section aria-label="Stopped">
          <div className="kicker">Stopped</div>
          {hold.stopping > 0 && <p className="muted">{many(hold.stopping, 'answer')} still stopping…</p>}
          {chats.size === 0 ? (
            hold.stopping === 0 && <p className="muted">Nothing was running.</p>
          ) : (
            <ul className="hold-list">
              {[...chats].map(([cid, chat]) => (
                <li key={cid}>
                  <button
                    type="button"
                    className="link-btn"
                    onClick={() => {
                      onOpen(cid)
                      close()
                    }}
                  >
                    {chat.title}
                  </button>
                  {told.get(cid) && <span className="muted"> · {told.get(cid)}</span>}
                  {chat.turns > 1 && <span className="muted"> · {chat.turns} answers</span>}
                </li>
              ))}
            </ul>
          )}
        </section>
        <section aria-label="Held">
          <div className="kicker">Held</div>
          <ul className="hold-list">
            <li>A report that would wake an answer</li>
          </ul>
        </section>
        <p className="muted">{OWN}</p>
        {/* R147: Resume lets go of what starts by itself only - in the server's words. */}
        {hold.stays_stopped && <p>Resume: {hold.stays_stopped}</p>}
        <div className="change-actions">
          <button
            type="button"
            className="btn btn-small btn-primary"
            disabled={busy}
            onClick={() => void ask('/hold/resume', close)}
          >
            <Play size={13} />
            Resume
          </button>
        </div>
      </>
    )
  }

  /** Not held: what Stop everything would stop and hold, asked first. */
  const stopPanel = () => (
    <>
      <div className="kicker">Stop everything?</div>
      <p>
        {hold.running === 0
          ? 'Nothing is running now.'
          : `${many(hold.running, 'answer')} running in your chats will stop.`}{' '}
        {HELD_NOW}
      </p>
      <p className="muted">{OWN} Previews left serving keep running.</p>
      <div className="change-actions">
        <button
          type="button"
          className="btn btn-small btn-danger"
          disabled={busy}
          onClick={() => void ask('/hold', close)}
        >
          <Stop size={13} weight="fill" />
          {busy ? 'Stopping…' : 'Stop everything'}
        </button>
        <button type="button" className="btn btn-small" onClick={close}>
          Cancel
        </button>
      </div>
    </>
  )

  return (
    <>
      {hold.held ? heldPanel() : stopPanel()}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </>
  )
}
