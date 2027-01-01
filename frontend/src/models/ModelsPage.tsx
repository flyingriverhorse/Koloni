import { Plus } from '@phosphor-icons/react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { errorText } from '../api/client'
import type {
  Availability,
  ClaudeSessionSetup,
  CatalogueDraft,
  CatalogueFill,
  CatalogueUpdate,
  FillAll,
  FilledProvider,
  Limits,
  LocalServer,
  LocalServerConfig,
  ModelInput,
  ModelLately,
  ModelsKnown,
  Price,
  Provider,
  ProviderTest,
  Suggestion,
  Tier,
  TierOrder,
  Tiers,
  Usage,
} from '../api/types'
import { useConfirm } from '../shell/Confirm'
import { limitUnkept } from '../usage/cost'
import { AddProvider, type Have, type Way } from './AddProvider'
import { paidOf, readingOf } from './cards'
import { FillTiers } from './FillTiers'
import type { LimitsChange } from './LimitsTab'
import type { ServerAction } from './LocalServerTab'
import type { LoadModels } from './ModelNameInput'
import { dayOf, type LoadFacts } from './levels'
import { ModelCell } from './ModelCell'
import { ModelReading } from './ModelReading'
import { jarOf, type Model } from './modelText'
import type { ModelsWebCalls } from './modelsApi'
import {
  useAvailability,
  useBusy,
  useCatalogue,
  useKnown,
  useLimits,
  useModelChanges,
  useTierOrder,
  useUse,
} from './pageState'
import { ProviderEditor, type Tab } from './ProviderEditor'
import { ProviderFrame } from './ProviderFrame'
import { ProviderHead } from './ProviderHead'
import { RetiredProvider } from './ProviderConnection'
import { ModelsFile, ResearchLine, useWeb } from './Research'
import { type Listed, ReserveOrder } from './ReserveOrder'
import type { Routing } from './routing'

export type ProviderKind = Provider['kind']
export type Mode = NonNullable<Provider['mode']>
export type SignIn = 'own' | 'koloni'

/** The way a new provider starts where it is not its kind's first (`app.llm.providers.NEW_MODES`). On a model server
 *  of your own it starts at the first: the CLI's own check may not be there. */
export const newWay = (kind: ProviderKind, server: boolean): Mode | null =>
  !server && (kind === 'claude_cli' || kind === 'codex_cli' || kind === 'copilot_cli') ? 'native' : null

/** Whose sign-in a provider runs on (K-claude-hesap): a folder of its own for KOLONİ, or the user's own. */
export const signInOf = (provider: Provider | null | undefined): SignIn =>
  (provider?.options as { sign_in?: string } | null)?.sign_in === 'koloni' ? 'koloni' : 'own'

/** What is sent when a provider is added. */
export interface NewProvider {
  name: string
  kind: ProviderKind
  base_url?: string
  api_key?: string
  default_model: string
  executable?: string
  mode?: Mode
  /** Copilot: how its own model server is spoken to. Anthropic: the workspace of its key.
   *  Native Claude Code: whether it starts with your own setup; Claude Code and Codex: whose sign-in. */
  options?: CopilotOptions | AnthropicOptions | { own_setup?: boolean; sign_in?: SignIn }
  /** The team guide: agents may choose it, what it is good for, its selectable models. */
  for_agents?: boolean
  note?: string
  models?: ListedModel[]
  /** Never run with a model outside the list, nor with none. */
  only_listed?: boolean
  /** The most agents at work on it at once, in the whole app; null: its kind's default. */
  max_running?: number | null
  /** False: switched off - nobody uses it; its key and settings stay. */
  enabled?: boolean
}

export interface ListedModel {
  name: string
  /** Left out, what it had is kept: one written in the chat since the page was read, too. */
  note?: string | null
  /** null: in no automatic choice - it is only ever picked by name. */
  tier: Tier | null
  /** Whether agents may pick it; the user still can, by hand. */
  agents: boolean
  /** False: switched off - nobody uses it, you neither; left out, what it had is kept. */
  enabled?: boolean
  /** What the user marked it to take besides text (slice 85b); left out, what it had is kept. */
  inputs?: ModelInput[] | null
  /** Copilot on your GitHub account: its context window tier; left out, what it had is kept. */
  context?: ContextTier | null
  /** Copilot's auto or fusion on your GitHub account: its routing; left out, what it had is kept. */
  routing?: Routing | null
}

