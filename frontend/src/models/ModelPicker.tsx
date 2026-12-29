import { Cpu } from '@phosphor-icons/react'
import { type FormEvent, useEffect, useState } from 'react'
import { errorText } from '../api/client'
import { type Effort, type ModelFacts, type Provider, type RoleModel, type Tier, TIERS } from '../api/types'
import { autoPicked, modelName, pickedWhy } from '../shell/modelName'
import { useConfirm } from '../shell/Confirm'
import { usePanel } from '../shell/usePanel'
import { useApp } from '../state/store'
import { type LoadFacts, LevelOptions, levelsDisabled, levelsKnown, namedLevel, takesOf, useModelFacts } from './levels'
import { type LoadModels, ModelNameInput, ProviderOptions } from './ModelNameInput'
import { RoutingOptions } from './ModelReading'
import type { ModelChange } from './ModelsPage'
import { RoleModelsLine } from './RoleModelsLine'
import { fusionHint, type Routing, routingChoices, routingOf } from './routing'

export interface ModelChoice {
  provider_id: string | null
  model_id: string | null
  /** The Lead's reasoning level here, null for its role's; left out where that was not changed. */
  lead_effort?: Effort | null
}

interface Props {
  providers: Provider[]
  /** The conversation's choice; null means the default provider. */
  providerId: string | null
  modelId: string | null
  /** The Lead's reasoning level in this conversation; null: its role's. */
  leadEffort?: Effort | null
  onSave: (choice: ModelChoice) => Promise<void>
  onModels?: LoadModels
  /** What is known of the model being picked: its levels, and whether it is being retired. */
  onFacts?: LoadFacts
  /** The Lead role's own model, where it has one: the Lead runs on it whatever is picked here. */
  lead?: { provider_id: string | null; model_id: string | null } | null
  /** The chat has had a turn: a model picked now starts with no cache of it. */
  hasHistory?: boolean
  /** Copilot's fusion's routing changed: saved at once, on that model's row alone. */
  onRouting?: (providerId: string, model: ModelChange) => Promise<void>
  /** The providers read again as kept, as the panel opens on Copilot on your GitHub account: what its account offered
   *  when last asked (the plan meter asks it). Opening the panel asks no account (F417). */
  onProviders?: () => Promise<void>
  /** Who uses what in this chat (`/roles/models`), read as the panel opens: the line that says who runs on what. */
  onRoleModels?: () => Promise<RoleModel[]>
}

/**
 * 89k: every turn is a new Claude Code given the whole chat; the cache of its prompt is the
 * model's own, so the first turn on another model writes all of it again.
 * shortcut: how much more is not measured here (a live session's switch cost 0.117 $ for one
 * word, 27 Oct); Claude Code only: Codex's cost of a switch is not measured, say it once it is.
 */
export const SWITCH_COSTS =
  'Another model has no cache of this chat yet: its next answer writes everything it is sent to the cache again, so it costs more.'

/**
 * B-193: the model an agent runs on at a provider where nothing names one: its default, else for a CLI the one KOLONİ
 * names (app/llm/providers.py `stand_in`, the same rule) - of what its list lets agents use, the first of the tier nearest
 * balanced, fast before strongest, else the first. Null: an HTTP provider's own, or a CLI's own default.
 */
function agentsOn(p: Provider | undefined): string | null {
  if (!p || p.default_model || p.kind === 'openai_compat' || p.kind === 'anthropic') return p?.default_model ?? null
  const mine = p.models.filter(m => m.agents !== false && m.enabled !== false)
  const far = (tier: Tier) => Math.abs(TIERS.indexOf(tier) - 1) * 10 + TIERS.indexOf(tier)
  const tiered = mine.filter(m => m.tier).sort((a, b) => far(a.tier!) - far(b.tier!))
  return (tiered[0] ?? mine[0])?.name ?? null
}

/** The same for the chat's own model, the Orchestrator's (`lead_model`, the same rule): on a new install the first of the
 *  list's strongest tier, open to agents or not. */
export function runsOn(p: Provider | undefined): string | null {
  const strongest = p?.strong_lead && p.models.find(m => m.tier === 'strongest' && m.enabled !== false)
  const cli = p?.kind !== 'openai_compat' && p?.kind !== 'anthropic'
  return p?.default_model || (cli && strongest && strongest.name) || agentsOn(p)
}

/** The model a turn would run on with the panel as it is: the name typed, else the provider's ('' unknown). */
const typedOr = (model: string, picked: Provider | undefined, unnamed = runsOn) => model.trim() || unnamed(picked) || ''

