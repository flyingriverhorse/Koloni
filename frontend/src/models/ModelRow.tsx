import { CaretDown, CaretRight, X } from '@phosphor-icons/react'
import { type ReactNode, useEffect, useId, useState } from 'react'
import { api } from '../api/client'
import {
  EFFORTS,
  TIERS,
  type Availability,
  type Effort,
  type ModelFacts,
  type ModelInput,
  type Provider,
  type Tier,
} from '../api/types'
import { dayOf, type LoadFacts, sourceOf, useModelFacts } from './levels'
import { shortName } from './modelName'
import { InputIcons, inputsLine, MarkInputs, withMarks } from './inputs'
import { type ContextTier, isCli } from './ModelsPage'
import {
  fusionHint,
  NOT_ON_PLAN,
  type Routing,
  type RoutingChoice,
  ROUTING_WHY,
  routingChoices,
  routingOf,
} from './routing'

/** Beside a model: usable now, not (and why), or not known. A glyph of its own for each, not only a colour
 *  (and not the row's remove cross). */
function Mark({ state, why }: Availability['models'][number]) {
  const [glyph, look, said] =
    state === 'usable'
      ? ['●', 'tag tag-ok', 'Usable now']
      : state === 'unusable'
        ? ['!', 'tag tag-del', `Cannot be used: ${why}`]
        : ['?', 'tag', `Not known if usable: ${why}`]
  return (
    <span className={look} role="img" aria-label={said} title={said}>
      {glyph}
    </span>
  )
}

export interface GuideRow {
  name: string
  note: string
  tier: Tier | null
  agents: boolean
  /** On a provider not added yet, until the user says it of this model: `agents` is what the provider's kind and address
   *  give (`agentsFromStart`). */
  follows?: boolean
  /** False: switched off. Left out (a new row, a catalogue's), what it has on the server is kept. */
  enabled?: boolean
  /** B-396: why KOLONİ switched it off (a CLI refused it); never sent back. */
  off_why?: string | null
  inputs?: ModelInput[] | null
  context?: ContextTier | null
  /** Copilot's auto or fusion on your GitHub account: its routing; left out, what it had is kept. */
  routing?: Routing | null
}

/** A window in tokens, short: 200k, 1M. */
const tokens = (n: number) => (n >= 1e6 ? `${+(n / 1e6).toFixed(1)}M` : `${Math.round(n / 1000)}k`)

/** A fact of a model in the table; "–" where nothing says it. Where it came from is said in the unfolded row, and in
 *  `title` where given. */
function Fact({ value, title }: { value: string | null; title?: string }) {
  return value === null ? (
    <td className="muted" title={title ?? 'Not known'}>
      –
    </td>
  ) : (
    <td title={title}>{value}</td>
  )
}

/** How many times Codex's list was read for this row: Codex's own window is read with it (the availability), so its
 *  facts are looked up again each time. */