/** One model changed by itself: only what is given; every other row, and what is left out of this one, stays as kept. */
export type ModelChange = Pick<ListedModel, 'name'> & Partial<ListedModel>

export type ContextTier = NonNullable<Provider['models'][number]['context']>

export interface CopilotOptions {
  provider_type: 'openai' | 'anthropic'
  max_prompt_tokens: number | null
  max_output_tokens: number | null
  /** Never go to GitHub: no sign-in, telemetry or update check. */
  offline: boolean
}

export interface AnthropicOptions {
  /** The workspace the key belongs to; null when the key says it itself. */
  workspace_id: string | null
}

/** What is sent when one is changed: only the fields that apply to its kind. Of its models never the whole list, which
 *  may have changed in another window: those changed or added, each by what is new of it, and the names taken off. */
export type ProviderChange = Partial<Omit<NewProvider, 'kind' | 'models'>> &
  LimitsChange & { changed?: ModelChange[]; removed?: string[] }

export interface Props {
  providers: Provider[]
  /** Open on this one (from Ctrl+K) rather than the first model: a provider's id, `setup:<its id>` (a chat's Open Setup),
   *  `model:<its id>:<model>` (a chat's See in Models), or `new`; the first steps' `new:plan`, `new:key`, `new:local` and
   *  `server:<its id>`. */
  picked?: string
  /** Back to the first steps, once a model is ready: what comes next there. */
  onward?: { next: string; go: () => void }
  /** Adds it, and gives its id. */
  onCreate: (values: NewProvider) => Promise<string>
  onSave: (providerId: string, values: ProviderChange) => Promise<void>
  /** One of its models changed by itself, saved at once. */
  onModel?: (providerId: string, model: ModelChange) => Promise<void>
  /** What every cell shows with nobody asked: each model's window, and the catalogue's own notes. */
  onKnown?: () => Promise<ModelsKnown>
  /** A model's last jobs, each with why it was picked. */
  onLately?: (providerId: string, model: string) => Promise<ModelLately>
  /** What the web says of them, and Research my models. */
  web?: ModelsWebCalls
  /** Opens the agent of one of them, in its chat. */
  onOpenJob?: (job: ModelLately['jobs'][number]) => void
  /** Opens the Usage page: a plan's jars, your prices. */
  onUsagePage?: () => void
  onDelete: (providerId: string) => Promise<void>
  /** With `run`, a CLI is really run once; that spends the plan and is never done unasked. */
  onTest: (providerId: string, run?: boolean) => Promise<ProviderTest>
  onModels?: LoadModels
  onMakeDefault?: (providerId: string) => Promise<void>
  /** A team guide proposed from the catalogue; nothing is saved. */
  onFill?: (providerId: string) => Promise<CatalogueFill>
  /** The same for a provider not added yet, from its kind and address. */
  onFillNew?: (draft: CatalogueDraft) => Promise<CatalogueFill>
  /** Whether each model can be used now; runs no model. `again`: the user's Check - Codex's and Claude Code's own list is read again. */
  onAvailability?: (providerId: string, free?: boolean, again?: boolean) => Promise<Availability>
  /** The providers read again as kept, as the page opens: what each Copilot account offered when last asked (the plan
   *  meter asks it). Opening the page asks no account (F417). */
  onProviders?: () => Promise<void>
  /** What is known of the default model being typed: its levels, window, price, tier. */
  onFacts?: LoadFacts
  /** For a provider not added yet: the catalogue's names, a service's address and key name. */
  onSuggest?: (kind: string, baseUrl: string | null) => Promise<Suggestion>
  /** Downloads models.dev's list and keeps it as the catalogue: only on the user's click. */
  onUpdateCatalogue?: () => Promise<CatalogueUpdate>
  /** Which catalogue is read: its date and counts. */
  onCatalogue?: () => Promise<CatalogueUpdate>
  /** "Keep the catalogue fresh": downloaded again at the start once a week old. */
  onKeepFresh?: (on: boolean) => Promise<CatalogueUpdate>
  /** Every provider's tiers from the catalogue, previewed, then saved in one go. */
  onFillAll?: () => Promise<FillAll>
  onSaveFillAll?: (providers: FilledProvider[]) => Promise<void>
  /** Each tier's models in the order they are tried, and that order saved. */
  onTiers?: () => Promise<Tiers>
  onSaveTiers?: (order: TierOrder) => Promise<Tiers>
  /** What a CLI last said of its plan; with `afresh` only on the user's Read now, which asks the CLI; `shortRun`: a Claude Code that does not answer that may take one short request. */
  onLimits?: (providerId: string, afresh: boolean, shortRun?: boolean) => Promise<Limits>
  /** How often those readings are looked up again. */
  every?: number
  /** The status line command that keeps Claude Code's reading fresh from the user's own sessions; nothing is written. */
  onClaudeSetup?: () => Promise<ClaudeSessionSetup>
  /** What the agents' models used from a moment on, in every project. */
  onUsage?: (since: string) => Promise<Usage>
  /** The model server on this machine, and the user's Start / Stop / Restart of it (with the form's program and arguments). */
  onLocalServer?: () => Promise<LocalServer>
  onRunLocalServer?: (action: ServerAction, config?: LocalServerConfig) => Promise<LocalServer>
  /** The user's prices: whether a limit of spend can be kept is read from their currencies (81c). */
  prices?: Price[]
}