/**
 * The button's words, the model first: a narrow chat's "…" cuts the least of it, and the provider and the lead give way
 * (sample C, base.css). `rest`: the name without the lead, where there is no model to put first.
 */
function ButtonLabel({
  provider,
  model,
  rest,
  picked,
}: {
  provider?: string
  model: string | null
  rest: string
  picked: Picked | null
}) {
  return (
    <span className="model-picker-label">
      {provider && model ? (
        <>
          {modelName(model)}
          {picked && ` → ${picked.model}`}
          <span className="model-picker-provider"> · {provider}</span>
        </>
      ) : (
        rest
      )}
    </span>
  )
}

type Picked = { model: string; why: string | null }

/**
 * The model Copilot's auto or fusion picked for this chat's latest turn (its run's Lead, as statusLine.ts reads it: not a
 * comparison's other side), and Copilot's reason (`pickedWhy`): only where that Lead ran on the routing the chat uses now, of
 * that provider. (A turn that starts says nothing until Copilot says its pick.)
 */
function usePicked(provider: string | undefined, routing: string | null): Picked | null {
  const lead = useApp(s => s.conv?.agents.find(a => a.depth === 0 && a.run_id === s.conv?.runs.at(-1)?.id))
  const ours = lead?.model_id && lead.provider_name === provider && lead.model_from === routing && autoPicked(routing)
  return ours
    ? { model: modelName(lead.model_id), why: pickedWhy(lead.effort_note, lead.model_from, lead.model_id) }
    : null
}

/**
 * The button's name and tooltip: what the chat uses (`nowOf`) - and, apart, what Copilot's routing picked for its last turn
 * and why (`usePicked`): that model is not what its agents use. The chat's model is the Orchestrator's, not its agents'.
 */
function buttonWords(label: string, picked: Picked | null) {
  const use = `${label}: this conversation's model - the Orchestrator runs on it; agents run on their roles’ models`
  if (!picked) return { name: `Model: ${label}`, title: use }
  const ran = `Its last answer ran on ${picked.model}${picked.why ? `: ${picked.why}` : '.'}`
  return { name: `Model: ${label}, last picked ${picked.model}`, title: `${use}. ${ran}` }
}

/** What a turn would use right now - the choice, or the first provider - and the button's words for it. */
export function nowOf(providers: Provider[], providerId: string | null, modelId: string | null) {
  const used = providers.find(p => p.id === providerId) ?? providers[0]
  const usedModel = (providerId && modelId) || runsOn(used)
  // A CLI's own default is said (B-193), by the name its own list marks where that was read.
  const cliOwn = used && !usedModel && used.kind !== 'openai_compat' && used.kind !== 'anthropic'
  const own = `’s own default (${used?.own_default ?? 'unknown model'})`
  const rest = used ? `${used.name}${usedModel ? ` · ${modelName(usedModel)}` : cliOwn ? own : ''}` : 'no provider'
  return { used, usedModel, rest, label: rest }
}

/** The same for the Orchestrator itself: on its role's own provider and model, where it has one, as the server does (`resolved`). */
export function leadOn(
  providers: Provider[],
  start: { provider_id: string | null; model_id: string | null },
  lead: Props['lead'],
) {
  const own = providers.find(p => p.id === lead?.provider_id)
  const at = own?.id ?? start.provider_id
  return nowOf(providers, at, (own && lead?.model_id) || (at === start.provider_id ? start.model_id : null))
}

// How each CLI stood as this page asked it for its list: once, and again only after a sign-in or a restart of KOLONİ.
const asked = new Map<string, string>()

/**
 * Where a CLI's own default would be called unknown, its list is read, which marks it: the server keeps that in memory
 * alone. Only the two CLIs that mark one, on their own account; no model is asked.
 */
export function useOwnDefault(p: Provider | undefined, model: string | null) {
  const marks = p && !model && !p.base_url && (p.kind === 'claude_cli' || p.kind === 'codex_cli') ? p.id : null
  const known = !!p?.own_default
  const stands = useApp(s => s.health && (s.health.provider_id === marks ? s.health.state : 'not read'))
  useEffect(() => {
    if (!marks || !stands) return
    if (known) return void asked.delete(marks)
    if (asked.get(marks) === stands) return
    asked.set(marks, stands)
    const { availability, loadProviders } = useApp.getState()
    availability(marks)
      .then(loadProviders)
      .catch(() => {}) // (not told: the name stays unknown)
  }, [marks, known, stands])
}

