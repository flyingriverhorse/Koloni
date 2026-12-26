import type { Provider } from '../api/types'
import type { ListedModel } from './ModelsPage'

export type Routing = NonNullable<Provider['models'][number]['routing']>

/** Copilot's routings of its own auto and fusion (its 1.0.114 package: `AutoTier`, `FusionTier`), as shown. Since 0.1.13
 *  fusion is the one routed row on your GitHub account (Fusion Standard is Auto's balance, measured 10 Dec 2026); its Fast
 *  is Auto's hidden Fast tier, sent as `--model auto --auto-tier fast`. */
export const ROUTINGS: Record<'auto' | 'fusion', [Routing, string][]> = {
  auto: [
    ['efficiency', 'Efficiency'],
    ['balance', 'Balance'],
    ['intelligence', 'Intelligence'],
    ['fast', 'Fast'],
  ],
  fusion: [
    ['standard', 'Standard'],
    ['high', 'High'],
    ['max', 'Max'],
    ['fast', 'Fast'],
  ],
}

/** What a routing does, for its select's title. */
export const ROUTING_WHY: Record<'auto' | 'fusion', string> = {
  auto: 'How Copilot’s auto picks the model for each request. Default: Copilot’s own.',
  fusion:
    'How Copilot picks the model for each request. High and Max run each request on several models and keep one: they cost more. Fast is Copilot’s hidden fast tier. Default: Standard where your plan has it on, else Fast where that is on, else Copilot’s own. A tier your plan has off is never sent.',
}

/** What fusion's routing says where the row names none and its account has neither Standard nor Fast on
 *  (`copilot_offers.fusion_routing`): with a tier of Auto's on, Default sends plain auto; else, with Fusion High or Max
 *  on, fusion with no tier. Null otherwise: Default is Standard, else Fast, as its title says. */
export function fusionHint(provider: Provider | null | undefined, routing: Routing | null | undefined): string | null {
  const enabled = (provider?.offers?.tiers ?? []).filter(t => t.enabled)
  const on = enabled.map(fusionOf)
  if (routing || on.includes('standard') || on.includes('fast')) return null
  if (enabled.some(t => t.type === 'auto'))
    return 'Default runs as plain auto (Copilot picks the tier): your plan has no Fusion Standard.'
  return on.some(tier => tier === 'high' || tier === 'max') ? 'Pick a tier: your plan has no Fusion Standard.' : null
}

/** A routing as its select offers it; `off`: why the account does not offer it now (null: it does). */
export interface RoutingChoice {
  value: Routing
  label: string
  off: string | null
}

/** What an option the account does not offer says after its name; the account's own words are its title. */
export const NOT_ON_PLAN = 'not on your plan'

/**
 * The routings a row's select offers. Once Copilot's account was asked (`provider.offers`): only its own tiers, by
 * its own names (Standard is balance), one it has off dimmed with its why, and the row's own one that it does not list
 * kept, dimmed - Fusion's from every tier with a Fusion routing, as the server reads them (`copilot_offers.offered`). Before it
 * was asked: every routing the package knows.
 */
export function routingChoices(
  provider: Provider | null | undefined,
  routed: 'auto' | 'fusion',
  current?: Routing | null,
): RoutingChoice[] {
  const known = new Map(ROUTINGS[routed])
  const tiers = provider?.offers?.tiers ?? []
  if (tiers.length === 0) return ROUTINGS[routed].map(([value, label]) => ({ value, label, off: null }))
  // Auto's by their ids; Fusion's by the routing any tier takes for it (its `fusion`: Standard is an auto tier's), and
  // Auto's Fast as fusion's Fast (`copilot_offers._routing`).
  const choices = tiers.flatMap(t => {
    const value = (routed === 'auto' ? t.type === 'auto' && t.id : fusionOf(t)) as Routing | false | null | undefined
    return value && known.has(value) ? [{ value, label: t.name, off: t.enabled ? null : (t.why ?? NOT_ON_PLAN) }] : []
  })
  if (current && !choices.some(c => c.value === current))
    choices.push({ value: current, label: known.get(current) ?? current, off: NOT_ON_PLAN })
  return choices
}

/** The routing fusion's row takes for one of the account's tiers: its Fusion one; Fast for Auto's Fast tier, Standard
 *  for Auto's own balance with none (sent as Auto's balance: `copilot_offers.fusion_routing`). */
function fusionOf(tier: NonNullable<Provider['offers']>['tiers'][number]): string | null | undefined {
  if (tier.fusion || tier.type !== 'auto') return tier.fusion
  return tier.id === 'fast' ? 'fast' : tier.id === 'balance' ? 'standard' : null
}

/** The routings a model takes: Copilot's fusion on your GitHub account (its one routed row since 0.1.13); null for any
 *  other, an `auto` typed by hand too. */
export function routingOf(
  provider: Provider | null | undefined,
  model: string | null | undefined,
): 'auto' | 'fusion' | null {
  return provider?.kind === 'copilot_cli' && !provider.base_url && model === 'fusion' ? model : null
}

/** A provider's list as its Models tab saves it, with one model's routing changed (null: Copilot's default). (No
 *  notes: the server keeps them, one the chat wrote since this page was read too.) */
export function withRouting(provider: Provider, model: string, routing: Routing | null): ListedModel[] {
  return provider.models.map(m => ({
    name: m.name,
    tier: m.tier ?? null,
    agents: provider.for_agents && m.agents !== false,
    ...(m.name === model && { routing }),
  }))
}
