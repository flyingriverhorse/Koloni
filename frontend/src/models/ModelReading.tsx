import { type ReactNode, useEffect, useId, useState } from 'react'
import { api, errorText } from '../api/client'
import {
  EFFORTS,
  type Availability,
  type ModelFacts,
  type ModelLately,
  type ModelsKnown,
  type Provider,
  type Tiers,
  type Usage,
} from '../api/types'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { paidOf } from './cards'
import { inputsLine, MarkInputs, withMarks } from './inputs'
import { dayOf, type LoadFacts, sourceOf, useModelFacts } from './levels'
import { TierSelect } from './ModelCell'
import { type ContextTier, isCli, type ModelChange } from './ModelsPage'
import { endOf, jobsSaid, type Model, useSaid, whyOf, wordOf } from './modelText'
import type { Unkept } from './pageState'
import { FromTheWeb, type WebSays } from './Research'
import {
  fusionHint,
  NOT_ON_PLAN,
  type Routing,
  type RoutingChoice,
  ROUTING_WHY,
  routingChoices,
  routingOf,
} from './routing'

type Change = Omit<ModelChange, 'name'>
type Job = ModelLately['jobs'][number]

/** How many times Codex's list was read for this model: Codex's own window is read with it (the availability), so its
 *  facts are looked up again each time. */
function useListed(provider: Provider, own: Availability['models'][number] | undefined): number {
  const [times, setTimes] = useState(0)
  const listed = provider.kind === 'codex_cli' ? own : undefined
  useEffect(() => {
    if (listed) setTimes(n => n + 1)
  }, [listed])
  return times
}

/** The window this page shows: its CLI's own catalogue's (`own_window`, the Models page's alone) before the one a
 *  role and a run are told (`context_window`); and which of the two it is. */
const windowOf = (facts: ModelFacts | null | undefined): [number | null, 'own_window' | 'context_window'] =>
  facts?.own_window ? [facts.own_window, 'own_window'] : [facts?.context_window ?? null, 'context_window']

/** Where a model's window came from, in words - models.dev's for a CLI said to be its provider's API figure - or why
 *  it is not known; undefined while it is looked up. */
function windowFrom(facts: ModelFacts | null | undefined, provider: Provider): string | undefined {
  if (!facts) return undefined
  const cli = isCli(provider.kind) && !provider.base_url
  const [shown, fact] = windowOf(facts)
  if (!shown)
    return cli && provider.kind === 'codex_cli'
      ? 'Not known: models.dev does not list it, and Codex’s own catalogue did not say'
      : undefined
  const source = sourceOf(facts, fact)
  return cli && facts.sources[fact]?.startsWith('models.dev')
    ? `${source} - the provider’s API figure; the CLI may use less`
    : source
}

/** A fact of a model, and where it came from; "–" where nothing says it. */
function Known({ name, value, from }: { name: string; value: ReactNode | null; from?: string }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>
        {value ?? '–'}
        {from && <span className="src">{from}</span>}
      </dd>
    </div>
  )
}

/** A routing's options (`routingChoices`): one the account does not offer is disabled - dimmed, "not on your plan",
 *  its own words its title. */
export function RoutingOptions({ choices }: { choices: RoutingChoice[] }) {
  return choices.map(({ value, label, off }) => (
    <option key={value} value={value} disabled={off !== null} title={off ?? undefined}>
      {off ? `${label} — ${NOT_ON_PLAN}` : label}
    </option>
  ))
}

/** Your word on a model: kept as you leave the box - also where a click elsewhere takes you from this model. One that
 *  could not be kept (`unkept`) stays in the box, and is sent again as you leave it. */
function YourWord({
  name,
  word,
  unkept,
  onSave,
}: {
  name: string
  word: string
  unkept?: Unkept
  onSave: (note: string | null) => Promise<boolean>
}) {
  const id = useId()
  const [typed, setTyped] = useState(unkept?.note ?? word)
  // (Written in a chat meanwhile: shown, unless this box holds something of its own.)
  const [was, setWas] = useState(word)
  if (word !== was) {
    if (typed === was && !unkept) setTyped(word)
    setWas(word)
  }
  const [saved, setSaved] = useState(false)
  return (
    <section>
      <h3>
        <label htmlFor={id}>Your word</label>
      </h3>
      <textarea
        id={id}
        className="input"
        aria-label={`Your word on ${name}`}
        aria-describedby={`${id}-note`}
        value={typed}
        maxLength={120}
        placeholder="What is it good for, and what not?"
        onChange={e => {
          setTyped(e.target.value)
          setSaved(false)
        }}
        onBlur={() => {
          const said = typed.trim().replace(/\s+/g, ' ') // (agents read it on one line)
          setTyped(said)
          if (said !== word || unkept) void onSave(said || null).then(setSaved)
        }}
      />
      <p id={`${id}-note`} className="muted">
        Counts before everything below.
        <span role="status">{saved && typed === word ? ' Saved.' : ''}</span>
      </p>
      {unkept && (
        <p role="alert" className="alert">
          Not saved: {unkept.why}
        </p>
      )}
    </section>
  )
}

