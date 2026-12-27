import { type DragEvent, type KeyboardEvent, type ReactNode, useRef, useState } from 'react'
import { TIER_NAMES } from '../agents/liveLine'
import { TIERS, type Tier, type Tiers } from '../api/types'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { modelName } from '../shell/modelName'

export type Listed = Tiers[Tier][number]
export const sameModel = (a: Listed, b: Listed) => a.provider_id === b.provider_id && a.model === b.model

interface Props {
  tiers: Tiers
  /** Why agents pass a model over now ("switched off", "not signed in"); null: they may use it. */
  why: (one: Listed) => string | null
  /** The share of a provider's plan that is used, where it is at or past its "Step down a tier at"; else null. */
  past: (providerId: string) => number | null
  /** The models with no tier. */
  loose: { name: string; open: () => void }[]
  /** Puts a model at a place of a list: its own, or another's - its tier changes then. */
  onPlace: (one: Listed, tier: Tier, at: number) => void
  onOpen: (one: Listed) => void
  /** Why the last order was not taken. */
  error: string | null
  /** Fill tiers. */
  children?: ReactNode
}

/** What a tier's list comes to now: none of it can run, or its first runs a list lower for its plan's sake. */
function comesTo(tiers: Tiers, tier: Tier, { why, past }: Pick<Props, 'why' | 'past'>): string | null {
  const list = tiers[tier]
  if (!list.length) return null
  const first = list.find(one => !why(one))
  if (!first) return 'None of these can run now. The Orchestrator is told, and picks another.'
  const used = past(first.provider_id)
  const below = TIERS[TIERS.indexOf(tier) - 1]
  const lower = used !== null && below && tiers[below].find(one => one.provider_id === first.provider_id && !why(one))
  return lower
    ? `${used}% of ${first.provider_name}’s plan is used, so ${modelName(lower.model)} runs in the place of ${modelName(first.model)}.`
    : null
}

/**
 * Strongest, Balanced and Fast, each in the order it is tried: only who comes next where no model was named, or the one
 * named cannot run. A model is dragged to its place, or moved with Alt and an arrow; each change is saved at once.
 */
