import { Bell } from '@phosphor-icons/react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { AGENT_STATUS, titleOf } from '../agents/agentStatus'
import type { Board, Budget } from '../api/types'
import { limitSaid, toTakeIn, waitCount } from '../board/waiting'
import { TERMINAL } from '../state/applyEvent'
import { budgetWarning } from '../usage/budgetText'
import type { Near } from '../usage/limitsText'
import { ASKS_YOU } from './chatStands'
import { usePanel } from './usePanel'

const NONE: Near[] = []
const SAME_WINDOW_MS = 600_000

interface Said {
  text: string
  /** Null: of the project, not a conversation - Open goes to Usage. */
  conversationId: string | null
  /** When it was said. */
  at: number
  /** The message whose question it tells of: the note goes once that is answered. */
  asked?: string
}

/** A note as the list keeps it: `id`, this page's count of notes, keys it in the list and in the live region. */
type Note = Said & { id: number }

// shortcut: the list keeps the last 50 notes, and only until the page is loaded again; keep them on the server if missed.
const KEPT = 50

type Agents = Board['conversations'][number]['agents']
const asks = (agent: Agents[number]) =>
  agent.status === 'waiting_approval' || agent.status === 'proposed' || agent.secrets > 0

type Talk = Board['conversations'][number]

/** What waits in a chat where no card does, in few words; null: a card does. */
function uncardedWait(c: Talk) {
  if (waitCount(c) > 0) return null
  if (c.asked) return ASKS_YOU
  return c.at_limit ? limitSaid(c.at_limit)[1] : null
}

/** Whether its turn ended since it was read as `old`. */
const endedSince = ({ turn }: Talk, old: Talk | undefined) =>
  !!turn && TERMINAL.has(turn.status) && (old?.turn?.id !== turn.id || !TERMINAL.has(old.turn.status))

/**
 * What began to wait in a conversation since it was read as `old`: "Coder asks you" (a question of its own), "Coder waits
 * for you" (anything else, KOLONİ's own card about it too), "A plan waits for you", "Changes wait for you"; with no card,
 * a question in a message or work at its plan's limit.
 */
export function whatWaits(c: Talk, old: Talk | undefined) {
  const bare = uncardedWait(c)
  if (bare) return bare
  // Said of what is new: an agent that began to ask, or else changes put before you, or a plan.
  const asked = new Set(old?.agents.filter(asks).map(a => a.id))
  const merged = toTakeIn(c) > (old ? toTakeIn(old) : 0)
  const planned = Boolean(c.turn?.plan_waits) && !(old?.turn?.id === c.turn?.id && old?.turn?.plan_waits)
  const who = c.agents.find(a => asks(a) && !asked.has(a.id)) ?? (merged || planned ? undefined : c.agents.find(asks))
  if (who) return `${titleOf(who.name)} ${who.own_questions > 0 ? 'asks you' : 'waits for you'}`
  return planned && !merged ? 'A plan waits for you' : 'Changes wait for you'
}

/** What no card says, and is new since `old`: a question in a message, a plan's limit that holds the work up. */
function uncarded(c: Talk, old: Talk | undefined, at: number): Said[] {
  const notes: Said[] = []
  const said = (text: string, asked?: string) =>
    notes.push({ conversationId: c.conversation_id, text: `${text} · ${c.title}`, at, asked })
  if (c.asked && c.asked.message_id !== old?.asked?.message_id)
    said(`${ASKS_YOU}: “${c.asked.words}”`, c.asked.message_id)
  if (c.at_limit && !(old?.at_limit && old.at_limit.at === c.at_limit.at))
    said(limitSaid(c.at_limit).reverse().join('. '))
  return notes
}

/** What changed for the user between two readings of the Board: something began to wait, or a turn ended. */
function news(before: Board, after: Board, at: number): Said[] {
  const was = new Map(before.conversations.map(c => [c.conversation_id, c]))
  return after.conversations.flatMap(c => {
    const old = was.get(c.conversation_id)
    const notes = uncarded(c, old, at)
    if (waitCount(c) > (old ? waitCount(old) : 0))
      notes.push({ conversationId: c.conversation_id, text: `${whatWaits(c, old)} · ${c.title}`, at })
    const turn = c.turn
    const ended = endedSince(c, old)
    // (Cut short by its plan's limit: said as that.)
    if (ended && turn && !(turn.status === 'failed' && c.at_limit)) {
      notes.push({
        conversationId: c.conversation_id,
        text: `${AGENT_STATUS[turn.status][0].replace(/^./, first => first.toUpperCase())} · ${c.title}`,
        at,
      })
    }
    // A queued turn is its chat's turn in the board reading (/api/board) from when it is sent: it starts only once the
    // turn before it ended (how is not read - that turn is no longer in it). One that also ended since it was read queued: its own
    // end, just told, says it all (B-200).
    if (!ended && turn?.started_at && old?.turn?.id === turn.id && old.turn.status === 'queued')
      notes.push({ conversationId: c.conversation_id, text: `Your queued message started · ${c.title}`, at })
    return notes
  })
}

interface Props {
  /** The project's Board as last read; null while it is not (a project just opened). */
  board: Board | null
  /** This month's spend of all of KOLONİ against its budget, as last read. */
  budget?: Budget | null
  /** The plans' windows near their limit, as last read (`PlanUse`). */
  near?: Near[]
  /** The conversation that is on screen, if one is: nothing is said of it here. */
  shownId: string | null
  onOpen: (conversationId: string) => void
  onUsage?: () => void
  /** Where the bell stands (in the top bar); none: no bell. */
  bellIn?: HTMLElement | null
}