/** The last jobs it was given, each with why it was picked and what became of it: from KOLONİ's own record. */
function Lately({
  provider,
  name,
  onLately,
  onOpenJob,
}: {
  provider: Provider
  name: string
  onLately: (providerId: string, model: string) => Promise<ModelLately>
  onOpenJob?: (job: Job) => void
}) {
  const [told, setTold] = useState<ModelLately | string | null>(null)
  useEffect(() => {
    let live = true
    setTold(null)
    onLately(provider.id, name).then(
      jobs => live && setTold(jobs),
      err => live && setTold(errorText(err)),
    )
    return () => {
      live = false
    }
  }, [onLately, provider.id, name])
  return (
    <section aria-label="Lately, and why it was picked">
      <h3>Lately, and why it was picked</h3>
      {told === null ? (
        <p className="muted">looking…</p>
      ) : typeof told === 'string' ? (
        <p role="alert" className="muted">
          Its jobs could not be read: {told}
        </p>
      ) : (
        <>
          <ul className="mp-jobs">
            {told.jobs.map(job => {
              const [end, look] = endOf(job)
              const title = job.job || job.task || job.role_name
              return (
                <li key={job.agent_id}>
                  <div>
                    <button
                      type="button"
                      className="mp-job-name"
                      title={job.task ?? title}
                      onClick={() => onOpenJob?.(job)}
                    >
                      {title}
                    </button>
                    <span className={`mp-end mp-end-${look}`}>{end}</span>
                  </div>
                  <p className="muted">{whyOf(job)}</p>
                </li>
              )
            })}
          </ul>
          <p className="muted">{jobsSaid(told)}</p>
        </>
      )}
    </section>
  )
}

/** Copilot's own choices on your GitHub account: its context window's tier, and its fusion's routing. */
function CopilotChoices({
  provider,
  model,
  onChange,
}: {
  provider: Provider
  model: Model
  onChange: (what: Change) => void
}) {
  if (provider.kind !== 'copilot_cli' || provider.base_url) return null
  const routed = routingOf(provider, model.name)
  // (Fusion on a plan with no Standard nor Fast: what Default sends.)
  const hint = routed === 'fusion' ? fusionHint(provider, model.routing) : null
  return (
    <div className="mp-pair">
      <label>
        Context
        <select
          className="input"
          aria-label={`Context of ${model.name}`}
          title="Copilot’s context window. Long costs more and holds only for the models Copilot offers it for."
          value={model.context ?? 'default'}
          onChange={e => onChange({ context: e.target.value as ContextTier })}
        >
          <option value="default">Default</option>
          <option value="long_context">Long: costs more</option>
        </select>
      </label>
      {routed && (
        <label>
          Routing
          <select
            className="input"
            aria-label={`Routing of ${model.name}`}
            title={ROUTING_WHY[routed]}
            value={model.routing ?? ''}
            onChange={e => onChange({ routing: (e.target.value || null) as Routing | null })}
          >
            <option value="">Default</option>
            <RoutingOptions choices={routingChoices(provider, routed, model.routing)} />
          </select>
        </label>
      )}
      {hint && <p className="muted">{hint}</p>}
      {routed && <p className="muted">High and Max run each request on several models and keep one: they cost more.</p>}
    </div>
  )
}

/** What 30 days of the record say a model was used for; null where that is not known. */
function usedOf(used: Usage['by_model'] | null | undefined, provider: Provider, name: string): string | null {
  if (!used) return null
  const one = used.find(row => row.provider_id === provider.id && row.model_id === name)
  if (!one) return 'not used'
  const answers = `${one.runs} answer${one.runs === 1 ? '' : 's'}`
  if (one.input_tokens === null && one.output_tokens === null) return answers
  return `${answers}, ${((one.input_tokens ?? 0) + (one.output_tokens ?? 0)).toLocaleString('en-US')} tokens`
}

