import type { Effort, Role, Tier } from '../api/types'
import { toolsBack } from './sides'

/** What a role is made of, as its page sets it. */
export interface RoleValues {
  name: string
  description: string
  instructions: string
  tools: string[]
  /** The role's own model; null follows the conversation. */
  provider_id: string | null
  model_id: string | null
  /** K-rol-model-sirasi: tried first, in this order; one not had now is passed over. null: none. */
  models: Role['models']
  /** Without a model of its own: always the first model of this tier (your rule); null: the Lead picks, from `tier_min` to `tier_max`. */
  tier: Role['tier']
  tier_min: Tier | null
  tier_max: Tier | null
  /** Its category's key (slice 63b). */
  kind: string
  /** The providers (ids) that may be picked for a sub-agent of this role; null: all in the team guide, empty: none. */
  pick_from: string[] | null
  /** How many tokens one agent of this role may use; null: no limit of the role's. */
  max_tokens: number | null
  /** Its agents' reasoning level, and the most one asked for a task may get; null: the model's own, no most. */
  effort: Effort | null
  max_effort: Effort | null
  /** The skills (their names) its agents are given. */
  skills: string[]
  /** 89g: also offered to a Claude Code or Copilot Lead as one of its own sub-agents. */
  inside_cli: boolean
}

export const EMPTY: RoleValues = {
  name: '',
  description: '',
  instructions: '',
  tools: [],
  provider_id: null,
  model_id: null,
  models: null,
  tier: null,
  tier_min: null,
  tier_max: null,
  kind: 'build',
  pick_from: null,
  max_tokens: null,
  effort: null,
  max_effort: null,
  skills: [],
  inside_cli: false,
}

const KEYS = Object.keys(EMPTY) as (keyof RoleValues)[]
/** A role's own values, and nothing else of it. */
export const valuesOf = (role: Role): RoleValues =>
  Object.fromEntries(KEYS.map(key => [key, role[key]])) as unknown as RoleValues

/** What is changed of a role in one go: only these fields are sent. */
export type RoleChange = Partial<RoleValues & Pick<Role, 'enabled' | 'mcp'>>

/** What takes a change back from the role as it is `now`: of `keys` those it moved, as they were; of the tools only
 *  those it moved. */
export function backFrom(
  before: Role,
  after: Role,
  now: Role,
  keys = [...KEYS, 'mcp'] as (keyof RoleChange)[],
): RoleChange {
  const moved = keys.filter(key => JSON.stringify(before[key]) !== JSON.stringify(after[key]))
  return Object.fromEntries(
    moved.map(key => [key, key === 'tools' ? toolsBack(before.tools, after.tools, now.tools) : before[key]]),
  )
}
