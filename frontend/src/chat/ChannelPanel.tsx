import { useLayoutEffect, useRef, useState } from 'react'
import { titleOf } from '../agents/agentStatus'
import type { ConvState } from '../state/applyEvent'
import { asData, DataFold } from './AgentSaid'
import { DidBlock } from './DidBlock'
import { DID } from './didLine'
import { Markdown } from './Markdown'

/**
 * A message's words in markdown, as the chat draws an agent's: past about 12 lines (`.channel-said-folded`), its first
 * lines with Show all; Show less folds it again. Whether it is cut is measured, at the width it has.
 */
function Folded({ text }: { text: string }) {
  const box = useRef<HTMLDivElement>(null)
  const [whole, setWhole] = useState(false)
  const [cut, setCut] = useState(false)
  useLayoutEffect(() => {
    const el = box.current!
    if (!whole) setCut(el.scrollHeight > el.clientHeight + 1)
  }, [text, whole])
  return (
    <>
      <div ref={box} className={`channel-said markdown${whole ? '' : ' channel-said-folded'}`}>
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
function Body({ content }: { content: string }) {
  const data = asData(content)
  if (data)
    return (
      <>
        <Folded text={data.said} />
        <DataFold label={data.label} quoted={data.quoted} />
      </>
    )
  const did = content.match(DID)?.[0]
  return (
    <>
      <Folded text={did ? content.replace(DID, '').trim() : content} />
      {did && <DidBlock line={did} />}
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
          <Body content={message.content} />
        </div>
      ))}
    </div>
  )
}