/** Every fact known of a model, each with where it came from, and its use. */
function Facts({
  provider,
  model,
  facts,
  used,
  onPrices,
}: {
  provider: Provider
  model: Model
  facts: ModelFacts | null | undefined
  used?: Usage['by_model'] | null
  onPrices?: () => void
}) {
  const from = (fact: string) => (facts?.sources[fact] ? sourceOf(facts, fact) : undefined)
  const size = (n: number | null | undefined) => (n ? `${n.toLocaleString('en-US')} tokens` : null)
  const plan = isCli(provider.kind) && !provider.base_url
  const { efforts, price } = facts ?? {}
  return (
    <dl className="mp-facts">
      <Known name="Context window" value={size(windowOf(facts)[0])} from={windowFrom(facts, provider)} />
      <Known name="Max output" value={size(facts?.max_output)} from={from('max_output')} />
      <Known
        name="Thinking levels"
        value={efforts ? (efforts.length ? efforts.map(level => EFFORTS[level]).join(', ') : 'none') : null}
        from={from('efforts')}
      />
      <Known
        name={plan ? 'Price if paid per token (1M)' : 'Price in / out (1M)'}
        value={
          price
            ? `${price.input} / ${price.output} ${price.currency}${price.cache_read != null ? `, cache read ${price.cache_read}` : ''}`
            : null
        }
        from={from('price')}
      />
      {onPrices && (
        <div>
          <dt className="visually-hidden">Its price</dt>
          <dd>
            <button type="button" className="link-btn" onClick={onPrices}>
              Change in Usage
            </button>
          </dd>
        </div>
      )}
      <Known name="Known tier" value={facts?.tier ?? null} from={from('tier')} />
      <Known name="Takes besides text" value={inputsLine(withMarks(facts, model.inputs)?.inputs)} />
      <Known name="Used in 30 days" value={usedOf(used, provider, model.name)} />
    </dl>
  )
}

/** Its place in its tier's list, and a step either way. */
function Place({
  tiers,
  provider,
  model,
  onMove,
}: {
  tiers: Tiers | null
  provider: Provider
  model: Model
  onMove: (by: number) => void
}) {
  const list = (model.tier && tiers?.[model.tier]) || []
  const at = list.findIndex(one => one.provider_id === provider.id && one.model === model.name)
  if (at < 0) return null
  // (Not `disabled` at an end: the keyboard would lose its place on the step that got there.)
  const step = (label: string, by: number, end: boolean) => (
    <button type="button" className="btn btn-small" aria-disabled={end || undefined} onClick={() => !end && onMove(by)}>
      {label}
    </button>
  )
  return (
    <div className="mp-line">
      <span>
        Place {at + 1} of {list.length}
      </span>
      {step('Earlier', -1, at === 0)}
      {step('Later', 1, at === list.length - 1)}
    </div>
  )
}

export interface ReadingProps {
  provider: Provider
  model: Model
  avail: Availability | null | undefined
  known: ModelsKnown | null
  /** What the web says of it; null: not looked up, undefined: nothing of the web is said here. */
  says?: WebSays | null
  used?: Usage['by_model'] | null
  tiers: Tiers | null
  /** A word on it that could not be saved. */
  unkept?: Unkept
  /** Whether it was kept. */
  onChange: (what: Change) => Promise<boolean>
  onMove: (by: number) => void
  onRemove: () => void
  onProvider: () => void
  onFacts?: LoadFacts
  onLately?: (providerId: string, model: string) => Promise<ModelLately>
  onOpenJob?: (job: Job) => void
  onPrices?: () => void
}

