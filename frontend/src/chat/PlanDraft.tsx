import type { Run } from '../api/types'
import { useApp } from '../state/store'
import { cardKey } from './cardDrafts'
import { Markdown } from './Markdown'
import { usePlanSteps } from './PlanSteps'
import { meanwhilePlan, stalePlan } from './planText'

const line = {
  proposed: 'A draft. Approve or change it on its card in the chat.',
  approved: 'Approved.',
  rejected: 'Turned down.',
}

interface Props {
  run: Run
  plan: NonNullable<Run['plan']>
  stale: boolean
  /** An answer after it is being written (`isMeanwhile`). */
  meanwhile: boolean
}

export function PlanDraft({ run, plan, stale, meanwhile }: Props) {
  const card = cardKey(run.conversation_id, run.id)
  const edit = useApp(s => s.drafts[`${card}edit`])
  const steps = usePlanSteps(plan.text, `${card}add`)
  const text = plan.status === 'proposed' && !stale ? (edit ?? steps.reading()) : plan.text
  return (
    <div className="view-body" tabIndex={0} role="group" aria-label={plan.design ? 'Design' : 'Plan'}>
      <div className="view-md markdown">
        <p className="muted" role="status">
          {stale && plan.status === 'proposed'
            ? (meanwhile ? meanwhilePlan : stalePlan)(plan.design ? 'design' : 'plan')
            : line[plan.status]}
        </p>
        <Markdown written>{text}</Markdown>
      </div>
    </div>
  )
}
