import { type FormEvent, useState } from 'react'
import { errorText } from '../api/client'
import type { CataloguePrice, Price, Provider, Usage } from '../api/types'
import { isCli } from '../models/ModelsPage'
import { day } from './cost'

/** A price as typed: a number that is not negative, or null. */
const amount = (text: string) => (/^\d+(\.\d+)?$/.test(text.trim()) ? Number(text) : null)
/** A cache price box: left empty, or holding a price. */
const emptyOrPrice = (text: string, value: number | null) => !text.trim() || value !== null

/** What the boxes start from: the price shown, as typed; empty where it has none. */
const startOf = (shown: Price | CataloguePrice | undefined) => ({
  input: shown ? String(shown.input) : '',
  output: shown ? String(shown.output) : '',
  currency: shown?.currency ?? '',
  cacheRead: shown?.cache_read != null ? String(shown.cache_read) : '',
  cacheWrite: shown?.cache_write != null ? String(shown.cache_write) : '',
})
type Typed = ReturnType<typeof startOf>

const FIELDS: [keyof Typed, name: string, hint: string][] = [
  ['input', 'Sent', ''],
  ['output', 'Written', ''],
  ['cacheRead', 'Read from the cache', 'optional'],
  ['cacheWrite', 'Written to the cache', 'optional'],
  ['currency', 'Currency', 'USD'],
]

/** Whose price is used: the user's, or models.dev's where it has one. */
function Whose({ price, catalogue }: { price?: Price; catalogue?: CataloguePrice }) {
  if (!catalogue) return null
  const read = catalogue.read_on ? ` (${day(catalogue.read_on)})` : ''
  return (
    <p className="usage-note">
      {price
        ? `Your price is used. models.dev’s${read}: ${catalogue.input} / ${catalogue.output} ${catalogue.currency}.`
        : `models.dev’s price${read}, used until you save your own.`}
    </p>
  )
}

/**
 * What the user says a model costs, for a million tokens: written over models.dev's, which is used where the user wrote none.
 * An empty cache box is left out: those tokens then have no price.
 */
export function PriceForm({
  model,
  price,
  catalogue,
  onPrice,
  onRemovePrice,
}: {
  model: string
  price?: Price
  catalogue?: CataloguePrice
  /** Each throws ApiError with the server's reason. */
  onPrice: (price: Price) => Promise<void>
  onRemovePrice: (modelId: string) => Promise<void>
}) {
  // The user's price, else the catalogue's to start from: saved, it is the user's and wins.
  const [typed, setTyped] = useState(() => startOf(price ?? catalogue))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const sent = amount(typed.input)
  const written = amount(typed.output)
  // Each may be left empty; one that holds something must be a price.
  const read = amount(typed.cacheRead)
  const wrote = amount(typed.cacheWrite)
  const ready =
    sent !== null &&
    written !== null &&
    Boolean(typed.currency.trim()) &&
    emptyOrPrice(typed.cacheRead, read) &&
    emptyOrPrice(typed.cacheWrite, wrote)

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!ready || sent === null || written === null) return
    void run(() =>
      onPrice({
        model_id: model,
        input: sent,
        output: written,
        currency: typed.currency.trim(),
        ...(read !== null && { cache_read: read }),
        ...(wrote !== null && { cache_write: wrote }),
      }),
    )
  }

  return (
    <form className="usage-price" aria-label="Its price" onSubmit={submit}>
      <h4>Its price, for a million tokens</h4>
      {FIELDS.map(([field, name, hint]) => (
        <label key={field}>
          {name}
          <input
            className="input mono"
            inputMode={field === 'currency' ? undefined : 'decimal'}
            maxLength={field === 'currency' ? 8 : undefined}
            value={typed[field]}
            placeholder={hint}
            onChange={event => setTyped({ ...typed, [field]: event.target.value })}
          />
        </label>
      ))}
      <div className="usage-acts">
        <button type="submit" className="btn btn-primary btn-small" disabled={busy || !ready}>
          Save price
        </button>
        {price && (
          <button
            type="button"
            className="btn btn-small"
            disabled={busy}
            onClick={() => void run(() => onRemovePrice(model))}
          >
            {catalogue ? 'Use models.dev’s' : 'Remove'}
          </button>
        )}
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <Whose price={price} catalogue={catalogue} />
    </form>
  )
}

/**
 * Every model that can have a price, once: those with one, those that ran (a provider that is no longer known is not taken
 * for a CLI) and those an API provider names. Priced first, then by name. A CLI on a plan has no price for a token.
 */
export function pricedModels(
  providers: Provider[],
  rows: Usage['by_model'],
  prices: Price[],
  catalogue: CataloguePrice[],
): string[] {
  const priced = new Set(prices.map(p => p.model_id))
  const clis = providers.filter(p => isCli(p.kind)).map(p => p.name)
  return [
    ...new Set(
      [
        ...priced,
        ...rows.filter(row => !clis.includes(row.provider_name ?? '')).map(row => row.model_id),
        ...providers.filter(p => !isCli(p.kind)).flatMap(p => [p.default_model, ...(p.models ?? []).map(m => m.name)]),
        ...catalogue.map(c => c.model_id),
      ].filter((name): name is string => Boolean(name)),
    ),
  ].sort((a, b) => Number(priced.has(b)) - Number(priced.has(a)) || a.localeCompare(b))
}
