import { Plus, X } from '@phosphor-icons/react'
import { useState } from 'react'
import { errorText } from '../api/client'
import type { Availability, CatalogueFill, ModelInput, ModelsKnown, Provider, Tier } from '../api/types'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { Mark, TierSelect } from './ModelCell'
import { shortName } from './modelName'
import type { ContextTier, ListedModel, ModelChange, Props as PageProps } from './ModelsPage'
import { type Model, tokens, usableOf } from './modelText'
import type { Routing } from './routing'

export const MAX_MODELS = 30

/** A row not saved yet: a new provider's, or a catalogue's proposal. */
export interface GuideRow {
  name: string
  note: string
  tier: Tier | null
  agents: boolean
  /** On a provider not added yet, until the user says it of this model: `agents` is what the provider's kind and address
   *  give (`agentsFromStart`). */
  follows?: boolean
  inputs?: ModelInput[] | null
  context?: ContextTier | null
  /** Copilot's auto or fusion on your GitHub account: its routing; left out, what it had is kept. */
  routing?: Routing | null
}

/** What a row says that its saved one (`was`) does not; of one added, what a new one would not say of itself. */
export const changeOf = (provider: Provider, row: GuideRow, was?: Provider['models'][number]): ModelChange => ({
  name: row.name,
  ...(row.note.trim() !== (was?.note ?? '') && { note: row.note.trim() || null }),
  ...(row.tier !== (was?.tier ?? null) && { tier: row.tier }),
  ...(row.agents !== (provider.for_agents && (was?.agents ?? true)) && { agents: row.agents }),
})

interface Props extends Pick<PageProps, 'onSave'> {
  provider: Provider | null
  known: ModelsKnown | null
  rows: GuideRow[]
  /** The rows wait for their own Save: a new provider's, a proposal's. Null: they are the saved ones. */
  drafted: boolean
  /** Null: the saved ones again. */
  setRows: (rows: GuideRow[] | null) => void
  listed: ListedModel[]
  /** What a model added says of agents. */
  joins: Pick<GuideRow, 'agents' | 'follows'>
  avail?: Availability | null
  onCheck?: () => Promise<void>
  /** A saved model changed by itself, and one opened beside. */
  onChange: (name: string, what: Omit<ModelChange, 'name'>) => void
  onOpen: (name: string) => void
  adding: string | null
  setAdding: (adding: string | null) => void
  add: () => void
  listId: string
  propose: (() => Promise<CatalogueFill>) | null
  busy: boolean
  run: (action: () => Promise<void>) => Promise<void>
  draft: string
  noCatalogue: string | null
  setNoCatalogue: (draft: string | null) => void
  leftOut: number | null
  setLeftOut: (leftOut: number | null) => void
  modelsError: string | null
  setModelsError: (error: string | null) => void
  toast: string | null
  setToast: (toast: string | null) => void
}

/** The saved models: each opens beside; whether agents may use it, and whether anybody may. */
function SavedModels({
  provider,
  known,
  avail,
  onChange,
  onOpen,
}: Pick<Props, 'known' | 'avail' | 'onChange' | 'onOpen'> & { provider: Provider }) {
  return (
    <ul className="mp-list" aria-label="Models agents and you can pick">
      <li className="mp-list-head muted">
        <span>Model</span>
        <span>
          Agents{' '}
          <Hint doc={GUIDE.providerModels}>
            On: agents may pick this model by themselves (tiers, Auto). Off: only you pick it in a chat.
          </Hint>
        </span>
        <span>
          On{' '}
          <Hint doc={GUIDE.providerModels}>
            Off: nobody uses this model, not you, not agents, not the tiers. KOLONİ switches a model off itself when
            Copilot says it can’t use it on your account (the reason shows beside it). The provider’s own switch turns
            all its models off.
          </Hint>
        </span>
      </li>
      {provider.models.map(model => {
        const [look, word] = usableOf(provider, model, avail)
        const size = known?.models.find(m => m.provider_id === provider.id && m.name === model.name)?.window
        return (
          <li key={model.name}>
            <span>
              <button type="button" title={model.name} onClick={() => onOpen(model.name)}>
                <Mark look={look} />
                {shortName(model.name)}
              </button>
              <small>{[word, size && `${tokens(size)} context`].filter(Boolean).join(', ')}</small>
              {model.off_why && model.enabled === false && <small>{model.off_why}</small>}
            </span>
            <input
              type="checkbox"
              role="switch"
              className="switch"
              aria-label={`Agents may use ${model.name}`}
              checked={provider.for_agents && model.agents}
              onChange={e => onChange(model.name, { agents: e.target.checked })}
            />
            <input
              type="checkbox"
              role="switch"
              className="switch"
              aria-label={`${model.name} on`}
              title="Off: nothing new starts on it - no chat, no agent, no learning. An answer already running goes on until it ends; Stop ends it now."
              checked={model.enabled !== false}
              onChange={e => onChange(model.name, { enabled: e.target.checked })}
            />
          </li>
        )
      })}
    </ul>
  )
}

