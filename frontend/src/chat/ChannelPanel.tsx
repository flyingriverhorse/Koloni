import { type RefObject, useLayoutEffect, useRef, useState } from 'react'
import { titleOf } from '../agents/agentStatus'
import type { BoardPost, ChannelMessage } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { DidBlock } from './DidBlock'
import { recordOf } from './didLine'
import { Markdown } from './Markdown'
import { questionDelivery } from './questionNote'
import { apart, Said, Told } from './Said'
import { jobOf } from './short'
import { noteId, talkOf, writerOf } from './talk'

const FOLDED_LINES = 12 // (as `.channel-said-folded`'s height)

/** Whether a box's words run past FOLDED_LINES of its own lines; measured again when its width changes. */
function useLong(box: RefObject<HTMLDivElement | null>, text: string) {
  const [long, setLong] = useState(false)
  useLayoutEffect(() => {
    const el = box.current!
    const measure = () =>
      setLong(el.scrollHeight > FOLDED_LINES * (Number.parseFloat(getComputedStyle(el).lineHeight) || 20) + 1)
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const watch = new ResizeObserver(measure)
    watch.observe(el)
    return () => watch.disconnect()
  }, [box, text])
  return long
}

/**
 * A message's words in markdown, as the chat draws an agent's - `plain`: as they are, a question's or its answer's
 * words being data -: past 12 lines, its first 12 with Show all; Show less folds it again. Cut only where it is long,
 * so nothing is hidden without Show all; a link in the cut part is out of the Tab order while it is hidden. `open`: whole
 * from the start.
 */
function Folded({ text, plain, of, open = false }: { text: string; plain: boolean; of: string; open?: boolean }) {
  const box = useRef<HTMLDivElement>(null)
  const [whole, setWhole] = useState(open)
  const cut = useLong(box, text)
  const folded = cut && !whole
  useLayoutEffect(() => {
    const el = box.current!
    const bottom = el.getBoundingClientRect().bottom
    for (const link of Array.from(el.querySelectorAll('a'))) {
      if (folded && link.getBoundingClientRect().top >= bottom) link.setAttribute('tabindex', '-1')
      else link.removeAttribute('tabindex')
    }
  }, [folded, text])
  return (
    <>
      <div
        ref={box}
        className={`channel-said ${plain ? 'said-plain' : 'markdown'}${folded ? ' channel-said-folded' : ''}`}
      >
        {plain ? text : <Markdown written>{text}</Markdown>}
      </div>
      {cut && (
        <button
          type="button"
          className="link-btn channel-more"
          aria-expanded={whole}
          aria-label={`${whole ? 'Show less' : 'Show all'} of ${of}`}
          onClick={() => setWhole(!whole)}
        >
          {whole ? 'Show less' : 'Show all'}
        </button>
      )}
    </>
  )
}

/**
 * What one agent said to another: its words, KOLONİ's record under. A task shows its job and a report its first sentences,
 * the whole with Show all - and, under a heading of its own, what KOLONİ added for its reader. Talk holds no message
 * KOLONİ writes in an agent's name (the chat's `by_koloni`): words in KOLONİ's as-data wording here are the agent's, drawn
 * as they are.
 */
export function MessageWords({
  message,
  plain,
  from,
  to,
}: {
  message: ChannelMessage
  plain: boolean
  from: string
  to: string
}) {
  const { content, kind } = message
  // KOLONİ's record is the message's field (spawn_mixin `_see_through_*`), never its text: a line in its wording with
  // none is the agent's own words.
  const record = recordOf(content, message.record)
  const told = apart(message)
  if (kind === 'task') return <Said short={jobOf(content)} whole={content.trim()} of={`${from}’s task for ${to}`} />
  return (
    <>
      {told ? (
        <Told {...told} to={to} of={`${from}’s ${kind}`} />
      ) : (
        // (No such field: another kind of message, or a report from before KOLONİ kept its words apart.)
        <Folded text={record?.rest ?? content} plain={plain} of={`${from}’s ${kind}`} />
      )}
      {record && <DidBlock line={record.line} />}
    </>
  )
}

const clock = (at: string) => new Date(at).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })

/** A note left for every agent at work; whole where something led to it (`chatAt`). Yours and KOLONİ's as they are written. */
function Note({ state, note }: { state: ConvState; note: BoardPost }) {
  const asked = useApp(s => s.chatAt === noteId(note.id))
  const from = writerOf(state, note)
  return (
    <div id={noteId(note.id)} tabIndex={-1} className={`channel-message${note.koloni ? ' note-koloni' : ''}`}>
      <div className="channel-head">
        <span className="mono">{from} → everyone · note</span>
        <span className="mono muted">{clock(note.created_at)}</span>
      </div>
      <Folded
        key={String(asked)}
        text={note.content}
        plain={note.agent_id === null}
        of={from === 'You' ? 'your note' : `${from}’s note`}
        open={asked}
      />
    </div>
  )
}

/** What agents said to one another - tasks, reports, messages and their replies - and the notes left for all of them. Read-only. */
export function ChannelPanel({ state }: { state: ConvState }) {
  const talk = talkOf(state)
  if (talk.length === 0) {
    return (
      <div className="msg-list msg-empty muted">
        What agents say to each other, and the notes they leave for everyone, show here.
      </div>
    )
  }
  const role = (agentId: string) => titleOf(state.agents.find(a => a.id === agentId)?.name || 'Agent')
  // A note is left for an agent at work; it is delivered when that agent next reads.
  const delivery = (message: (typeof state.channelMessages)[number]) => {
    if (message.kind !== 'note') return ''
    const left = state.messages.find(
      m =>
        m.role === 'agent' &&
        // not the same words handed over from the shared notebook
        !m.board_post_id &&
        m.agent_id === message.to_agent_id &&
        m.from_agent_id === message.from_agent_id &&
        m.content === message.content,
    )
    return left?.delivered_at ? ' · delivered' : ' · not delivered'
  }
  return (
    <div className="msg-list channel">
      {talk.map(row => {
        if ('note' in row) return <Note key={row.note.id} state={state} note={row.note} />
        const { message } = row
        // A sub-agent's question to the Orchestrator, or its answer: KOLONİ's mark says how it went; its words are data.
        const asked = message.kind === 'note' ? questionDelivery(state.messages, message) : null
        return (
          <div key={message.id} className="channel-message">
            <div className="channel-head">
              <span className="mono">
                {role(message.from_agent_id)} → {role(message.to_agent_id)} · {message.kind}
                {asked ? ` · ${asked}` : delivery(message)}
              </span>
              <span className="mono muted">{clock(message.created_at)}</span>
            </div>
            <MessageWords
              message={message}
              plain={asked !== null}
              from={role(message.from_agent_id)}
              to={role(message.to_agent_id)}
            />
          </div>
        )
      })}
    </div>
  )
}
