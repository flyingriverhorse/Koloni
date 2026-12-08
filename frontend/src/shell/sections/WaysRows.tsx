import { GUIDE } from '../guide'
import type { Field } from './Limits'
import { Row } from './part'

/** Under More limits: how many Candidates a chat's Orchestrator may open, and where a new Evolve's rounds start. Saved
 *  only: the chat's Candidates and the recipe editor's + Evolve, which read them, come after them. (A file of its own:
 *  Limits.tsx exports a hook, and a component beside it would be one more fast-refresh warning.) */
export function WaysRows({ ways, rounds }: { ways: Field<number | undefined>; rounds: Field<number | undefined> }) {
  return (
    <>
      <Row
        label="Candidates at most"
        from={ways.from}
        htmlFor="candidates-most"
        doc={GUIDE.settingsLimits}
        why="When you ask for Candidates in a chat, the Orchestrator decides how many to open, at most this many - each one an agent run. A number you type with the request may not ask for more."
        warn={ways.value === undefined && <span className="choice-note">A whole number from 2 to 5.</span>}
      >
        <input
          id="candidates-most"
          className="input mono set-short"
          inputMode="numeric"
          value={ways.text}
          aria-invalid={ways.value === undefined || undefined}
          onChange={e => ways.set(e.target.value)}
        />
      </Row>
      <Row
        label="Evolve rounds"
        from={rounds.from}
        htmlFor="evolve-rounds"
        doc={GUIDE.settingsLimits}
        why="Where a new Evolve starts: one added to a recipe, or asked for in a chat with /evolve. Each recipe’s Evolve part keeps its own."
        warn={
          <span className="choice-note">
            {rounds.value === undefined ? 'A whole number from 2 to 6.' : 'Rounds in all, the first one too.'}
          </span>
        }
      >
        <input
          id="evolve-rounds"
          className="input mono set-short"
          inputMode="numeric"
          value={rounds.text}
          aria-invalid={rounds.value === undefined || undefined}
          onChange={e => rounds.set(e.target.value)}
        />
      </Row>
    </>
  )
}