/** The rows of a new provider or a proposal, as they will be saved: each with its tier, agents and note. */
function DraftedModels({
  provider,
  avail,
  rows,
  setRows,
}: Pick<Props, 'provider' | 'avail' | 'rows'> & { setRows: (rows: GuideRow[]) => void }) {
  /** Whether a proposed one can be used, where its provider was read. */
  const use = (row: GuideRow) => {
    if (!provider) return null
    const [look, word] = usableOf(provider, { ...row, enabled: true, off_why: null } as Model, avail)
    return (
      <small>
        <Mark look={look} /> {word}
      </small>
    )
  }
  const change = (index: number, what: Partial<GuideRow>) =>
    setRows(rows.map((row, at) => (at === index ? { ...row, ...what } : row)))
  return (
    <ul className="mp-list mp-list-draft" aria-label="Models agents and you can pick">
      {rows.map((row, at) => (
        <li key={row.name}>
          <span title={row.name}>
            {shortName(row.name)}
            {use(row)}
          </span>
          <TierSelect label={`Tier of ${row.name}`} value={row.tier} onChange={tier => change(at, { tier })} />
          <label>
            Agents
            <input
              type="checkbox"
              role="switch"
              className="switch"
              aria-label={`Agents may use ${row.name}`}
              checked={row.agents}
              onChange={e => change(at, { agents: e.target.checked, follows: false })}
            />
          </label>
          <button
            type="button"
            className="icon-btn"
            aria-label={`Remove ${row.name}`}
            onClick={() => setRows(rows.filter((_, i) => i !== at))}
          >
            <X size={13} />
          </button>
          <input
            className="input"
            aria-label={`Note of ${row.name}`}
            value={row.note}
            maxLength={240}
            placeholder="Optional: what it is good for"
            onChange={e => change(at, { note: e.target.value })}
          />
        </li>
      ))}
    </ul>
  )
}

