import { CaretRight } from '@phosphor-icons/react'
import { useState } from 'react'
import type { Agent } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { titleOf } from './agentStatus'
import { Markdown } from '../chat/Markdown'
import { type Look, isAnswered, looksOf, looksSaid } from './foundLooks'
import { FoundMark } from './FoundMark'
import { type Finding, becameWords, foundState, isMended } from './foundWords'

/** The most lines of a look in the chat before it is opened. */
const LINES = 5
const WHOSE = 'What the Orchestrator says became of it. KOLONİ does not check it.'

/** How what each look of an agent found stands, then a line for each, and what became of it. In the chat (`short`) three lines
 *  of each, five of a look, and once the answer is over one line for all of it, that opens; in the agent's panel all of it,
 *  with the role each is for. */
export function Found({ state, agent, short = false }: { state: ConvState; agent: Agent; short?: boolean }) {
  const looks = looksOf(state, agent)
  if (!looks.length) return null
  const name = titleOf(agent.name || agent.role_name)
  const lists = looks.map((look, i) => (
    <LookList
      key={look.id}
      look={look}
      short={short}
      head={looks.length > 1 ? `Look ${i + 1}` : ''}
      label={looks.length > 1 ? `What ${name} found, look ${i + 1}` : `What ${name} found`}
    />
  ))
  if (!short || !isAnswered(state, agent)) return <div className={`found${short ? ' found-short' : ''}`}>{lists}</div>
  const { look, words } = looksSaid(looks)
  return (
    <details className="found found-short found-fold">
      <summary>
        <FoundMark look={look} />
        <span>
          {name}: {words[0].toLowerCase()}
          {words.slice(1)}
        </span>
        <CaretRight size={12} className="turn-steps-caret" aria-hidden />
      </summary>
      {lists}
    </details>
  )
}

function LookList({ look, short, head, label }: { look: Look; short: boolean; head: string; label: string }) {
  const [open, setOpen] = useState(false)
  const all = look.findings
  const more = short ? all.length - LINES : 0
  const state = foundState(all, look)
  return (
    <section aria-label={label}>
      <div className="found-head">
        <FoundMark look={state.look} />
        <span>
          {head && `${head}: `}
          {state.words}
        </span>
      </div>
      {all.length > 0 && (
        <ul className={open ? 'found-open' : undefined}>
          {(more > 0 && !open ? all.slice(0, LINES) : all).map((one, i) => (
            <li key={i}>
              <FoundMark look={foundState([one], look).look} />
              <div className="found-what markdown" title={short ? one.what : undefined}>
                <Markdown written>{one.what}</Markdown>
              </div>{' '}
              <End one={one} look={look} short={short} />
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
function End({ one, look, short }: { one: Finding; look: Look; short: boolean }) {
  const idea = one.blocking === false
  const became = becameWords(one, look)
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
          <span className={isMended(one) ? 'found-is-done' : undefined} title={one.became ? WHOSE : undefined}>
            {became}
          </span>
        </>
      )}
    </span>
  )
}