/** A CLI on this machine, not an API: on a plan, so it has no price for a token. */
export const isCli = (kind: ProviderKind) => kind !== 'openai_compat' && kind !== 'anthropic'
/** The CLIs whose plan the server can read afresh (`Limits.read`). */
export const READ_NOW: ProviderKind[] = ['codex_cli', 'claude_cli', 'agy_cli', 'copilot_cli']

/** A provider's state in a word or two, and how it looks: from what was last read of it (no model is run). */
export function stateOf(
  provider: Provider,
  avail: Availability | null | undefined,
): [look: 'ok' | 'bad' | 'off', said: string] {
  if (provider.kind === 'anthropic' && !provider.has_key) return ['off', 'no key yet']
  if (avail === undefined) return ['off', 'looking…']
  if (avail === null) return ['off', 'not known']
  if (avail.installed === false) return ['bad', 'not installed']
  if (avail.signed_in === false) return ['bad', 'not signed in']
  if (avail.signed_in) return ['ok', avail.plan ? `signed in · ${avail.plan}` : 'signed in']
  if (avail.installed) return ['ok', 'installed']
  if (avail.models.some(m => m.state === 'usable')) return ['ok', 'running']
  return notUsable(avail)
}

/** The state of a provider none of whose models is known to be usable: from why its list failed. */
function notUsable(avail: Availability): ReturnType<typeof stateOf> {
  const why = avail.models.find(m => m.why)?.why ?? ''
  if (/\b(401|403)\b|unauthori[sz]ed|invalid.{0,20}key|api key/i.test(why)) return ['bad', 'key refused · check it']
  if (/unreachable|timed? ?out|refused/i.test(why)) return ['bad', 'not answering']
  // shortcut: a server with no model in its guide or catalogue gets no row to say why its list failed, so
  // one that does not answer reads "not known" here; have availability say that itself if it matters.
  return ['off', 'not known']
}

/** What the reading side shows. */
type Shown =
  | { at: 'model'; provider: string; name: string }
  | { at: 'provider'; provider: string; tab: Tab; setup?: boolean }
  | { at: 'new'; way?: Way; only?: Have }
  | { at: 'fill' }
  | { at: 'web' }

