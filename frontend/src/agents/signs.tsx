import { useId } from 'react'
import type { Sign } from '../api/types'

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
