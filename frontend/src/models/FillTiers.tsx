import { useCallback, useEffect, useRef, useState } from 'react'
import { errorText } from '../api/client'
import { TIERS, type FillAll, type FilledProvider, type Tier } from '../api/types'

interface Props {
  /** Every provider's tiers proposed from the catalogue; nothing is saved. Throws ApiError. */
  onFillAll?: () => Promise<FillAll>
  /** What was shown, as the user left it, saved in one go. Throws ApiError. */
  onSaveFillAll?: (providers: FilledProvider[]) => Promise<void>
  /** Once it is saved (with what that says) or left. */
  onClose: (saved?: string) => void
}

const SAVED = 'The tiers are saved: each role now runs on the first model of its tier that may be picked for it.'

/** In the Models page's reading side: a preview of every provider's tiers from the catalogue. Nothing changes before Save. */
export function FillTiers({ onFillAll, onSaveFillAll, onClose }: Props) {
  const [shown, setShown] = useState<FillAll | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Set as the preview comes: the keyboard goes to its heading once that is drawn.
  const focus = useRef(false)
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    // Kept until it is drawn: a page render that commits just before the preview comes runs this first (e2e 60d, CI).
    if (!focus.current || !heading.current) return
    heading.current.focus()
    focus.current = false
  })
  const propose = useCallback(async () => {
    if (!onFillAll) return
    setBusy(true)
    setError(null)
    try {
      const told = await onFillAll()
      focus.current = true
      setShown(told)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }, [onFillAll])
  useEffect(() => {
    void propose()
  }, [propose])
  if (!onFillAll || !onSaveFillAll) return null

  async function act(action: () => Promise<void>) {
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
  const change = (id: string, patch: (p: FilledProvider) => Partial<FilledProvider>) =>
    setShown(all => all && { ...all, providers: all.providers.map(p => (p.id === id ? { ...p, ...patch(p) } : p)) })
  const notes = shown?.notes ?? {}
  const setTier = (p: FilledProvider, index: number, tier: Tier | null) =>
    change(p.id, was => ({
      models: was.models.map((m, at) =>
        at !== index
          ? m
          : // A note the catalogue gave for the old tier becomes its note for the new one: never one that says otherwise.
            {
              ...m,
              tier,
              note: m.note && Object.values(notes).includes(m.note) ? ((tier && notes[tier]) ?? null) : m.note,
            },
      ),
      // A provider the catalogue does not know is ticked once you give it a tier (design §3b).
      ...(tier && !p.catalogued ? { for_agents: true } : {}),
    }))
  const alert = error && (
    <div role="alert" className="alert">
      {error}
    </div>
  )

  // Being proposed, or why it could not be.
  if (!shown)
    return (
      <section className="fill-tiers" aria-label="Tiers from the catalogue">
        {alert ?? <p className="muted">Reading the catalogue…</p>}
        <button type="button" className="btn" onClick={() => onClose()}>
          Cancel
        </button>
      </section>
    )
  return (
    <section className="fill-tiers fill-tiers-open fill-tiers-panel" aria-labelledby="fill-tiers-heading">
      <h3 id="fill-tiers-heading" ref={heading} tabIndex={-1}>
        Tiers from the catalogue
      </h3>
      <p className="muted provider-note">
        Look them over: nothing changes until you save them. A CLI on your plan whose command is on this machine comes
        ticked for agents; a provider paid by the token stays as it was, for you to tick.
      </p>
      {shown.providers.map(p => (
        <fieldset key={p.id} className="provider-server">
          <legend>{p.name}</legend>
          <label className="choice" htmlFor={`fill-${p.id}`}>
            <input
              id={`fill-${p.id}`}
              type="checkbox"
              aria-label={`Agents may use this provider: ${p.name}`}
              checked={p.for_agents}
              onChange={e => change(p.id, () => ({ for_agents: e.target.checked }))}
            />
            <span>Agents may use this provider</span>
          </label>
          {p.models.length === 0 ? (
            <p className="muted provider-note">No catalogue and no models listed: add its models on the Models page.</p>
          ) : (
            // A narrow window scrolls the table, not the page.
            <div className="fill-tiers-scroll">
              <table className="usage-table fill-tiers-table" aria-label={`${p.name}: models and tiers`}>
                <thead>
                  <tr>
                    <th scope="col">Model</th>
                    <th scope="col">Tier</th>
                    <th scope="col">Note</th>
                  </tr>
                </thead>
                <tbody>
                  {p.models.map((m, index) => (
                    <tr key={m.name}>
                      <th scope="row" className="mono">
                        {m.name}
                      </th>
                      <td>
                        <select
                          className="input"
                          aria-label={`Tier of ${m.name} on ${p.name}`}
                          value={m.tier ?? ''}
                          onChange={e => setTier(p, index, (e.target.value || null) as Tier | null)}
                        >
                          <option value="">no tier</option>
                          {TIERS.map(tier => (
                            <option key={tier} value={tier}>
                              {tier}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="muted">{m.note ?? '–'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </fieldset>
      ))}
      {alert}
      <div className="role-actions">
        <button
          type="button"
          className="btn btn-primary"
          disabled={busy}
          onClick={() =>
            void act(async () => {
              await onSaveFillAll(shown.providers)
              onClose(SAVED)
            })
          }
        >
          Save these tiers
        </button>
        <button type="button" className="btn" disabled={busy} onClick={() => onClose()}>
          Cancel
        </button>
      </div>
    </section>
  )
}
