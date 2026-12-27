import type { ModelFacts, ModelWindow, Provider, RoleModel } from '../api/types'
import { sourceOf } from '../models/levels'
import { modelName } from '../shell/modelName'
import type { RoleValues } from './roleValues'

/** A model a role's agents may run on. */
export interface MayRun {
  provider_id: string
  /** "": its provider's own, where it names none. */
  model_id: string
}

/** A provider's models open to agents, of one tier where one is named. */
function openModels(provider: Provider, tier: string | null): MayRun[] {
  if (!provider.for_agents || provider.enabled === false) return []
  const listed = provider.models.filter(
    row => row.agents !== false && row.enabled !== false && (!tier || row.tier === tier),
  )
  const named = listed.map(row => row.name)
  // (No list: it runs its default.)
  if (!provider.models.length && !tier) named.push(provider.default_model ?? '')
  return named.map(model_id => ({ provider_id: provider.id, model_id }))
}

/** Where it would run now; none while that is not known. */
function ranNow(providers: Provider[], runs: RoleModel | undefined): MayRun[] {
  const now = runs && providers.find(one => one.name === runs.provider_name)
  return now ? [{ provider_id: now.id, model_id: runs.model_id ?? now.default_model ?? '' }] : []
}

/** What stands after the models tried first: by who picks the role's model. */
function thenRuns(values: RoleValues, providers: Provider[], runs: RoleModel | undefined, isLead: boolean): MayRun[] {
  if (values.provider_id) {
    const own = providers.find(one => one.id === values.provider_id)
    return [{ provider_id: values.provider_id, model_id: values.model_id || own?.default_model || '' }]
  }
  const asNow = ranNow(providers, runs)
  const chat = values.tier === 'conversation' || (isLead && !values.tier)
  // (With models tried first, what it would run on now is one of those: the chat's is not known here.)
  if (chat) return values.models?.length ? [] : asNow
  if (values.tier) return providers.flatMap(one => openModels(one, values.tier))
  const may = providers.filter(one => !values.pick_from || values.pick_from.includes(one.id))
  return values.pick_from?.length === 0 ? asNow : may.flatMap(one => openModels(one, null))
}

/** The models a role's agents may run on: those tried first, then its rule's; each once. */
export function mayRunOn(values: RoleValues, providers: Provider[], runs: RoleModel | undefined, isLead: boolean) {
  const all = [...(values.models ?? []), ...thenRuns(values, providers, runs, isLead)]
  return all.filter(
    (one, at) => all.findIndex(b => b.provider_id === one.provider_id && b.model_id === one.model_id) === at,
  )
}

/** What a model's number may be, as the server takes it (app/api/model_windows.py). */
export const LEAST = 1_000
export const MOST = 100_000_000

export const num = (n: number) => n.toLocaleString('en-US')

/** Where a number is from, in the Models page's words. */
const fromOf = (source: string | null | undefined) =>
  source ? sourceOf({ sources: { source } } as unknown as ModelFacts, 'source') : 'found by KOLONİ'

/** What a model reads: the number you said, else the one found (`automatic`); undefined: neither. */
export function windowOf(windows: ModelWindow[], { provider_id, model_id }: MayRun) {
  const row = windows.find(one => one.provider_id === provider_id && one.model_id === model_id)
  const automatic = row?.context_window ?? null
  if (row?.said_by_you) return { tokens: row.said_by_you, yours: true, automatic, from: 'set by you' }
  return automatic ? { tokens: automatic, yours: false, automatic, from: fromOf(row?.source) } : undefined
}

/** A number you said of a model and the server kept; null: the automatic one again. */
export type Said = MayRun & { tokens: number | null }

/** What was read, with what you said since. */
export function withSaid(windows: ModelWindow[], said: Said[], providers: Provider[]): ModelWindow[] {
  return said.reduce((rows, { provider_id, model_id, tokens }) => {
    // (A provider's own model and its default are one: `window_said`, app/llm/providers.py.)
    const own = providers.find(one => one.id === provider_id)?.default_model ?? ''
    const same = (row: ModelWindow) => row.provider_id === provider_id && (row.model_id || own) === (model_id || own)
    if (!rows.some(same)) return [...rows, { provider_id, model_id, context_window: null, said_by_you: tokens }]
    return rows.map(row => (same(row) ? { ...row, said_by_you: tokens } : row))
  }, windows)
}

/** How much a role's agents read, in a few words: as the model each runs on. */
export function readsSaid(may: MayRun[], windows: ModelWindow[] | undefined): string {
  if (!windows || !may.length) return 'As its model'
  const known = may.flatMap(one => windowOf(windows, one)?.tokens ?? [])
  if (!known.length) return 'As its model, not known yet'
  const [least, most] = [Math.min(...known), Math.max(...known)]
  if (may.length === 1) return `${num(least)} tokens, as ${may[0].model_id ? modelName(may[0].model_id) : 'its model'}`
  return least === most ? `${num(least)} tokens, as its model` : `As its model, ${num(least)} to ${num(most)}`
}
