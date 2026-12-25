import { Plus } from '@phosphor-icons/react'
import { useState } from 'react'
import { chosenPlan, planCovered, planParts, planSteps } from './planText'

/** What the user made of a plan's steps on its card, and the plan's text with it. */
export function usePlanSteps(text: string) {
  const found = planSteps(planParts(text).plain)
  const [added, setAdded] = useState<string[]>([])
  // The rows taken out, by their place: the plan's steps first, then the added lines.
  const [out, setOut] = useState<number[]>([])
  const [typed, setTyped] = useState('')
  const all = [...(found ?? []), ...added.map(title => ({ title, detail: 'added by you' }))]
  const planned = found?.length ?? 0
  const left = all.length - out.length
  const none = found !== null && left === 0 && !typed.trim()
  // (Words typed and not yet added count as added: Approve never drops them unseen.)
  const own = [...added.filter((_, i) => !out.includes(planned + i)), ...(typed.trim() ? [typed.trim()] : [])]
  const gone = (found ?? []).map(step => step.line).filter((_, i) => out.includes(i))
  return {
    has: found !== null,
    /** The boxes say all the plan does: else its text stands open beside them. */
    covers: planCovered(text, found),
    all,
    typed,
    setTyped,
    isOut: (at: number) => out.includes(at),
    turn: (at: number) => setOut(was => (was.includes(at) ? was.filter(one => one !== at) : [...was, at])),
    add: () => {
      if (!typed.trim()) return
      setAdded(was => [...was, typed.trim()])
      setTyped('')
    },
    /** The plan's text with what was left out and added; undefined: as it was proposed. */
    text: gone.length || own.length ? chosenPlan(text, gone, own) : undefined,
    none,
    label: none ? 'Choose a step' : out.length && left ? `Approve ${left} of ${all.length} steps` : 'Approve',
  }
}

/** The steps of a proposed plan, each a checkbox, and a line for the user's own; a plan with no list to read has none. */
export function PlanSteps({ plan, disabled }: { plan: ReturnType<typeof usePlanSteps>; disabled: boolean }) {
  if (!plan.has) return null
  return (
    <>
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
          onChange={e => plan.setTyped(e.target.value)}
        />
        <button type="submit" className="btn btn-small" disabled={disabled || !plan.typed.trim()}>
          <Plus size={13} />
          Add
        </button>
      </form>
    </>
  )
}
