import { useEffect, useState } from 'react'
import type { RoleModel } from '../api/types'
import { titleOf } from '../agents/agentStatus'
import { modelName } from '../shell/modelName'

/** How many roles the line names before "+N more". */
export const SHOWN = 6
/** What stands in a role's way, cut to this many characters on the line (whole in its title). */
const SHORT = 40

/** A role's model as the line says it: the chat's pick where it runs on the chat's model, else its own, else its
 *  provider's default; and its reason's short form where it would not run there now. */
const ownOf = (row: RoleModel) => (row.model_id ? modelName(row.model_id) : `${row.provider_name}’s default`)
/** Whether a role runs where the chat's model is (the default provider's, where the chat names none): on the pick. */
const onChat = (row: RoleModel) => row.source === 'conversation' || row.source === 'default'

function said(row: RoleModel, picked: string): { text: string; why: string | null } {
  const chat = onChat(row)
  const model = chat ? (picked ? modelName(picked) : 'the chat’s model') : ownOf(row)
  // (A pick not saved yet: what would stop it there is not known before it is saved.)
  const why = chat && (row.model_id ?? '') !== picked ? null : row.cannot_run
  if (!why) return { text: `${titleOf(row.role)} → ${model}`, why: null }
  const short = why.length > SHORT ? `${why.slice(0, SHORT).trimEnd()}…` : why
  return { text: `${titleOf(row.role)} → can’t run: ${short}`, why }
}

/** The Orchestrator's part of the line: the pick's, its role's own, or chosen for each message. */
function head(lead: RoleModel | undefined, auto: boolean): string {
  if (auto) return 'The Orchestrator’s model is chosen for each message.'
  if (lead && !onChat(lead)) return `The Orchestrator runs on its role’s model, ${ownOf(lead)}.`
  return 'This model runs the Orchestrator.'
}

/**
 * Who runs on what in this chat (Q5: the pick is the Orchestrator's, not every agent's), as text under the model's
 * name: each role from who uses what (`/roles/models`, read as the panel opens), one that runs on the chat's model
 * shown on the pick as it changes. Until it is read, or where it could not be, the first sentence alone.
 */
export function RoleModelsLine({
  picked,
  auto,
  onRoleModels,
}: {
  /** The model picked in the panel now, saved or not. */
  picked: string
  /** Orchestrator model: automatic is ticked. */
  auto: boolean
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
  const shown = all ? agents : agents.slice(0, SHOWN)
  return (
    <div className="muted cmd-approval-note role-models-line">
      Applies from the next turn. {head(lead, auto)}
      {agents.length > 0 && (
        <>
          {' '}
          Agents run on their roles’ models:{' '}
          {shown.map((row, at) => {
            const { text, why } = said(row, picked)
            return (
              <span key={row.role} title={why ?? undefined}>
                {at > 0 && ' · '}
                {text}
              </span>
            )
          })}
          {agents.length > SHOWN && (
            <>
              {' · '}
              {/* (Kept where it is either way, so the keyboard's place is not lost.) */}
              <button type="button" className="link-btn" aria-expanded={all} onClick={() => setAll(!all)}>
                {all ? 'fewer' : `+${agents.length - SHOWN} more`}
              </button>
            </>
          )}
        </>
      )}
    </div>
  )
}