/**
 * The model whose levels are shown: the one the Lead runs on - its role's own, else the one picked here.
 * shortcut: with "Lead model: automatic" the turn's own pick is not known here; it shows the picked one.
 */
function levelsOf(providers: Provider[], lead: Props['lead'], picked: Provider | undefined, model: string) {
  const own = lead?.provider_id ? providers.find(p => p.id === lead.provider_id) : undefined
  return {
    own,
    providerId: (own ?? picked)?.id ?? null,
    model: own ? (lead?.model_id ?? runsOn(own) ?? '') : model.trim() || (runsOn(picked) ?? ''),
  }
}

/**
 * Whether the pick moves a chat with turns to another Claude Code model. From Claude Code to Claude Code only: from
 * elsewhere there is no cache of it to lose.
 * shortcut: hasHistory counts turns on any provider, so a chat just moved onto Claude Code says it too; count its turns there if that confuses.
 */
function switches(
  hasHistory: boolean,
  used: Provider | undefined,
  picked: Provider | undefined,
  model: string,
  usedModel: string | null,
) {
  return (
    hasHistory &&
    used?.kind === 'claude_cli' &&
    picked?.kind === 'claude_cli' &&
    (picked.id !== used?.id || (model.trim() || runsOn(picked) || '') !== (usedModel || ''))
  )
}

/** The panel open on Copilot on your GitHub account: its provider read again as kept (`onProviders`) - nothing is asked
 *  of its account; a failure says nothing here, the menus stay as they were. */
function useOffers(open: boolean, picked: Provider | undefined, onProviders: Props['onProviders']) {
  const copilot = open && picked?.kind === 'copilot_cli' && !picked.base_url ? picked.id : null
  useEffect(() => {
    if (copilot) onProviders?.().catch(() => {})
  }, [copilot, onProviders])
}

