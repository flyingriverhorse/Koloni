import type { PlanTab, Question } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'

/** The card's option that picks a plan, as the server words it (app/agent/candidates_plans.py OPTION). */
export const planOption = (tab: Pick<PlanTab, 'name'>) => `${tab.name}'s plan`

/** The card's options that are no plan's (app/agent/candidates_plans.py: NO_PLAN, and Stop). */
const NOT_A_PLAN = new Set(['Stop', 'End with no plan'])

/** The plans a turn's candidates wrote (Plan first with /candidates), as its row holds them - the open chat's, or another's on Ready for you; null: none. */
function plansOf(chats: (ConvState | null)[], runId: string): PlanTab[] | null {
  for (const chat of chats) {
    const rows = [...(chat?.conversation.teams ?? []), ...(chat?.runs.find(run => run.id === runId)?.teams ?? [])]
    const plans = rows.find(row => row.state?.run_id === runId && row.state.plans?.length)?.state?.plans
    if (plans) return plans
  }
  return null
}

/**
 * The plans a card's options pick, where it is the plans' card: KOLONİ's own (`leave`), still asked, every option a
 * written plan's or one that is no plan's - its other options (Stop) are the card's own. Null: any other card, or one
 * from before the plans were kept (it renders as ever).
 */
export function planCard(plans: PlanTab[] | null, question: Question): { plans: PlanTab[]; rest: string[] } | null {
  if (!plans?.length || !question.leave || question.status !== 'pending') return null
  const offered = new Set(plans.filter(tab => tab.state === 'written').map(planOption))
  const fits = question.options.every(option => offered.has(option) || NOT_A_PLAN.has(option))
  if (!fits || [...offered].some(option => !question.options.includes(option))) return null
  return { plans, rest: question.options.filter(option => !offered.has(option)) }
}

/** `planCard` of a question, from the page's store. */
export function usePlanCard(question: Question) {
  const plans = useApp(s => plansOf([s.conv, ...Object.values(s.readyChats)], question.run_id))
  return planCard(plans, question)
}