function useListed(provider: Provider | null, avail: Availability['models'][number] | null | undefined): number {
  const [times, setTimes] = useState(0)
  const listed = provider?.kind === 'codex_cli' ? avail : undefined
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
function windowWords(facts: ModelFacts | null | undefined, provider: Provider | null): string | undefined {
  if (!facts) return undefined
  const cli = provider !== null && isCli(provider.kind) && !provider.base_url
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

/** A fact of a model unfolded, and where it came from. */
function Known({ name, value, from }: { name: string; value: ReactNode | null; from?: string }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>
        {value ?? '–'}
        {value !== null && from && <span className="src">{from}</span>}
      </dd>
    </div>
  )
}

/** The levels a model takes, from its lowest to its highest; "none" where it takes none. */
function levels(efforts: Effort[] | null | undefined): string | null {
  if (!efforts) return null
  if (!efforts.length) return 'none'
  const [low, high] = [EFFORTS[efforts[0]], EFFORTS[efforts[efforts.length - 1]]]
  return low === high ? low : `${low}–${high}`
}

/** One model of the guide: its name and tier as you set them and what is known of it; unfolded, each fact with
 *  its source, its note for agents and what it was used for. */
export function ModelRow({
  row,
  provider,
  avail,
  used,
  onFacts,
  onTier,
  onAgents,
  onEnabled,
  onInputs,
  onContext,
  onRouting,
  onNote,
  onNoteDone,
  onRemove,
}: {
  row: GuideRow
  provider: Provider | null
  /** Whether it can be used now: undefined before that is read, null where nothing was said of it. */
  avail?: Availability['models'][number] | null
  /** What it was used for in the last 30 days, in words; null where that is not known. */
  used: string | null
  onFacts?: LoadFacts
  onTier: (tier: Tier | null) => void
  onAgents: (agents: boolean) => void
  onEnabled: (enabled: boolean) => void
  onInputs: (inputs: ModelInput[]) => void
  onContext: (context: ContextTier) => void
  onRouting: (routing: Routing | null) => void
  onNote: (note: string) => void
  /** The note is left: it is saved. */
  onNoteDone: () => void
  onRemove: () => void
}) {
  const name = row.name
  // Each time what was tried is taken away, or Find again is pressed, the facts are read again.
  const [forgot, setForgot] = useState(0)
  // (Both only grow: their sum changes whenever one does.)
  const facts = useModelFacts(onFacts, provider ? provider.id : null, name, forgot + useListed(provider, avail))
  const [open, setOpen] = useState(false)
  const efforts = facts?.efforts
  const price = facts?.price
  const from = (fact: string) => (facts?.sources[fact] ? sourceOf(facts, fact) : undefined)
  const said = (n: number | null | undefined) => (n ? `${n.toLocaleString('en-US')} tokens` : null)
  const plan = provider !== null && isCli(provider.kind) && !provider.base_url
  // K-copilot-baglam: GitHub's context tiers; on a model server of your own there are none.
  const tiered = provider?.kind === 'copilot_cli' && !provider.base_url
  const [shown] = windowOf(facts)
  const catalogued = shown ? tokens(shown) : null
  const windowFrom = windowWords(facts, provider)
  const on = row.enabled !== false

  /** Its name, the button that unfolds it, whether it can be used now, what it takes, and whether it is retired or off. */
  const nameCell = () => (
    <td>
      <span className="model-name">
        <button
          type="button"
          className="icon-btn"
          aria-expanded={open}
          aria-label={`What is known of ${name}`}
          onClick={() => setOpen(!open)}
        >
          {open ? <CaretDown size={12} /> : <CaretRight size={12} />}
        </button>
        {avail !== undefined && <span className="model-mark">{avail && <Mark {...avail} />}</span>}
        {/* (whole up to 40 characters, then cut in the middle: never a letter a line beside a long reason) */}
        <span className="mono model-name-text" title={name}>
          {shortName(name)}
        </span>
        {/* An alias, and the model its CLI says it runs today (`resolved`): what is sent stays the name. */}
        {avail?.resolved && (
          <span className="mono muted" title={`What ${name} runs today, as ${avail.source} says: ${avail.resolved}`}>
            → <span className="visually-hidden">runs today </span>
            {shortName(avail.resolved)}
          </span>
        )}
        <InputIcons facts={withMarks(facts, row.inputs)} />
        {(avail?.retired || facts?.deprecated) && <span className="tag">being retired</span>}
        {/* Switched off (B-396) - and why, where KOLONİ did it, on a line of its own under the name. */}
        {!on && <span className="tag">off</span>}
      </span>
      {!on && row.off_why && <span className="muted model-off-why">{row.off_why}</span>}
    </td>
  )

  /** Unfolded: each fact with its source, Find again on a server, what it takes, its note for agents and its use. */
  const factsRow = () => (
    <tr className="model-facts">
      <td colSpan={9}>
        {/* shortcut: what a model knows up to is not read from models.dev yet; add it when the catalogue's copy keeps it. */}
        <dl className="model-facts-grid">
          <Known name="Context window" value={said(shown)} from={windowFrom} />
          <Known name="Max output" value={said(facts?.max_output)} from={from('max_output')} />
          {provider && (provider.kind === 'openai_compat' || provider.kind === 'anthropic') && (
            <div>
              <dt>Changed on the server?</dt>
              <dd>
                <button
                  type="button"
                  className="link-btn"
                  title="Asks the server, or Anthropic, again for its window and levels; no model is run"
                  onClick={() =>
                    void api.post(`/providers/${provider.id}/find-again`).then(
                      () => setForgot(n => n + 1),
                      () => {},
                    )
                  }
                >
                  Find again
                </button>
              </dd>
            </div>
          )}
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
          <Known name="Known tier" value={facts?.tier ?? null} from={from('tier')} />
          <Known name="Takes besides text" value={inputsLine(withMarks(facts, row.inputs)?.inputs)} />
          <div>
            <dt>Mark by hand</dt>
            <dd>
              <MarkInputs name={name} marked={row.inputs} known={facts?.inputs} onChange={onInputs} />
              {provider && facts?.inputs?.some(said => said.source === 'tried') && (
                // A refusal for another reason is not the model's word for good: the user takes it back.
                <button
                  type="button"
                  className="link-btn"
                  onClick={() =>
                    void api.delete(`/providers/${provider.id}/tried-inputs?model=${encodeURIComponent(name)}`).then(
                      () => setForgot(n => n + 1),
                      () => {},
                    )
                  }
                >
                  Forget what was tried
                </button>
              )}
            </dd>
          </div>
          <NoteField name={name} note={row.note} avail={avail} onNote={onNote} onNoteDone={onNoteDone} />
          {/* shortcut: which roles the Lead picked it for is not in the usage record; add it with Agents' history (81b). */}
          <Known name="Used in 30 days" value={used} />
        </dl>
      </td>
    </tr>
  )

  return (
    <>
      {/* Switched off: faded as a model with no tier is, and said. */}
      <tr className={!on ? 'model-untiered model-off' : row.tier ? undefined : 'model-untiered'}>
        {nameCell()}
        <TierCell name={name} row={row} facts={facts} onTier={onTier} />
        <ContextCell
          tiered={tiered}
          name={name}
          row={row}
          catalogued={catalogued}
          why={windowFrom}
          onContext={onContext}
        >
          <RoutingSelect
            provider={provider}
            routed={routingOf(provider, name)}
            name={name}
            value={row.routing}
            onRouting={onRouting}
          />
        </ContextCell>
        <Fact value={facts?.max_output ? tokens(facts.max_output) : null} />
        <Fact value={levels(efforts)} />
        <Fact value={plan ? 'plan' : price ? `${price.input} / ${price.output}` : null} />
        <td>
          <input
            type="checkbox"
            role="switch"
            className="model-agents"
            aria-label={`Agents may use ${name}`}
            checked={row.agents}
            onChange={e => onAgents(e.target.checked)}
          />
        </td>
        <td>
          <input
            type="checkbox"
            role="switch"
            className="switch"
            aria-label={`${name} on`}
            title="Off: nothing new starts on it - no chat, no agent, no learning. An answer already running goes on until it ends; Stop ends it now."
            checked={on}
            onChange={e => onEnabled(e.target.checked)}
          />
        </td>
        <td>
          <button type="button" className="icon-btn" aria-label={`Remove ${name}`} onClick={onRemove}>
            <X size={13} />
          </button>
        </td>
      </tr>
      {open && factsRow()}
    </>
  )
}

/** Its note for agents as you write it; with none of yours, its CLI's own description is its note, said to be that CLI's
 *  list's (`avail.note`, `source`, `read_on`). */
function NoteField({
  name,
  note,
  avail,
  onNote,
  onNoteDone,
}: {
  name: string
  note: string
  avail?: Availability['models'][number] | null
  onNote: (note: string) => void
  onNoteDone: () => void
}) {
  const noteId = useId()
  return (
    <div>
      <dt>
        <label htmlFor={noteId}>Its note for agents</label>
      </dt>
      <dd>
        <input
          id={noteId}
          className="input"
          aria-label={`Note of ${name}`}
          value={note}
          maxLength={240}
          placeholder={avail?.note ?? 'Optional: what it is for'}
          onChange={e => onNote(e.target.value)}
          onBlur={onNoteDone}
        />
        {!note && avail?.note && avail.read_on && (
          <span className="src">{`${avail.source}, read ${dayOf(avail.read_on, false)}`}</span>
        )}
      </dd>
    </div>
  )
}

/** A model's tier as you set it, and "you" where it is not the catalogue's. */
function TierCell({
  name,
  row,
  facts,
  onTier,
}: {
  name: string
  row: GuideRow
  facts: ModelFacts | null | undefined
  onTier: (tier: Tier | null) => void
}) {
  return (
    <td>
      <select
        className="input"
        aria-label={`Tier of ${name}`}
        title="How strong this model is"
        value={row.tier ?? ''}
        onChange={e => onTier((e.target.value || null) as Tier | null)}
      >
        <option value="">no tier</option>
        {TIERS.map(tier => (
          <option key={tier} value={tier}>
            {tier}
          </option>
        ))}
      </select>
      {/* (One changed here and not saved yet is yours too: the facts are of the saved row.) */}
      {row.tier && facts && (facts.tier !== row.tier || facts.sources.tier === 'you') && (
        <span className="src" title="Set by you, not the catalogue’s">
          you
        </span>
      )}
    </td>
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

/** Copilot's auto's or fusion's routing on your GitHub account (`routed`), by what its account offers; nothing for
 *  any other model. */
function RoutingSelect({
  provider,
  routed,
  name,
  value,
  onRouting,
}: {
  provider: Provider | null | undefined
  routed: 'auto' | 'fusion' | null
  name: string
  value: Routing | null | undefined
  onRouting: (routing: Routing | null) => void
}) {
  if (!routed) return null
  // (Fusion on a plan with no Standard nor Fast: what Default sends - said beside it, as a row's off is.)
  const hint = routed === 'fusion' ? fusionHint(provider, value) : null
  return (
    <>
      <select
        className="input"
        aria-label={`Routing of ${name}`}
        title={ROUTING_WHY[routed]}
        value={value ?? ''}
        onChange={e => onRouting((e.target.value || null) as Routing | null)}
      >
        <option value="">Default</option>
        <RoutingOptions choices={routingChoices(provider, routed, value)} />
      </select>
      {hint && <span className="muted model-off-why">{hint}</span>}
    </>
  )
}

/** Copilot on GitHub's context tier, with the catalogue's window beside it (and its auto's or fusion's routing,
 *  `children`); any other model's window as a fact. */
function ContextCell({
  tiered,
  name,
  row,
  catalogued,
  why,
  onContext,
  children,
}: {
  tiered: boolean
  name: string
  row: GuideRow
  catalogued: string | null
  /** Where the window came from, or why it is not known (`windowWords`). */
  why?: string
  onContext: (context: ContextTier) => void
  children?: ReactNode
}) {
  return tiered ? (
    <td>
      <select
        className="input"
        aria-label={`Context of ${name}`}
        title="Copilot’s context window. Long costs more and holds only for the models Copilot offers it for."
        value={row.context ?? 'default'}
        onChange={e => onContext(e.target.value as ContextTier)}
      >
        <option value="default">Default</option>
        <option value="long_context">Long</option>
      </select>
      {/* shortcut: the catalogue has one window per model, which for Copilot may be the long tier's; the long
          tier's own size is not known, so none is shown for it. Show both once they are measured. */}
      {row.context !== 'long_context' && catalogued && (
        <span className="src" title={why ?? 'The catalogue’s context window'}>
          {catalogued}
        </span>
      )}
      {children}
    </td>
  ) : (
    <Fact value={catalogued} title={why} />
  )
}