/** What an address asks for. A model's id may hold ":" itself: only the first two part it. */
function fromAddress(picked: string | undefined): Shown | null {
  if (!picked) return null
  if (picked === 'new') return { at: 'new' }
  if (picked.startsWith('new:')) return { at: 'new', only: picked.slice(4) as Have }
  if (picked.startsWith('server:')) return { at: 'provider', provider: picked.slice(7), tab: 'server' }
  const [, provider, name] = /^model:([^:]*):([\s\S]*)$/.exec(picked) ?? []
  if (provider !== undefined) return { at: 'model', provider, name }
  if (picked.startsWith('setup:')) return { at: 'provider', provider: picked.slice(6), tab: 'connection', setup: true }
  return { at: 'provider', provider: picked, tab: 'models' }
}

// Plans first, then this computer, then the keys paid per token.
const RANK = { subscription: 0, 'this machine': 1, 'API key': 2 }
const inOrder = (providers: Provider[]) => [...providers].sort((a, b) => RANK[paidOf(a)] - RANK[paidOf(b)])

/** What stands beside before anything is chosen, or where what was chosen is gone. */
function firstOf(providers: Provider[], gone: Shown | null): Shown {
  const provider = gone && 'provider' in gone && providers.find(p => p.id === gone.provider)
  if (provider) return { at: 'provider', provider: provider.id, tab: 'models' }
  const first = inOrder(providers).find(p => p.models.length)
  return first ? { at: 'model', provider: first.id, name: first.models[0].name } : { at: 'new' }
}

/** Whether it can be used with no model on its list: a CLI on this computer, on the model it picks by itself. (Its sign-in
 *  is mostly not known here: as the page opens no CLI is asked.) */
const runsUnlisted = (p: Provider, avail: Availability | null | undefined) =>
  p.enabled !== false && !p.only_listed && avail?.installed === true && avail.signed_in !== false

/** What stands over the frames; `ready`: those that can be used with no model listed. */
function leadOf(some: boolean, ready: string[]): [head: string, says: string] {
  if (some)
    return [
      'What each model is good at',
      'The Orchestrator reads this and picks who does each job. Your word counts first: write it here, or say it in a chat, like “never give this to haiku again”.',
    ]
  if (ready.length)
    return [
      'No model listed yet',
      `Once you are signed in, these work without one: ${ready.join(', ')}. Add models to say what each is good for.`,
    ]
  return [
    'No model yet',
    'Add a plan you already pay for, an API key, or a model on this computer. Its models then stand here, and you can say what each is good for.',
  ]
}

/** What was chosen, where it is still there. */
function found(shown: Shown | null, providers: Provider[]): Shown | null {
  if (!shown || !('provider' in shown)) return shown
  const provider = providers.find(p => p.id === shown.provider)
  if (!provider || (shown.at === 'model' && !provider.models.some(m => m.name === shown.name))) return null
  return shown
}

/**
 * The models there are and what each is good for: a frame for each provider, with what its plan has left and its models as
 * cells that say of themselves what matters; beside them the one being read, a model or a provider's settings. At the
 * foot, folded, who is next where a model cannot run.
 */