/** Everything else of a model, folded: on or off, its tier and place, what is known of it, and taking it off the list. */
function MoreOf(props: ReadingProps & { own: Availability['models'][number] | undefined }) {
  const { provider, model, used, tiers, onChange, onMove, onRemove, onFacts, onPrices, own } = props
  const { name } = model
  const id = useId()
  // Each time what was tried is taken away, or Find again is pressed, the facts are read again.
  const [forgot, setForgot] = useState(0)
  // (Both only grow: their sum changes whenever one does.)
  const facts = useModelFacts(onFacts, provider.id, name, forgot + useListed(provider, own))
  const [failed, setFailed] = useState<string | null>(null)
  const ask = (work: Promise<unknown>) => {
    setFailed(null)
    work.then(
      () => setForgot(n => n + 1),
      err => setFailed(errorText(err)),
    )
  }
  // (One changed here and not saved yet is yours too: the facts are of the saved row.)
  const mine = model.tier && facts && (facts.tier !== model.tier || facts.sources.tier === 'you')
  return (
    <details className="mp-more">
      <summary>More: sizes, price, on or off, tier</summary>
      <div className="mp-line">
        <label htmlFor={`${id}-on`}>
          On
          <small>Off: nobody uses it, not even you. An answer already running goes on until it ends.</small>
        </label>
        <Hint doc={GUIDE.providerModels}>
          KOLONİ switches a model off itself when Copilot says it can’t use it on your account; the reason then stands
          at the top. The provider’s own switch turns all its models off.
        </Hint>
        <input
          id={`${id}-on`}
          type="checkbox"
          role="switch"
          className="switch"
          aria-label={`${name} on`}
          checked={model.enabled !== false}
          onChange={e => onChange({ enabled: e.target.checked })}
        />
      </div>
      <div className="mp-line">
        <label htmlFor={`${id}-tier`}>
          Tier
          <small>How strong it is, and its list in the spare order.</small>
        </label>
        {mine && (
          <span className="src" title="Set by you, not the catalogue’s">
            you
          </span>
        )}
        <TierSelect id={`${id}-tier`} value={model.tier} onChange={tier => onChange({ tier })} />
      </div>
      <Place tiers={tiers} provider={provider} model={model} onMove={onMove} />
      <Facts
        provider={provider}
        model={model}
        facts={facts}
        used={used}
        onPrices={tokenPaid(provider) ? onPrices : undefined}
      />
      <div className="mp-takes">
        <span className="muted">Mark by hand what it takes</span>
        <MarkInputs name={name} marked={model.inputs} known={facts?.inputs} onChange={inputs => onChange({ inputs })} />
      </div>
      <div className="mp-buttons">
        {facts?.inputs?.some(said => said.source === 'tried') && (
          // A refusal for another reason is not the model's word for good: the user takes it back.
          <button
            type="button"
            className="btn btn-small"
            onClick={() => ask(api.delete(`/providers/${provider.id}/tried-inputs?model=${encodeURIComponent(name)}`))}
          >
            Forget what was tried
          </button>
        )}
        {!isCli(provider.kind) && (
          <button
            type="button"
            className="btn btn-small"
            title="Asks the server, or Anthropic, again for its window and levels; no model is run"
            onClick={() => ask(api.post(`/providers/${provider.id}/find-again`))}
          >
            Find again
          </button>
        )}
        <button type="button" className="btn btn-small btn-danger" aria-label={`Remove ${name}`} onClick={onRemove}>
          Remove from the list
        </button>
      </div>
      {failed && (
        <p role="alert" className="alert">
          {failed}
        </p>
      )}
    </details>
  )
}

const tokenPaid = (provider: Provider) => paidOf(provider) === 'API key' && !provider.plan

/** One model, read and set: your word, its last jobs with why it was picked, and everything else under More. */
export function ModelReading(props: ReadingProps) {
  const { provider, model, avail, known, onChange, onProvider } = props
  const { name } = model
  const id = useId()
  const own = avail?.models.find(m => m.name === name)
  const said = known?.models.find(m => m.provider_id === provider.id && m.name === name)
  return (
    <>
      <button type="button" className="link-btn" onClick={onProvider}>
        {provider.name}
      </button>
      <h2 id="mp-reading-title" tabIndex={-1}>
        {name}
      </h2>
      <p className="muted">
        {own?.resolved && (
          <span title={`What ${name} runs today, as ${own.source} says: ${own.resolved}`}>
            Today it is {own.resolved}.{' '}
          </span>
        )}
        {useSaid(provider, model, avail)}
      </p>
      {(own?.retired || said?.retired) && (
        <p className="mp-warn">
          Being retired: models.dev says so. It still runs, and is no longer offered for new picks.
        </p>
      )}
      <YourWord name={name} word={wordOf(model, known)} unkept={props.unkept} onSave={note => onChange({ note })} />
      {props.onLately && (
        <Lately provider={provider} name={name} onLately={props.onLately} onOpenJob={props.onOpenJob} />
      )}
      {props.says !== undefined && <FromTheWeb says={props.says ?? undefined} />}
      {own?.note && (
        <section>
          <h3>{own.source} says</h3>
          <p>{own.note}</p>
          {own.read_on && <p className="muted">Read {dayOf(own.read_on, false)}.</p>}
        </section>
      )}
      <section>
        <div className="mp-line">
          <label htmlFor={`${id}-agents`}>
            Agents may use it
            <small>
              {tokenPaid(provider) ? 'Paid per token: agents on it cost money.' : 'Off: only you pick it, in a chat.'}
            </small>
          </label>
          <input
            id={`${id}-agents`}
            type="checkbox"
            role="switch"
            className="switch"
            aria-label="Agents may use it"
            checked={provider.for_agents && model.agents}
            onChange={e => onChange({ agents: e.target.checked })}
          />
        </div>
        <CopilotChoices provider={provider} model={model} onChange={onChange} />
        <MoreOf {...props} own={own} />
      </section>
    </>
  )
}
