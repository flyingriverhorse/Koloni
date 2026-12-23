import { CaretDown, CaretRight } from '@phosphor-icons/react'
import { type ReactNode, useState } from 'react'
import { AGENT_STATUS } from '../agents/agentStatus'
import type { Agent, Message } from '../api/types'
import { DidBlock } from './DidBlock'
import { recordOf } from './didLine'
import { Markdown } from './Markdown'

/** KOLONİ's word to a CLI Lead that a sub-agent's report follows (app/agent.py SPAWN_ENDED_SEE): its model's, not the user's (K-r152). */
export const isFrame = (m: Pick<Message, 'role' | 'from_agent_id' | 'content'>) =>
  m.role === 'agent' &&
  m.from_agent_id === null &&
  /^KOLONİ, of your spawn_agent for .+: what came of it follows, as a message from /.test(m.content)

// A part KOLONİ hands a model JSON-quoted, as data (team.py `quoted`: team_requests LATE, TO_LEAD - KOLONİ's words,
// though sent in the asker's name). Read only of a message the server marks KOLONİ's (`by_koloni`): an agent's own
// in that wording is its text.
// shortcut: split by those texts' wording; send the parts as data if their wording is seen to drift from this.
const AS_DATA = /^(KOLONİ: [\s\S]*?)\s*([^.:\n]+), as data: ("(?:[^"\\]|\\.)*")([\s\S]*)$/
// A message longer than this, or one with KOLONİ's record under it, is a report: folded.
// shortcut: a count by eye; fold by the message's kind if the server marks reports one day.
const FOLD_LINES = 3
const SAID_CHARS = 140

/** What a report says first (KOLONİ's record taken out of it): its first line that is no heading or fence, to its first full stop. */
function firstSaid(text: string): string {
  for (const raw of text.split('\n')) {
    const line = raw
      .replace(/[*_`]/g, '')
      .replace(/^[\s>*-]+/, '')
      .trim()
    if (!line || /^\s*(#|```)/.test(raw) || line === 'What it said last:') continue
    const said = line.split(/(?<=[.!?])\s/)[0]
    return said.length > SAID_CHARS ? `${said.slice(0, SAID_CHARS - 1)}…` : said
  }
  return ''
}

/** The quoted part of `content` and the words around it; null where it has none, or it does not read as JSON. */
export function asData(content: string): { said: string; label: string; quoted: string } | null {
  const found = AS_DATA.exec(content)
  if (!found) return null
  try {
    const quoted: unknown = JSON.parse(found[3])
    // (TO_LEAD's words go on after the quote, ". Decide what…": its full stop is the one before the label.)
    return typeof quoted === 'string'
      ? { said: `${found[1]} ${found[4].replace(/^[.\s]+/, '')}`.trim(), label: found[2].trim(), quoted }
      : null
  } catch {
    return null
  }
}

/** KOLONİ's frame of a part handed on as data: only of a message the server says KOLONİ wrote (`by_koloni`). */
const koloniData = (message: Message) => (message.by_koloni ? asData(message.content) : null)

/** Whether it is folded: a report, long or with KOLONİ's record - KOLONİ's own words are not, but for how GitHub's checks
 *  it watched ended (`ci_watch`). */
const folds = (message: Message, did: boolean) =>
  !!(message.from_agent_id || message.ci_watch) && (did || message.content.trim().split('\n').length > FOLD_LINES)

/** A folded row's head: a caret, then what it says. */
function FoldHead({ open, onToggle, children }: { open: boolean; onToggle: () => void; children: ReactNode }) {
  return (
    <button type="button" className="tool-run-head" aria-expanded={open} onClick={onToggle}>
      <span className="muted" style={{ display: 'grid' }}>
        {open ? <CaretDown size={12} /> : <CaretRight size={12} />}
      </span>
      <span className="tool-run-what">{children}</span>
    </button>
  )
}

/** A part handed on as data: folded under its label; opened, with its real line breaks. */
function DataFold({ label, quoted }: { label: string; quoted: string }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="tool-run">
      <FoldHead open={open} onToggle={() => setOpen(!open)}>
        <strong>{label}</strong>
      </FoldHead>
      {open && <div className="tool-run-body msg-quote">{quoted}</div>}
    </div>
  )
}

/**
 * Another agent's message to the Lead, or KOLONİ's, in the chat (K-r152): in markdown, as the Lead's own (B-362); a
 * report folded to one line - who, how it stands, what it says first - with KOLONİ's record of what it did under it;
 * a part handed on as data folded, with its real line breaks.
 */
export function AgentSaid({ message, from, agent }: { message: Message; from: string; agent?: Agent }) {
  const [open, setOpen] = useState(false)
  const data = koloniData(message)
  // KOLONİ's record - the message's field, never its text - and the words without it (a line in its wording the agent
  // wrote itself stays in them).
  const record = recordOf(message.content, message.record)
  const words = record?.rest ?? message.content
  // A spawn's result opens with KOLONİ's "<its name> finished." / "failed: " / "stopped after …": the line says it.
  const own =
    agent && words.startsWith(`${agent.name} `)
      ? words.slice(agent.name.length + 1).replace(/^(?:finished\.|failed: |stopped after [^\n]*)/, '')
      : words
  const did = record?.line
  if (data) {
    return (
      <div className="msg msg-from">
        <div className="asked-by mono">from KOLONİ</div>
        <div className="markdown">
          <Markdown written>{data.said}</Markdown>
        </div>
        <DataFold label={data.label} quoted={data.quoted} />
      </div>
    )
  }
  if (!folds(message, !!did)) {
    return (
      <div className="msg msg-from">
        <div className="asked-by mono">from {from}</div>
        <div className="markdown">
          <Markdown written>{message.content}</Markdown>
        </div>
      </div>
    )
  }
  const status = agent ? AGENT_STATUS[agent.status][0] : ''
  const said = [status, firstSaid(own)].filter(Boolean).join(' · ')
  return (
    <div className="msg msg-from">
      <div className="tool-run">
        <FoldHead open={open} onToggle={() => setOpen(!open)}>
          <strong>{from}</strong>
          {said && ` · ${said}`}
        </FoldHead>
        {open && (
          <div className="tool-run-body markdown">
            <Markdown written>{words}</Markdown>
          </div>
        )}
      </div>
      {did && <DidBlock line={did} />}
    </div>
  )
}
