import { useState } from 'react'
import type { Agent } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { titleOf } from './agentStatus'
import { type Finding, type Look, becameWords, looksOf } from './foundWords'

/** The most lines of a look in the chat before it is opened. */
const LINES = 5
const WHOSE = 'What the Orchestrator says became of it. KOLONİ does not check it.'

/** What each look of an agent found, a line each, and what became of it. In the chat (`short`) three lines of each, five of a
 *  look; in the agent's panel all of it, with the role each is for. */
export function Found({ state, agent, short = false }: { state: ConvState; agent: Agent; short?: boolean }) {
  const looks = looksOf(state, agent)
  if (!looks.some(look => look.findings.length)) return null
  const name = titleOf(agent.name || agent.role_name)
  return (
    <div className={`found${short ? ' found-short' : ''}`}>
      {looks.map((look, i) => (
        <LookList
          key={look.id}
          look={look}
          short={short}
          head={looks.length > 1 ? `Look ${i + 1}` : ''}
          label={looks.length > 1 ? `What ${name} found, look ${i + 1}` : `What ${name} found`}
        />
      ))}
    </div>
  )
}

function LookList({ look, short, head, label }: { look: Look; short: boolean; head: string; label: string }) {
  const [open, setOpen] = useState(false)
  const all = look.findings
  const more = short ? all.length - LINES : 0
  return (
    <section aria-label={label}>
      {head && (
        <div className="found-head muted" aria-hidden>
          {head}
          {!all.length && ' · found nothing'}
        </div>
      )}
      {!all.length && <span className="visually-hidden">Found nothing</span>}
      {all.length > 0 && (
        <ul className={open ? 'found-open' : undefined}>
          {(more > 0 && !open ? all.slice(0, LINES) : all).map((one, i) => (
            <li key={i}>
              <span className="found-what" title={short ? one.what : undefined}>
                {one.what}
              </span>{' '}
              <End one={one} unsaid={look.unsaid} short={short} />
            </li>
          ))}
        </ul>
      )}
      {more > 0 && (
        <button type="button" className="link-btn found-more" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? 'Show less' : `Show ${more} more`}
        </button>
      )}
    </section>
  )
}

/** A line's end: that it is a suggestion, and what became of it. In the panel its kind and the role it is for stand there too. */
function End({ one, unsaid, short }: { one: Finding; unsaid: string; short: boolean }) {
  const idea = one.blocking === false
  const became = becameWords(one, unsaid)
  return (
    <span className="found-end muted">
      {short ? (
        idea && 'suggestion'
      ) : (
        <>
          ({one.kind}
          {idea && ', suggestion'}) <span className="mono">→ {one.role ?? 'no role named'}</span>
        </>
      )}
      {became && (
        <>
          {(idea || !short) && ' · '}
          <span className={`found-${one.became ?? 'unsaid'}`} title={one.became ? WHOSE : undefined}>
            {became}
          </span>
        </>
      )}
    </span>
  )
}
