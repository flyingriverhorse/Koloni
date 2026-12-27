import { Plus } from '@phosphor-icons/react'
import { useState } from 'react'
import { useCardDraft } from './cardDrafts'
import { chosenPlan, planCovered, planParts, planSteps } from './planText'

/** The lines the user adds to a plan, kept as one draft: a line each they added, and last the one being typed. */
function useOwnLines(box: string) {
  const { value, set, on } = useCardDraft(box, '', (typing, was) =>
    [...was.split('\n').slice(0, -1), typing].join('\n'),
  )
  const lines = value.split('\n')
  const added = lines.slice(0, -1)
  const typed = lines[lines.length - 1]
  return { added, typed, on, add: () => typed.trim() && set([...added, typed.trim(), ''].join('\n')) }
}

/** What the user made of a plan's steps on its card, and the plan's text with it. `box`: where what they add is kept. */
export function usePlanSteps(text: string, box: string) {
  const found = planSteps(planParts(text).plain)
  const { added, typed, on, add } = useOwnLines(box)
  // The rows taken out, by their place: the plan's steps first, then the added lines.
  const [out, setOut] = useState<number[]>([])
  const all = [...(found ?? []), ...added.map(title => ({ title, detail: 'added by you' }))]
  const planned = found?.length ?? 0
  const left = all.length - out.length
  const none = found !== null && left === 0 && !typed.trim()
  // (Words typed and not yet added count as added: Approve never drops them unseen.)
  const more = [...added.filter((_, i) => !out.includes(planned + i)), ...(typed.trim() ? [typed.trim()] : [])]
  const gone = (found ?? []).map(step => step.line).filter((_, i) => out.includes(i))
  return {
    has: found !== null,
    /** The boxes say all the plan does: else the card says that its text says more. */
    covers: planCovered(text, found),
    all,
    typed,
    on,
    isOut: (at: number) => out.includes(at),
    turn: (at: number) => setOut(was => (was.includes(at) ? was.filter(one => one !== at) : [...was, at])),
    add,
    /** The plan's text with what was left out and added; undefined: as it was proposed. */
    text: gone.length || more.length ? chosenPlan(text, gone, more) : undefined,
    none,
    label: none ? 'Choose a step' : out.length && left ? `Approve ${left} of ${all.length} steps` : 'Approve',
  }
}

type StepsProps = { plan: ReturnType<typeof usePlanSteps>; disabled: boolean }

/** The steps of a proposed plan, each a checkbox; a plan with no list to read has none. */
export function PlanSteps({ plan, disabled }: StepsProps) {
  if (!plan.has) return null
  return (
    <ul className="plan-steps" aria-label="Steps of the plan">
      {plan.all.map((step, at) => (
        <li key={at}>
          <label>
            <input type="checkbox" checked={!plan.isOut(at)} disabled={disabled} onChange={() => plan.turn(at)} />
            <span>
              {step.title}
              {step.detail && <small>{step.detail}</small>}
            </span>
          </label>
        </li>
      ))}
    </ul>
  )
}

/** Under them, a line for the user's own. */
export function PlanAdd({ plan, disabled }: StepsProps) {
  if (!plan.has) return null
  return (
    <form
      className="plan-add"
      onSubmit={e => {
        e.preventDefault()
        plan.add()
      }}
    >
      <input
        className="input"
        aria-label="Add to the plan"
        placeholder="Add something to do or to look at…"
        maxLength={500}
        value={plan.typed}
        disabled={disabled}
        {...plan.on}
      />
      <button type="submit" className="btn btn-small" disabled={disabled || !plan.typed.trim()}>
        <Plus size={13} />
        Add
      </button>
    </form>
  )
}
