import type { Provider } from '../../api/types'
import { runsOn } from '../../models/ModelPicker'
import { modelName } from '../modelName'

/** A choice's value in a list of models: its provider and its model ('': the provider's default). */
export const keyOf = (provider: string, model: string | null) => `${provider}\n${model ?? ''}`

/** A list value as (provider, model); '' is neither: the first KOLONİ would take. */
export function split(value: string): [provider: string | null, model: string | null] {
  if (!value) return [null, null]
  const [provider, model] = value.split('\n')
  return [provider, model || null]
}

/** Switched on, and of a kind KOLONİ still runs (`off_why`). */
const on = (p: Provider) => p.enabled !== false && !p.off_why

/** Whether a new chat may start on it now - as the server's `app.llm.providers.allowed` holds the model its first
 *  message names (`runsOn`): the provider there and on; that model not a row switched off, and with "Only these models"
 *  one of the list; with no model at all, not every row switched off, nor an Anthropic provider (`new_chat`). */
export function usable(providers: Provider[], providerId: string, modelId: string | null): boolean {
  const p = providers.find(one => one.id === providerId)
  if (!p || !on(p)) return false
  const model = modelId || runsOn(p)
  if (!model)
    return p.kind !== 'anthropic' && !p.only_listed && (!p.models.length || p.models.some(m => m.enabled !== false))
  const row = p.models.find(m => m.name === model)
  return row ? row.enabled !== false : !p.only_listed
}

/** Each switched-on provider in the Models page's order: its default - whatever that is, so the model it is today is in the
 *  list again on its own where KOLONİ chose it (`runsOn`) -, then each model of its list that is on. */
export function newChatModels(providers: Provider[]): [value: string, label: string][] {
  return providers.filter(on).flatMap(p => {
    const runs = runsOn(p)
    const own: [string, string][] = usable(providers, p.id, null)
      ? [[keyOf(p.id, null), runs ? `${p.name} · ${modelName(runs)} (default)` : `${p.name}’s own default`]]
      : []
    const listed = p.models.filter(m => m.enabled !== false && m.name !== p.default_model)
    return [...own, ...listed.map((m): [string, string] => [keyOf(p.id, m.name), `${p.name} · ${modelName(m.name)}`])]
  })
}

/** The name a choice goes by where the list does not hold it: its model, else its provider's default. */
export function goneName(providers: Provider[], value: string) {
  const [providerId, modelId] = split(value)
  return modelId ?? `${providers.find(p => p.id === providerId)?.name ?? 'A provider gone since'}’s own default`
}

/** Whether what was chosen cannot be used now. */
export function gone(providers: Provider[], value: string) {
  const [providerId, modelId] = split(value)
  return providerId !== null && !usable(providers, providerId, modelId)
}