/**
 * The top bar's bell, for what happens out of sight: something in another conversation, or on another page, begins to
 * wait for you, a turn ends, a queued message starts, the budget reaches 80%, a plan's window nears its limit. Every
 * note goes on its list, newest first, with Open; the bell counts the notes that came since the list was last opened,
 * - one of a question in a message goes once you answered it -, and a screen reader hears each once (a polite live
 * region, not drawn). Nothing pops up (the user's, 15 Dec 2026).
 */
export function NotificationBell({
  board,
  budget = null,
  near = NONE,
  shownId,
  onOpen,
  onUsage,
  bellIn = null,
}: Props) {
  const before = useRef<Board | null>(null)
  const budgetBefore = useRef<Budget | null>(null)
  const counted = useRef(0)
  const [kept, setKept] = useState<Note[]>([])
  // The notes said last, for the live region: each new one is a new element there, so it is read even if its words repeat.
  // shortcut: two sayings in one render (a Board reading and the budget at once) keep only the second; append if missed.
  const [last, setLast] = useState<Note[]>([])
  // The last note that came before the list was last opened.
  const [seenTo, setSeenTo] = useState(0)
  const seen = useCallback(() => setSeenTo(counted.current), [])
  const waiting = new Set(board?.conversations.map(c => c.asked?.message_id))
  const shown = kept.filter(note => !note.asked || waiting.has(note.asked))
  const unseen = shown.filter(note => note.id > seenTo).length
  const say = useCallback((said: Said[]) => {
    const notes = said.map(note => ({ ...note, id: ++counted.current }))
    setLast(notes)
    setKept(was => [...[...notes].reverse(), ...was].slice(0, KEPT))
  }, [])

  useEffect(() => {
    const was = before.current
    before.current = board
    // The first reading (of a project just opened) is how things stand, not news.
    if (!was || !board) return
    const fresh = news(was, board, Date.now()).filter(note => note.conversationId !== shownId)
    // (News of a reading of the Board: the notes are what this effect is for.)
    if (fresh.length > 0) say(fresh)
  }, [board, shownId, say])

  // The budget reaching 80% is said once, as it is crossed: a month starts under it again.
  // shortcut: crossed while KOLONİ's page was closed, only the top bar's pill says it; keep the month told if that is missed.
  useEffect(() => {
    const was = budgetBefore.current
    budgetBefore.current = budget
    if (was && budget && budget.warn && !was.warn)
      say([{ conversationId: null, text: budgetWarning(budget), at: Date.now() }])
  }, [budget, say])

  // A plan's window near its limit is said once for each time it resets: when first seen there (no bar warns of it as
  // the budget's pill does), and again for a later window. Its reset said by another of the CLI's ways, minutes apart,
  // is the same window (app/llm/limits.py SAME_WINDOW).
  // shortcut: what was said is forgotten when the page is loaded again, which says it once more; keep it if that annoys.
  const told = useRef(new Map<string, number | null>())
  useEffect(() => {
    const fresh = near.filter(({ key, resets_at }) => {
      const resets = resets_at ? Date.parse(resets_at) : null
      const was = told.current.get(key)
      if (told.current.has(key) && !(resets !== null && was != null && resets - was > SAME_WINDOW_MS)) return false
      told.current.set(key, resets)
      return true
    })
    if (fresh.length > 0) say(fresh.map(({ text }) => ({ conversationId: null, text, at: Date.now() })))
  }, [near, say])

  const open = (id: string | null) => (id ? onOpen(id) : onUsage?.())
  return (
    <>
      <div className="visually-hidden" aria-live="polite">
        {last.map(note => (
          <div key={note.id}>{note.text}</div>
        ))}
      </div>
      {shown.length > 0 &&
        bellIn &&
        createPortal(<Recent kept={shown} unseen={unseen} onSeen={seen} onOpen={open} />, bellIn)}
    </>
  )
}

interface RecentProps {
  kept: Note[]
  /** How many came since the list was last opened. */
  unseen: number
  onSeen: () => void
  onOpen: (conversationId: string | null) => void
}

/** The bell, from the first note on: every note of this page, newest first, with Open. */
function Recent({ kept, unseen, onSeen, onOpen }: RecentProps) {
  const { open, setOpen, close, button, panel } = usePanel()
  // Open, the list is seen: what comes while it is open too.
  useEffect(() => {
    if (open && unseen > 0) onSeen()
  }, [open, unseen, onSeen])
  return (
    <>
      <button
        ref={button}
        type="button"
        className="icon-btn"
        aria-label={`Notifications${unseen > 0 ? `, ${unseen} new` : ''}`}
        title={`Recent notifications${unseen > 0 ? `: ${unseen} new` : ''}`}
        aria-expanded={open}
        onClick={() => (open ? close() : setOpen(true))}
      >
        <Bell size={16} aria-hidden />
        {unseen > 0 && <span className="bell-new">{unseen}</span>}
      </button>
      {open && (
        <div ref={panel} tabIndex={-1} className="allow-list-panel" role="dialog" aria-label="Recent notifications">
          <div className="kicker">Recent notifications</div>
          <ul className="recent-list">
            {kept.map(note => (
              <li key={note.id}>
                <span className="mono muted">
                  {new Date(note.at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                </span>
                <span className="recent-text">{note.text}</span>
                <button
                  type="button"
                  className="link-btn"
                  onClick={() => {
                    onOpen(note.conversationId)
                    close()
                  }}
                >
                  Open
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  )
}
