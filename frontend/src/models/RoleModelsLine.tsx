import { useEffect, useState } from 'react'
import type { RoleModel } from '../api/types'
import { titleOf } from '../agents/agentStatus'
import { modelName } from '../shell/modelName'

/** How many groups the line shows, and names in a group, before the rest is folded. */
export const GROUPS = 3
const NAMES = 4
/** What stands in a role's way, cut to this many characters on the line (whole in its title). */
const SHORT = 40

/** Roles that run on one model - or one role that cannot run, with why (`why`). */
interface Group {
  label: string
  roles: string[]
  why: string | null
}

const ownOf = (row: RoleModel) => (row.model_id ? modelName(row.model_id) : `${row.provider_name}’s default`)

/** Why a role would not run where it does now; none for one on the chat's model where the pick is not the saved one
 *  (what would stop it on a pick not saved is not known before it is saved). */
function whyNot(row: RoleModel, follows: string): string | null {
  return row.follows_chat && (row.model_id ?? '') !== follows ? null : row.cannot_run
}

/** The agents by the model each runs on, the chat's pick first (`follows_chat`: it follows the pick as it changes). */
function grouped(agents: RoleModel[], follows: string): Group[] {
  const chat = follows ? modelName(follows) : 'the chat’s model'
  const byLabel = new Map<string, Group>([[chat, { label: chat, roles: [], why: null }]])
  const alone: Group[] = []
  for (const row of agents) {
    const why = whyNot(row, follows)
    if (why) {
      alone.push({ label: `${titleOf(row.role)} can’t run`, roles: [], why })
      continue
    }
    const label = row.follows_chat ? chat : ownOf(row)
    if (!byLabel.has(label)) byLabel.set(label, { label, roles: [], why: null })
    byLabel.get(label)!.roles.push(titleOf(row.role))
  }
  return [...byLabel.values(), ...alone].filter(group => group.roles.length > 0 || group.why)
}

/** One group as text: "gpt-6.1-sol: Coder, Tester +2", or "Coder can’t run: Only these …" (whole in its title). */
function Said({ group, all }: { group: Group; all: boolean }) {
  if (group.why) {
    const short = group.why.length > SHORT ? `${group.why.slice(0, SHORT).trimEnd()}…` : group.why
    return <span title={group.why}>{`${group.label}: ${short}`}</span>
  }
  const names = all ? group.roles : group.roles.slice(0, NAMES)
  const more = group.roles.length - names.length
  return <span>{`${group.label}: ${names.join(', ')}${more > 0 ? ` +${more}` : ''}`}</span>
}

/** The Orchestrator's part of the line: the pick's, or its role's own. */
function head(lead: RoleModel | undefined): string {
  if (lead && !lead.follows_chat) return `The Orchestrator runs on its role’s model, ${ownOf(lead)}.`
  return 'This model runs the Orchestrator and leads the work: a strong one is worth it.'
}

/** What folds the rest: "+N more" (the roles of the groups not shown), "all" where only names are cut, or "fewer". */
function foldWords(groups: Group[], all: boolean): string | null {
  if (all) return 'fewer'
  const hidden = groups.slice(GROUPS).reduce((sum, group) => sum + Math.max(1, group.roles.length), 0)
  if (hidden) return `+${hidden} more`
  return groups.some(group => group.roles.length > NAMES) ? 'all' : null
}

/**
 * Who runs on what in this chat (Q5: the pick is the Orchestrator's, not every agent's), as text under the model's
 * name, from who uses what (`/roles/models`, read as the panel opens): the agents grouped by model, those on the chat's
 * model first and shown on the pick as it changes - or, where every one is, "Agents run on this model too." Until it
 * is read, or where it could not be, the first sentence alone.
 */
export function RoleModelsLine({
  picked,
  follows = picked,
  onRoleModels,
}: {
  /** The model picked in the panel now, saved or not. */
  picked: string
  /** What an agent on the chat's model runs on: that one, but where none is named the Orchestrator's may be a stronger one. */
  follows?: string
  onRoleModels?: () => Promise<RoleModel[]>
}) {
  const [rows, setRows] = useState<RoleModel[] | null>(null)
  const [all, setAll] = useState(false)
  useEffect(() => {
    onRoleModels?.().then(setRows, () => setRows(null))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- (once as the panel opens: its caller's function is new each render)
  }, [])
  const lead = rows?.find(row => row.role === 'Lead')
  const agents = (rows ?? []).filter(row => row !== lead)
  const together =
    follows === picked && agents.length > 0 && agents.every(row => row.follows_chat && !whyNot(row, follows))
  const groups = together ? [] : grouped(agents, follows)
  const fold = foldWords(groups, all)
  return (
    <div className="muted cmd-approval-note role-models-line">
      Applies from the next answer. {head(lead)}
      {together && (lead?.follows_chat ? ' Agents run on this model too.' : ' Agents run on the model picked here.')}
      {groups.length > 0 && (
        <>
          {' '}
          Agents run on their roles’ models:{' '}
          {(all ? groups : groups.slice(0, GROUPS)).map((group, at) => (
            <span key={group.label}>
              {at > 0 && ' · '}
              <Said group={group} all={all} />
            </span>
          ))}
          {fold && (
            <>
              {' · '}
              {/* (Kept where it is either way, so the keyboard's place is not lost.) */}
              <button type="button" className="link-btn" aria-expanded={all} onClick={() => setAll(!all)}>
                {fold}
              </button>
            </>
          )}
        </>
      )}
    </div>
  )
}
