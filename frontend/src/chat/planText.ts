import type { Run } from '../api/types'

/** Who wrote a plan (slice 49), as the card, the canvas and the inspector say it. */
export function plannedBy(plan: NonNullable<Run['plan']>): string {
  // (One of the user's candidates' plans, picked on its card: Plan first with /candidates.)
  if (plan.picked) return `Approved plan · ${plan.picked}’s, picked by you`
  return `Planned by ${plan.model_id ?? 'a model not on record'} · ${plan.strongest ? 'the team’s strongest model' : 'this conversation’s model'}`
}