/** Copilot's auto or fusion on your GitHub account, listed on its provider: its routing, saved at once on its Models row. */
function RoutingField({
  provider,
  model,
  onRouting,
}: {
  provider: Provider | undefined
  model: string
  onRouting: Props['onRouting']
}) {
  const [error, setError] = useState<string | null>(null)
  const routed = routingOf(provider, model)
  const row = provider?.models.find(m => m.name === model)
  if (!provider || !routed || !row || !onRouting) return null
  const save = (routing: Routing | null) =>
    onRouting(provider.id, { name: model, routing }).then(
      () => setError(null),
      err => setError(errorText(err)),
    )
  return (
    <div className="field">
      <label htmlFor="pick-routing">Routing</label>
      <select
        id="pick-routing"
        className="input"
        aria-describedby="pick-routing-note"
        value={row.routing ?? ''}
        onChange={e => void save((e.target.value || null) as Routing | null)}
      >
        <option value="">Default</option>
        <RoutingOptions choices={routingChoices(provider, routed, row.routing)} />
      </select>
      <span id="pick-routing-note" className="choice-note">
        {routed === 'fusion' && fusionHint(provider, row.routing)} Saved on its Models row: every chat and agent on{' '}
        {provider.name} · {model} uses it.
      </span>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}

/** Beside a small model picked for the chat, in a line and stopping nobody: its row's tier, else the catalogue's word of it. */
function SmallLead({ picked, model, facts }: { picked?: Provider; model: string; facts?: ModelFacts | null }) {
  if (!model || (picked?.models.find(m => m.name === model)?.tier ?? facts?.tier) !== 'fast') return null
  return (
    <div className="muted cmd-approval-note">
      Small models may skip steps as the Orchestrator. They do well as agents it opens.
    </div>
  )
}

/** This conversation's model: the Orchestrator's (unless its role has its own); agents run on their roles'. */
export function ModelPicker({
  providers,
  providerId,
  modelId,
  leadEffort = null,
  onSave,
  onModels,
  onFacts,
  lead,
  hasHistory = false,
  onRouting,
  onProviders,
  onRoleModels,
}: Props) {
  const [provider, setProvider] = useState(providerId ?? '')
  const [model, setModel] = useState(modelId ?? '')
  const [effort, setEffort] = useState(leadEffort)
  // K-31: a pick not saved is not thrown away by a click elsewhere unasked (as Sub-agents, B-75).
  const changed = provider !== (providerId ?? '') || model.trim() !== (modelId ?? '') || effort !== leadEffort
  const confirm = useConfirm()
  const mayClose = () => {
    // (Esc or a click elsewhere while it asks: back to the panel, as Keep editing.)
    if (confirm.asking) confirm.cancel()
    else if (changed) confirm.ask('Close without saving what you changed?', 'Close without saving')
    return !changed && !confirm.asking
  }
  const { open, setOpen, close, button, panel } = usePanel<HTMLFormElement>(mayClose)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const { used, usedModel, rest, label } = nowOf(providers, providerId, modelId)
  useOwnDefault(used, usedModel)
  const lastPick = usePicked(used?.name, usedModel)
  const words = buttonWords(label, lastPick)
  const picked = providers.find(p => p.id === provider) ?? providers[0]
  const pickedModel = typedOr(model, picked)
  const { own, providerId: lookedUpId, model: lookedUpModel } = levelsOf(providers, lead, picked, model)
  const facts = useModelFacts(open ? onFacts : undefined, lookedUpId, lookedUpModel)
  const takes = takesOf(facts)
  const switching = switches(hasHistory, used, picked, model, usedModel)
  useOffers(open, picked, onProviders)

  function toggle() {
    if (open) {
      if (mayClose()) close()
      return
    }
    setProvider(providerId ?? '')
    setModel(modelId ?? '')
    setEffort(leadEffort)
    setError(null)
    setOpen(true)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await onSave({
        ...(provider
          ? { provider_id: provider, model_id: model.trim() || null }
          : { provider_id: null, model_id: null }),
        ...(effort !== leadEffort ? { lead_effort: effort } : {}),
      })
      close()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  /** The panel: the provider and model for this conversation, and the Orchestrator's level. */
  const pickForm = () => (
    <form
      ref={panel}
      tabIndex={-1}
      className="allow-list-panel"
      aria-label="Model for this conversation"
      onSubmit={submit}
    >
      <div className="kicker">Model for this conversation</div>
      {/* (The button may cut it: here it is whole.) */}
      <div className="muted cmd-approval-note">Now: {label}</div>
      <div className="field">
        <label htmlFor="pick-provider">Provider</label>
        <select
          id="pick-provider"
          className="input"
          value={provider}
          onChange={e => {
            setProvider(e.target.value)
            setModel('')
          }}
        >
          <option value="">Default ({providers[0]?.name ?? 'none'})</option>
          <ProviderOptions providers={providers} />
        </select>
      </div>
      {provider && (
        <div className="field">
          <label htmlFor="pick-model">Model name</label>
          <ModelNameInput
            id="pick-model"
            value={model}
            // (The Anthropic API has no default of its own: with none set, a run is refused.)
            placeholder={
              runsOn(picked) ??
              (picked?.kind === 'anthropic' ? 'Needed: this provider has no default model' : "The provider's default")
            }
            providerId={provider}
            loadModels={onModels}
            onChange={setModel}
          />
        </div>
      )}
      {!own && <SmallLead picked={picked} model={model.trim()} facts={facts} />}
      <RoleModelsLine picked={pickedModel} follows={typedOr(model, picked, agentsOn)} onRoleModels={onRoleModels} />
      {switching && <div className="muted cmd-approval-note">{SWITCH_COSTS}</div>}
      <div className="field">
        <label htmlFor="pick-lead-effort">Thinking</label>
        <select
          id="pick-lead-effort"
          className="input"
          aria-describedby="pick-lead-effort-note"
          disabled={levelsDisabled(takes, effort)}
          value={effort ?? ''}
          onChange={e => setEffort((e.target.value || null) as Effort | null)}
        >
          <LevelOptions takes={takes} value={effort} />
        </select>
        <span id="pick-lead-effort-note" className="choice-note">
          {levelsKnown(takes, namedLevel(facts))} {own ? 'Of the Orchestrator role’s own model. ' : ''}
          {facts?.deprecated ? 'Its model is being retired: it still runs. ' : ''}The Orchestrator’s level here.
          Default: the Orchestrator role’s.
        </span>
      </div>
      <RoutingField provider={picked} model={pickedModel} onRouting={onRouting} />
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <button type="submit" className="btn btn-small btn-primary" disabled={busy}>
        Use this model
      </button>
      {confirm.shown(close)}
    </form>
  )

  return (
    <div className="allow-list model-picker">
      <button
        ref={button}
        type="button"
        className="btn btn-small model-picker-button"
        aria-expanded={open}
        aria-label={words.name}
        title={words.title}
        onClick={toggle}
      >
        <Cpu size={13} />
        <ButtonLabel
          provider={used?.name}
          model={usedModel ?? used?.own_default ?? null}
          rest={rest}
          picked={lastPick}
        />
      </button>
      {open && pickForm()}
    </div>
  )
}