export function ModelsPage(props: Props) {
  const {
    picked,
    onward,
    onFillAll,
    onSaveFillAll,
    onLimits,
    onUsage,
    onAvailability,
    web: calls,
    prices = [],
    ...editing
  } = props
  const { onKnown, onLately, onOpenJob, onUsagePage, onFacts, onSave } = editing
  const unkept = limitUnkept(prices)
  const { shown: providers, failed, change, unkeptOf } = useModelChanges(props.providers, props.onModel)
  const [chosen, setChosen] = useState<Shown | null>(() => fromAddress(picked))
  const shown = found(chosen, providers) ?? firstOf(providers, chosen)
  const current = 'provider' in shown ? (providers.find(p => p.id === shown.provider) ?? null) : null
  const model = shown.at === 'model' ? (current?.models.find(m => m.name === shown.name) ?? null) : null

  // (Read in full only once the user opened it: the page opening asks nobody.)
  const reads = useAvailability(providers, chosen ? (current?.id ?? null) : null, props)
  const { availOf } = reads
  const { limits, readNow } = useLimits(providers, onLimits, props.every)
  const { busy, busyWith } = useBusy()
  const { today, month } = useUse(onUsage)
  const cat = useCatalogue(props)
  const known = useKnown(
    onKnown,
    `${props.providers.map(p => `${p.id}:${p.updated_at}`).join(' ')} ${reads.reads} ${cat.catalogue?.updated_at}`,
  )
  const web = useWeb(calls, props.providers, limits)
  const order = useTierOrder(props.providers, props, (one, tier) => change(one.provider_id, one.model, { tier }))
  const readingFor = (p: Provider) => ({
    limits: onLimits ? limits[p.id] : null,
    today: onUsage ? today : null,
    avail: onAvailability ? availOf(p.id) : null,
    unkept,
  })

  // What is typed on a provider's Connection and not saved is not thrown away without asking.
  const dirty = useRef(false)
  const setDirty = useCallback((now: boolean) => {
    dirty.current = now
  }, [])
  const confirm = useConfirm()
  const pane = useRef<HTMLElement>(null)
  // The keyboard goes to the reading side with what is opened there - but for a model's cell, which keeps it: the next
  // cell is one step away. Pressed again, it goes there too.
  const [moved, setMoved] = useState(picked ? 1 : 0)
  useEffect(() => {
    if (!moved) return
    const setup = pane.current?.querySelector<HTMLElement>('.provider-panel:not([hidden]) .cli-setup')
    ;(setup ?? pane.current?.querySelector<HTMLElement>('h2'))?.focus()
  }, [moved])
  const show = (next: Shown, focus = true) => {
    const go = () => {
      dirty.current = false
      setChosen(next)
      if (focus) setMoved(n => n + 1)
      else if (pane.current && pane.current.offsetTop > 0 && isUnder(pane.current)) pane.current.scrollIntoView?.()
    }
    if (dirty.current) confirm.ask('Leave without saving what you typed?', 'Leave without saving', go)
    else go()
  }
  const openModel = (provider: string, name: string) =>
    show({ at: 'model', provider, name }, model?.name === name && current?.id === provider)
  const openProvider = (provider: string, tab: Tab = 'models', setup = false) =>
    show({ at: 'provider', provider, tab, setup })

  // A provider's switch, or taking a model off its list, that did not take: which one, and why. Said on its frame.
  const [refused, setRefused] = useState<{ id: string; text: string } | null>(null)
  async function saveOn(id: string, values: ProviderChange, what: string) {
    setRefused(null)
    try {
      await onSave(id, values)
      return true
    } catch (err) {
      setRefused({ id, text: `${what}: ${errorText(err)}` })
      return false
    }
  }
  /** The switch of one model, its tier or its word: what failed is said on its frame. Whether it was kept. */
  const changeModel = (provider: string, name: string, what: Omit<ModelChange, 'name'>) =>
    change(provider, name, what).then(
      () => true,
      () => false,
    )
  async function remove(provider: Provider, name: string) {
    if (!(await saveOn(provider.id, { removed: [name] }, 'The model could not be removed'))) return
    setChosen({ at: 'provider', provider: provider.id, tab: 'models' })
    setMoved(n => n + 1)
  }

  const cells = (p: Provider) => (
    <ul className="mp-comb" aria-label={`Models of ${p.name}`}>
      {p.models.map((m, at) => (
        <ModelCell
          key={m.name}
          provider={p}
          model={m}
          avail={availOf(p.id)}
          known={known}
          says={web.saysOf(m.name)}
          reading={web.readsOf(m.name)}
          at={at}
          shown={shown.at === 'model' && current?.id === p.id && shown.name === m.name}
          onOpen={() => openModel(p.id, m.name)}
          onChange={what => void changeModel(p.id, m.name, what)}
          onFacts={onFacts}
        />
      ))}
    </ul>
  )
  const noCells = (p: Provider, signedOut: boolean) => (
    <p className="mp-nobody muted">
      {signedOut ? 'Sign in, and add its models then.' : 'No model on its list yet.'}{' '}
      {!p.off_why && (
        <button type="button" className="btn btn-small" onClick={() => openProvider(p.id)}>
          Add models
        </button>
      )}
    </p>
  )
  /** Its Read now, and its Check (said as "not known" on its frame where it failed). */
  const looks = (p: Provider) => ({
    onRead: canRead(p, availOf(p.id))
      ? () =>
          void busyWith(p.id, async () => {
            await readNow(p.id)
            await reads.check(p).catch(() => {})
          })
      : undefined,
    onCheck: () => void busyWith(p.id, () => reads.check(p, true).catch(() => {})),
  })
  const frame = (p: Provider) => {
    const signedOut = stateOf(p, availOf(p.id))[1] === 'not signed in'
    const read = readingFor(p)
    const error = [
      failed?.provider === p.id && `${failed.name} could not be changed: ${failed.text}`,
      refused?.id === p.id && refused.text,
    ].find(Boolean)
    return (
      <ProviderFrame
        key={p.id}
        provider={p}
        isDefault={p.id === providers[0]?.id}
        jar={jarOf(p, read)}
        reading={readingOf(p, read)}
        readAt={limits[p.id]?.read_at}
        open={shown.at === 'provider' && current?.id === p.id}
        signedOut={signedOut}
        busy={busy.has(p.id)}
        {...looks(p)}
        onOpen={at => openProvider(p.id, at === 'setup' ? 'connection' : (at ?? 'models'), at === 'setup')}
        onSwitch={enabled => void saveOn(p.id, { enabled }, `${p.name} could not be switched`)}
        error={error}
      >
        {p.models.length ? cells(p) : noCells(p, signedOut)}
      </ProviderFrame>
    )
  }

  const { tiers } = order
  /** Why agents pass a model over now, as this page last read it; null: they may use it. */
  const passed = (one: Listed) => {
    const p = providers.find(other => other.id === one.provider_id)
    if (!p) return null
    if (p.enabled === false) return 'provider is off'
    const own = p.models.find(m => m.name === one.model)
    if (own?.enabled === false) return 'switched off'
    const [look, said] = stateOf(p, availOf(p.id))
    if (look === 'bad' || said === 'no key yet') return said
    return (own ? own.agents : one.agents) ? null : 'off for agents'
  }
  const past = (id: string) => {
    const p = providers.find(one => one.id === id)
    const left = p?.step_down_at && jarOf(p, readingFor(p)).left
    return typeof left === 'number' && p?.step_down_at && 100 - left >= p.step_down_at ? 100 - left : null
  }
  const reserve = () =>
    props.onTiers &&
    props.onSaveTiers &&
    (typeof tiers === 'string' ? (
      <p role="alert" className="muted">
        The tiers could not be read: {tiers}
      </p>
    ) : (
      tiers && (
        <ReserveOrder
          tiers={tiers}
          why={passed}
          past={past}
          loose={providers.flatMap(p =>
            p.models.filter(m => !m.tier).map(m => ({ name: m.name, open: () => openModel(p.id, m.name) })),
          )}
          onPlace={(one, tier, at) => void order.place(one, tier, at)}
          onOpen={one => openModel(one.provider_id, one.model)}
          error={order.error}
        >
          {onFillAll && onSaveFillAll && (
            <button type="button" className="btn btn-small" onClick={() => show({ at: 'fill' })}>
              Fill tiers from the catalogue
            </button>
          )}
          {said && <span role="status">{said}</span>}
        </ReserveOrder>
      )
    ))
  const [said, setSaid] = useState<string | null>(null)

  const readModel = (p: Provider, m: Model) => (
    <ModelReading
      key={`${p.id} ${m.name}`}
      provider={p}
      model={m}
      avail={availOf(p.id)}
      known={known}
      says={calls && (web.saysOf(m.name) ?? null)}
      used={onUsage ? month : null}
      tiers={typeof tiers === 'string' ? null : tiers}
      unkept={unkeptOf(p.id, m.name)}
      onChange={what => changeModel(p.id, m.name, what)}
      onMove={by => {
        const list = (m.tier && typeof tiers !== 'string' && tiers?.[m.tier]) || []
        const at = list.findIndex(one => one.provider_id === p.id && one.model === m.name)
        if (m.tier && at >= 0) void order.place(list[at], m.tier, at + by)
      }}
      onRemove={() => void remove(p, m.name)}
      onProvider={() => openProvider(p.id)}
      onFacts={onFacts}
      onLately={onLately}
      onOpenJob={onOpenJob}
      onPrices={onUsagePage}
    />
  )
  /** Its Check, from its settings: signed in just now, what its first model is good for is the next thing to say. */
  const checkIn = (p: Provider) => async () => {
    const out = reads.fullOf(p.id)?.signed_in === false
    const told = await reads.check(p, true)
    if (out && told?.signed_in && p.models.length && !dirty.current)
      show({ at: 'model', provider: p.id, name: p.models[0].name })
  }
  const editor = (p: Provider | null, begin?: Way) => (
    <ProviderEditor
      // (Not drawn anew by a save: a model changed on its cell leaves what is typed on Connection.)
      key={p?.id ?? `new ${begin?.kind}`}
      provider={p}
      begin={begin}
      onlyOne={providers.length <= 1}
      isDefault={!!p && p.id === providers[0]?.id}
      avail={p ? reads.fullOf(p.id) : undefined}
      stale={!!p && reads.staleOf(p)}
      known={known}
      onCheck={!p || !onAvailability ? undefined : checkIn(p)}
      onChange={(name, what) => p && void changeModel(p.id, name, what)}
      onOpenModel={name => p && openModel(p.id, name)}
      tab={shown.at === 'provider' ? shown.tab : 'models'}
      onTab={tab => p && setChosen({ at: 'provider', provider: p.id, tab })}
      onDirty={setDirty}
      unkept={unkept}
      {...editing}
      onSave={async (id, values) => {
        await onSave(id, values)
        if (values.api_key !== undefined) reads.keySaved(id)
      }}
      onDone={id => {
        dirty.current = false
        setChosen(id ? { at: 'provider', provider: id, tab: 'connection', setup: true } : null)
        setMoved(n => n + 1)
      }}
    />
  )
  const readProvider = (p: Provider) => (
    <>
      <ProviderHead
        provider={p}
        isDefault={p.id === providers[0]?.id}
        state={stateOf(p, availOf(p.id))}
        jar={jarOf(p, readingFor(p))}
        reading={readingOf(p, readingFor(p))}
        readAt={limits[p.id]?.read_at}
        onUsagePage={onUsagePage}
      />
      {p.off_why ? (
        <RetiredProvider provider={p} onlyOne={providers.length <= 1} onDelete={editing.onDelete} />
      ) : (
        editor(p)
      )}
    </>
  )
  const readNew = (way?: Way, only?: Have) => (
    <>
      {(way || only) && (
        <button type="button" className="link-btn" onClick={() => show({ at: 'new' })}>
          Other ways
        </button>
      )}
      <h2 id="mp-reading-title" tabIndex={-1}>
        Add a provider
      </h2>
      {way ? (
        editor(null, way)
      ) : (
        <AddProvider providers={providers} only={only} onWay={way => show({ at: 'new', way })} />
      )}
    </>
  )
  const readFill = () => (
    <>
      <h2 id="mp-reading-title" tabIndex={-1}>
        Fill tiers
      </h2>
      <FillTiers
        onFillAll={onFillAll}
        onSaveFillAll={onSaveFillAll}
        onClose={saved => {
          setSaid(saved ?? null)
          setChosen(null)
        }}
      />
    </>
  )
  const readFile = () => calls && <ModelsFile calls={calls} onSaved={() => void web.read()} onDirty={setDirty} />
  const reading = () => {
    if (shown.at === 'web') return readFile()
    if (current && model) return readModel(current, model)
    if (current) return readProvider(current)
    return shown.at === 'fill' ? readFill() : shown.at === 'new' ? readNew(shown.way, shown.only) : readNew()
  }

  const some = providers.some(p => p.models.length > 0)
  const [head, lead] = leadOf(
    some,
    providers.filter(p => runsUnlisted(p, availOf(p.id))).map(p => p.name),
  )
  return (
    <div className="paged mp-page">
      <div className="mp-body">
        <div className="mp-top">
          <h2>Models</h2>
          <ResearchLine calls={calls} web={web} onFile={() => show({ at: 'web' })} />
          <button type="button" className="btn" onClick={() => show({ at: 'new' })}>
            <Plus size={14} /> Add a provider
          </button>
        </div>
        <div className="mp-two">
          <div className="mp-hive">
            <div className="mp-lead">
              <h3>{head}</h3>
              <p className="muted">{lead}</p>
            </div>
            {inOrder(providers).map(frame)}
            {some && (
              <ul className="mp-key muted">
                <li>
                  <span className="mp-key-honey" aria-hidden="true" /> Honey in the jar: what is left of the plan
                </li>
                <li>
                  <span className="mp-key-word" aria-hidden="true" /> Gold edge: it has your word
                </li>
              </ul>
            )}
            {reserve()}
            <CatalogueLine {...cat} canUpdate={!!props.onUpdateCatalogue} canKeep={!!props.onKeepFresh} />
          </div>
          <aside ref={pane} className={readingClass(picked)} aria-labelledby="mp-reading-title">
            {confirm.shown()}
            <Onward onward={onward} />
            {reading()}
          </aside>
        </div>
      </div>
    </div>
  )
}

