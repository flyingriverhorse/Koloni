import { type RefObject, useLayoutEffect, useRef, useState } from 'react'
import { titleOf } from '../agents/agentStatus'
import type { ConvState } from '../state/applyEvent'
import { asData, DataFold } from './AgentSaid'
import { DidBlock } from './DidBlock'
import { recordOf } from './didLine'
import { Markdown } from './Markdown'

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
 * A message's words in markdown, as the chat draws an agent's: past 12 lines, its first 12 with Show all; Show less
 * folds it again. Cut only where it is long, so nothing is hidden without Show all; a link in the cut part is out of
 * the Tab order while it is hidden.
 */
function Folded({ text }: { text: string }) {
  const box = useRef<HTMLDivElement>(null)
  const [whole, setWhole] = useState(false)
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
      <div ref={box} className={`channel-said markdown${folded ? ' channel-said-folded' : ''}`}>
        <Markdown written>{text}</Markdown>
      </div>
      {cut && (
        <button type="button" className="link-btn channel-more" aria-expanded={whole} onClick={() => setWhole(!whole)}>
          {whole ? 'Show less' : 'Show all'}
        </button>
      )}
    </>
  )
}

/** What one agent said to another: its words; a part handed on as data folded, as in the chat; KOLONİ's record under. */
function Body({ content, line }: { content: string; line?: string | null }) {
  const data = asData(content)
  if (data)
    return (
      <>
        <Folded text={data.said} />
        <DataFold label={data.label} quoted={data.quoted} />
      </>
    )
  // KOLONİ's record is the message's field (spawn_mixin `_see_through_*`), never its text: a line in its wording with
  // none is the agent's own words.
  const record = recordOf(content, line)
  return (
    <>
      <Folded text={record?.rest ?? content} />
      {record && <DidBlock line={record.line} />}
    </>
  )
}

/** What agents said to one another: tasks, reports, messages and their replies. Read-only. */
export function ChannelPanel({ state }: { state: ConvState }) {
  if (state.channelMessages.length === 0) {
    return <div className="msg-list msg-empty muted">What agents say to each other shows here.</div>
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
      {state.channelMessages.map(message => (
        <div key={message.id} className="channel-message">
          <div className="channel-head">
            <span className="mono">
              {role(message.from_agent_id)} → {role(message.to_agent_id)} · {message.kind}
              {delivery(message)}
            </span>
            <span className="mono muted">
              {new Date(message.created_at).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}
            </span>
          </div>
          <Body content={message.content} line={message.record} />
        </div>
      ))}
    </div>
  )
}
