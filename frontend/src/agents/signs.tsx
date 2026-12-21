import { useId } from 'react'
import type { Sign } from '../api/types'
import { took } from '../canvas/timeline'
import { useNow } from './useNow'

const MINUTE = 60_000

/** The time now, read again every `ms`: for what is shown only after a while. */
// What a click on the sign does to the node or row it sits on: nothing.
const stop = (event: { stopPropagation: () => void }) => event.stopPropagation()

/** A sign's count in a word, and what it was counted from, by its kind. */
const COUNTED: Record<Sign['kind'], [string, string]> = {
  same_failure: ['same error', 'its own tool calls'],
  same_result: ['same result', 'its own tool calls'],
  same_message: ['same message', 'its own messages'],
}

/**
 * What was counted of an agent's own tool calls or messages, as a chip: the count in a word, the sentence
 * under the pointer and in the panel it opens. A fact, not a judgement.
 * `stopped`: KOLONİ's loop guard ended its work for it - only an old record says so: since 0.2.1 KOLONİ stops no
 * agent for repeating itself, it tells the agent and its opener.
 */
export function SignChip({ sign, stopped = false }: { sign: Sign; stopped?: boolean }) {
  const [word, from] = COUNTED[sign.kind]
  const panel = useId()
  return (
    <>
      <button
        type="button"
        className="tag tag-warn sign-chip nodrag"
        popoverTarget={panel}
        title={sign.text}
        onClick={stop}
        onDoubleClick={stop}
      >
        {sign.count}× {word}
      </button>
      <div
        id={panel}
        popover="auto"
        className="sign-panel nodrag nopan"
        role="dialog"
        aria-label="What was counted"
        onClick={stop}
        onDoubleClick={stop}
      >
        <p>{sign.text}</p>
        <p className="muted">
          Counted from {from}.{' '}
          {stopped ? 'Its work was stopped for it: it went round in circles.' : 'Nothing was stopped for it.'}
        </p>
      </div>
    </>
  )
}

/**
 * How long a running agent has taken no step and had no tool start or end, measured by this browser's clock (R53 G6):
 * "last step 12s ago"; past 5 minutes, "no tool or step for N min" - only that: a model writing a long answer takes no
 * step meanwhile, so it is not said to be stuck; past 20 inside a tool, slow. Nothing is stopped for it. `trail`: what
 * follows it where it says anything (on a canvas node, " · ").
 */
export function Quiet({
  lastEventAt,
  inTool,
  trail = '',
}: {
  lastEventAt: string | null
  inTool: boolean
  trail?: string
}) {
  const now = useNow(1000)
  if (!lastEventAt) return null
  const quiet = now - Date.parse(lastEventAt)
  const minutes = Math.floor(quiet / MINUTE)
  // (In a tool: how long the agent has worked is said on its line, `LiveFacts`.)
  if (inTool && minutes < 20) return null
  const said = inTool
    ? `slow · no tool event for ${minutes} min`
    : minutes < 5
      ? `last step ${took(quiet)} ago`
      : `no tool or step for ${minutes} min`
  return (
    <span className="muted">
      {said}
      {trail}
    </span>
  )
}