const Onward = ({ onward }: Pick<Props, 'onward'>) =>
  onward && (
    <button type="button" className="btn btn-primary mp-onward" onClick={onward.go}>
      {onward.next}
    </button>
  )

/** Whether what is left of its plan can be read now: a CLI's, on an account; one not installed has nothing to read it with. */
const canRead = (p: Provider, avail: Availability | null | undefined) =>
  p.enabled !== false && READ_NOW.includes(p.kind) && !p.base_url && avail?.installed !== false

/** What the first steps ask for stands first where all is one column, not under every provider. */
const readingClass = (picked = '') => (/^(new|server):/.test(picked) ? 'mp-reading mp-asked' : 'mp-reading')

/** Whether the reading side stands under the frames (a narrow page), not beside them. */
const isUnder = (pane: HTMLElement) => pane.offsetLeft === (pane.previousElementSibling as HTMLElement).offsetLeft

/** Where sizes and prices come from, or why updating it failed; Update catalogue, and Keep the catalogue fresh. */
function CatalogueLine({
  catalogue,
  failed,
  updating,
  update,
  keepFresh,
  canUpdate,
  canKeep,
}: ReturnType<typeof useCatalogue> & { canUpdate: boolean; canKeep: boolean }) {
  return (
    <div className="mp-foot muted">
      {/* The user's own catalogue, where it could not be read: nothing of it counts until it is fixed. */}
      {catalogue?.local && <span role="alert">{catalogue.local}</span>}
      {canUpdate && (
        <>
          <span role={failed ? 'alert' : 'status'}>
            {failed ??
              `Sizes and prices: models.dev${catalogue?.updated_at ? `, ${dayOf(catalogue.updated_at)}` : ''}${catalogue ? ` · ${catalogue.providers} services` : ''}`}
          </span>
          <button
            type="button"
            className="link-btn"
            disabled={updating}
            title="Model names, levels, windows and prices come from a copy of models.dev (MIT), the one shipped with KOLONİ until it is updated. This downloads models.dev's list (about 6 MB) and keeps what KOLONİ reads of it."
            onClick={() => void update()}
          >
            {updating ? 'Updating…' : 'Update catalogue'}
          </button>
        </>
      )}
      {canKeep && catalogue && (
        <label title="When KOLONİ starts, a catalogue more than a week old is downloaded again, as Update catalogue does; without the network the old one stays.">
          <input type="checkbox" checked={catalogue.keep_fresh} onChange={e => void keepFresh(e.target.checked)} /> Keep
          the catalogue fresh
        </label>
      )}
    </div>
  )
}
