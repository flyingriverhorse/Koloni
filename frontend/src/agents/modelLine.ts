import type { Provider, Role, RoleModel, RolesActivity } from '../api/types'
import { modelName } from '../shell/modelName'
import { ruleText } from './chart'

export interface ModelLine {
  text: string
  /** "now": at work; "no": it could not run; "yours": your own choice; "": from the record. */
  how: 'now' | 'no' | 'yours' | ''
}

/** What you chose for it; undefined where the Orchestrator picks. */
function yourRule(role: Role, providers: Provider[]): string | undefined {
  if (role.models?.length) return `${modelName(role.models[0].model_id)} first`
  if (role.provider_id && role.model_id) return `Always ${modelName(role.model_id)}`
  return role.provider_id || role.tier ? ruleText(role, providers) : undefined
}

/** A cell's line on its model: at work, then what stands in its way, then your choice, then where it last ran. */
export function modelLine(
  role: Role,
  providers: Provider[],
  runs: RoleModel | undefined,
  activity: RolesActivity | null,
): ModelLine {
  const working = activity?.running[role.name] ?? 0
  if (working > 0) return { text: `${working} at work now`, how: 'now' }
  if (runs?.cannot_run) return { text: `Cannot run: ${runs.cannot_run}`, how: 'no' }
  const yours = yourRule(role, providers)
  if (yours) return { text: yours, how: 'yours' }
  // (Not read, or not read yet: nothing is said of it.)
  if (!activity) return { text: '', how: '' }
  const last = activity.last[role.name]
  if (!last) return { text: 'not opened yet', how: '' }
  return {
    text: `last on ${last.model_id ? modelName(last.model_id) : (last.provider_name ?? 'a model not on record')}`,
    how: '',
  }
}