export function ReserveOrder({ tiers, why, past, loose, onPlace, onOpen, error, children }: Props) {
  const [dragged, setDragged] = useState<Listed | null>(null)
  // Where it would go, as it is dragged.
  const [spot, setSpot] = useState<{ tier: Tier; at: number } | null>(null)
  const box = useRef<HTMLDetailsElement>(null)
  const none = TIERS.every(tier => tiers[tier].length === 0)

  /** The place under the pointer: before the first model whose middle is right of it, or under it. */
  function placeOf(event: DragEvent<HTMLElement>): number {
    const chips = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('.mp-chip'))
    const at = chips.findIndex(chip => {
      const { left, width, bottom } = chip.getBoundingClientRect()
      return event.clientY < bottom && event.clientX < left + width / 2
    })
    return at < 0 ? chips.length : at
  }
  function drop(event: DragEvent<HTMLElement>, tier: Tier) {
    event.preventDefault()
    if (dragged) {
      const at = placeOf(event)
      const from = tiers[tier].findIndex(one => sameModel(one, dragged))
      const to = from >= 0 && from < at ? at - 1 : at // (its own place closes behind it)
      if (to !== from) onPlace(dragged, tier, to)
    }
    setDragged(null)
    setSpot(null)
  }
  /** Arrows walk a list; with Alt they move the model itself - left and right in its list, up and down to the next one. */
  function onKey(event: KeyboardEvent<HTMLElement>, one: Listed, tier: Tier, at: number) {
    const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key]
    const over = { ArrowUp: 1, ArrowDown: -1 }[event.key]
    if (by === undefined && over === undefined) return
    const focus = (find: (chip: HTMLElement) => boolean) =>
      setTimeout(() =>
        Array.from(box.current?.querySelectorAll<HTMLElement>('.mp-chip') ?? [])
          .find(find)
          ?.focus(),
      )
    const itself = (chip: HTMLElement) => chip.dataset.model === `${one.provider_id} ${one.model}`
    if (!event.altKey) {
      if (by === undefined) return
      event.preventDefault()
      event.currentTarget.parentElement?.parentElement?.querySelectorAll<HTMLElement>('.mp-chip')[at + by]?.focus()
      return
    }
    event.preventDefault()
    if (by !== undefined && tiers[tier][at + by]) onPlace(one, tier, at + by)
    const next = over !== undefined && TIERS[TIERS.indexOf(tier) + over]
    if (next) onPlace(one, next, tiers[next].length)
    focus(itself)
  }

  return (
    <details ref={box} className="mp-reserve">
      <summary>
        If a model cannot run: who is next <small>The spare order. It hands out no jobs.</small>
      </summary>
      <p className="muted">
        Used when no model was named for a job, or the one named cannot run. Drag a model to change its place or its
        list, or move it with Alt and an arrow key.{' '}
        <Hint doc={GUIDE.tiers}>
          Each list is tried in this order, and a model agents may not use is passed over. A sub-agent runs on the first
          provider that offers its role’s tier, in this order - the chat’s own provider is not preferred, and is used
          only where no model has the tier; one whose provider fails before its first word (queued too long, down) is
          moved once to the list’s next: no card asks you, and whoever opened it is told.
        </Hint>
      </p>
      {[...TIERS].reverse().map(tier => {
        const list = tiers[tier]
        const said = comesTo(tiers, tier, { why, past })
        const gap = (at: number) =>
          dragged && spot?.tier === tier && spot.at === at && <li className="mp-drop" aria-hidden="true" />
        return (
          <section
            key={tier}
            className="mp-shelf"
            aria-label={TIER_NAMES[tier]}
            onDragOver={event => {
              if (!dragged) return
              event.preventDefault()
              const at = placeOf(event)
              setSpot(was => (was?.tier === tier && was.at === at ? was : { tier, at }))
            }}
            onDrop={event => drop(event, tier)}
          >
            <h3>
              <span className={`tier-mark tier-${tier}`} aria-hidden="true" />
              {TIER_NAMES[tier]}
            </h3>
            <div>
              <ol>
                {list.map((one, at) => {
                  const off = why(one)
                  const name = modelName(one.model)
                  return [
                    gap(at),
                    <li key={`${one.provider_id} ${one.model}`}>
                      <button
                        type="button"
                        className={`mp-chip${off ? ' mp-chip-off' : ''}`}
                        data-model={`${one.provider_id} ${one.model}`}
                        title={one.model}
                        draggable
                        onDragStart={event => {
                          event.dataTransfer?.setData('text/plain', one.model)
                          setDragged(one)
                        }}
                        onDragEnd={() => {
                          setDragged(null)
                          setSpot(null)
                        }}
                        onKeyDown={event => onKey(event, one, tier, at)}
                        onClick={() => onOpen(one)}
                      >
                        {at + 1}. {name} <small>{[one.provider_name, off].filter(Boolean).join(' · ')}</small>
                      </button>
                    </li>,
                  ]
                })}
                {gap(list.length)}
                {!list.length && <li className="muted">Empty: the chat’s own model runs.</li>}
              </ol>
              {said && <p className="muted">{said}</p>}
            </div>
          </section>
        )
      })}
      {none && <p className="muted">No model has a tier yet. Fill the tiers from the catalogue.</p>}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <div className="mp-reserve-foot">
        {loose.length > 0 && (
          <span className="muted">
            In no list:{' '}
            {loose.map(({ name, open }, at) => (
              <span key={at}>
                {at > 0 && ', '}
                <button type="button" className="link-btn" onClick={open}>
                  {name}
                </button>
              </span>
            ))}
          </span>
        )}
        {children}
      </div>
    </details>
  )
}