/** The models agents and you can pick here: the saved ones, each change of one saved at once; or those not saved yet. */
export function ProviderModels({
  provider,
  known,
  rows,
  drafted,
  setRows,
  listed,
  joins,
  avail,
  onSave,
  onCheck,
  onChange,
  onOpen,
  adding,
  setAdding,
  add,
  listId,
  propose,
  busy,
  run,
  draft,
  noCatalogue,
  setNoCatalogue,
  leftOut,
  setLeftOut,
  modelsError,
  setModelsError,
  toast,
  setToast,
}: Props) {
  // Why a fill proposed no more than it did (a Copilot account that lists no models, or one not added yet).
  const [fillNote, setFillNote] = useState<string | null>(null)
  // The saved models a proposal was made over: what it changes and takes off is said against these.
  const [over, setOver] = useState<Provider['models']>([])
  /** While a proposal is in the list unsaved: that it is, what was left out, and - for a saved provider - its Save and Cancel. */
  const proposed = () =>
    leftOut !== null && (
      <div role="status" className="muted provider-note">
        Proposed from the catalogue and the provider’s own list, not saved yet: look it over, then save it.
        {leftOut > 0 &&
          ` ${leftOut} left out: models that cannot chat, or past the ${MAX_MODELS} the list holds (the strongest are kept).`}
        {provider && (
          <span className="role-actions">
            <button
              type="button"
              className="btn btn-small btn-primary"
              onClick={() =>
                void run(async () => {
                  setModelsError(null)
                  try {
                    await onSave(provider.id, {
                      changed: rows.flatMap(row => {
                        const was = over.find(m => m.name === row.name)
                        const change = changeOf(provider, row, was)
                        return was && Object.keys(change).length === 1 ? [] : [change]
                      }),
                      removed: over.filter(m => !rows.some(row => row.name === m.name)).map(m => m.name),
                    })
                    setToast('The proposed models are saved.')
                    setLeftOut(null)
                    setRows(null)
                  } catch (err) {
                    setModelsError(errorText(err)) // (the proposal stays, to save again)
                  }
                })
              }
            >
              Save these models
            </button>
            <button
              type="button"
              className="btn btn-small"
              onClick={() => {
                setLeftOut(null)
                setRows(null)
              }}
            >
              Cancel
            </button>
          </span>
        )}
      </div>
    )
  const list = () => {
    if (!rows.length) return <p className="muted">No model on its list yet.</p>
    if (drafted || !provider) return <DraftedModels provider={provider} avail={avail} rows={rows} setRows={setRows} />
    return <SavedModels provider={provider} known={known} avail={avail} onChange={onChange} onOpen={onOpen} />
  }
  return (
    <div className="provider-models">
      {list()}
      <MoreListed avail={avail} rows={rows} onAdd={setAdding} />
      {adding !== null && (
        <div className="model-add">
          <input
            className="input mono"
            list={listId}
            aria-label="New model’s name"
            value={adding}
            maxLength={200}
            placeholder="As the provider knows it"
            autoFocus
            onChange={e => setAdding(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter') {
                e.preventDefault()
                add()
              } else if (e.key === 'Escape') {
                e.preventDefault() // (the window stays open)
                setAdding(null)
              }
            }}
          />
          <button type="button" className="btn btn-small btn-primary" onClick={add}>
            Add
          </button>
          <button type="button" className="btn btn-small" onClick={() => setAdding(null)}>
            Cancel
          </button>
        </div>
      )}
      <div className="role-actions">
        {adding === null && (
          <button
            type="button"
            className="btn btn-small"
            disabled={rows.length >= MAX_MODELS}
            onClick={() => setAdding('')}
          >
            <Plus size={13} />
            Add a model
          </button>
        )}
        {propose && (
          <button
            type="button"
            className="btn btn-small"
            disabled={busy}
            title="Proposes the known models; nothing is saved until you save them"
            onClick={() =>
              void run(async () => {
                const offer = await propose()
                setFillNote(offer.note ?? null)
                // Copilot not added yet: its account is asked once it is, and nothing is proposed before.
                if (offer.note && !provider) return
                // Nothing beyond what was typed: there is no catalogue for it.
                // shortcut: a list that already holds every catalogued model reads as none
                // too; let the answer say whether there is a catalogue if that ever matters.
                const none = !provider && offer.models.length === listed.length && offer.left_out === 0
                setNoCatalogue(none ? draft : null)
                // A model already listed keeps whether agents may use it; one more joins the provider's way.
                setOver(provider?.models ?? [])
                const had = new Map(rows.map(row => [row.name, { agents: row.agents, follows: row.follows }]))
                setRows(
                  offer.models.map(m => ({
                    name: m.name,
                    note: m.note ?? '',
                    tier: m.tier ?? null,
                    // (One added in another window and closed to agents there stays so.)
                    ...(had.get(m.name) ?? { ...joins, agents: joins.agents && m.agents !== false }),
                    ...(m.context && { context: m.context }),
                    ...(m.routing && { routing: m.routing }),
                  })),
                )
                setLeftOut(none ? null : offer.left_out)
              })
            }
          >
            Fill from the catalogue
          </button>
        )}
        {provider && onCheck && (
          <button
            type="button"
            className="btn btn-small"
            disabled={busy}
            title="Looks again whether each model can be used now; no model is run"
            onClick={() => void run(onCheck)}
          >
            Check
          </button>
        )}
        <Hint doc={GUIDE.providerModels}>
          Your own list, kept with this provider and offered wherever a model is picked; an agent can choose only these
          here, besides the default model. A model with no tier is only ever picked by name.
        </Hint>
      </div>
      {fillNote && (
        <span role="note" className="muted provider-note">
          {fillNote}
        </span>
      )}
      {noCatalogue === draft && (
        <span className="muted provider-note">
          No catalogue for this address; the models will be listed once it is added.
        </span>
      )}
      {proposed()}
      {modelsError && (
        <div role="alert" className="alert">
          {modelsError}
        </div>
      )}
      {/* A change saved at once is said for a moment; there is nothing to undo but the change itself. */}
      <span role="status" className="muted provider-note">
        {toast}
      </span>
    </div>
  )
}

/** What a CLI's own list keeps out of its own picker (its older models) and this list does not hold: under a fold, each
 *  added by its name (the Add box opens with it). */
function MoreListed({
  avail,
  rows,
  onAdd,
}: {
  avail?: Availability | null
  rows: GuideRow[]
  onAdd: (name: string) => void
}) {
  const folded = avail?.models.filter(m => m.hidden && !rows.some(row => row.name === m.name)) ?? []
  if (!folded.length) return null
  return (
    <details className="more">
      <summary>{`More in ${folded[0].source} (${folded.length}): older, or not in its own picker`}</summary>
      <ul>
        {folded.map(m => (
          <li key={m.name}>
            <button type="button" className="link-btn mono" title={`Add ${m.name}`} onClick={() => onAdd(m.name)}>
              {shortName(m.name)}
            </button>
            {m.note && <span className="muted"> {m.note}</span>}
          </li>
        ))}
      </ul>
    </details>
  )
}
