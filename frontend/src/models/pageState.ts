import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { errorText } from '../api/client'
import {
  TIERS,
  type Availability,
  type CatalogueUpdate,
  type Limits,
  type ModelsKnown,
  type Provider,
  type Tier,
  type Tiers,
  type Usage,
} from '../api/types'
import { since } from '../usage/period'
import { paidOf } from './cards'
import type { ModelChange, Props } from './ModelsPage'
import type { Model } from './modelText'
import { type Listed, sameModel } from './ReserveOrder'

type Change = Omit<ModelChange, 'name'>
const keyOf = (providerId: string, name: string) => `${providerId} ${name}`

/** A word on a model that could not be saved, and why: it stays in its box, there again when the model is opened again. */
export interface Unkept {
  note: string
  why: string
}

/**
 * One model changed by itself: shown at once, on its cell alone, and what was asked is let go once the list read back has
 * it - or once it failed, with why.
 */
export function useModelChanges(providers: Provider[], onModel: Props['onModel']) {
  const [asked, setAsked] = useState<Record<string, Change>>({})
  const [failed, setFailed] = useState<{ provider: string; name: string; text: string } | null>(null)
  const [unkept, setUnkept] = useState<Record<string, Unkept>>({})
  const going = useRef<Record<string, number>>({})
  const shown = useMemo(
    () =>
      providers.map(p => {
        const models = p.models.map(
          m => ({ ...m, agents: p.for_agents && m.agents, ...asked[keyOf(p.id, m.name)] }) as Model,
        )
        return { ...p, models, for_agents: models.length ? models.some(m => m.agents) : p.for_agents }
      }),
    [providers, asked],
  )
  const change = useCallback(
    async (provider: string, name: string, what: Change) => {
      if (!onModel) return
      const key = keyOf(provider, name)
      setFailed(null)
      // (Your switch: KOLONİ's why for its own off goes with it.)
      const seen = 'enabled' in what ? { ...what, off_why: null } : what
      setAsked(was => ({ ...was, [key]: { ...was[key], ...seen } }))
      going.current[key] = (going.current[key] ?? 0) + 1
      try {
        await onModel(provider, { name, ...what })
        if ('note' in what) setUnkept(({ [key]: _kept, ...rest }) => rest)
      } catch (err) {
        const why = errorText(err)
        setFailed({ provider, name, text: why })
        if ('note' in what) setUnkept(was => ({ ...was, [key]: { note: what.note ?? '', why } }))
        throw err
      } finally {
        going.current[key] -= 1
        if (!going.current[key]) setAsked(({ [key]: _done, ...rest }) => rest)
      }
    },
    [onModel],
  )
  const unkeptOf = (provider: string, name: string): Unkept | undefined => unkept[keyOf(provider, name)]
  return { shown, failed, change, unkeptOf }
}

/** What a provider's reading is of: how it is reached, and the models asked about. A tier or a note is not in it. */
const stampOf = (p: Provider, keys: Record<string, number>) =>
  JSON.stringify([p.base_url, p.executable, p.options, p.has_key, keys[p.id] ?? 0, p.models.map(m => m.name)])

/**
 * What is known of each provider. In full (a CLI's sign-in, the provider's own list; no model is run) for the one opened,
 * on Check and for a server on this machine; the others from what asks nobody, or their last full reading.
 */
export function useAvailability(
  providers: Provider[],
  opened: string | null,
  { onAvailability, onProviders }: Pick<Props, 'onAvailability' | 'onProviders'>,
) {
  // How often a key was saved here: it is in no provider's row.
  const [keys, setKeys] = useState<Record<string, number>>({})
  const [full, setFull] = useState<Record<string, { told: Availability | null; stamp: string }>>({})
  const [free, setFree] = useState<Record<string, Availability | null>>({})
  const [reads, setReads] = useState(0)
  // Only the newest reading of a provider counts, whichever answers last.
  const begun = useRef<Record<string, number>>({})
  const read = useRef<Record<string, string>>({})
  const check = useCallback(
    async (id: string, stamp: string, again = false): Promise<Availability | null> => {
      if (!onAvailability) return null
      const mine = (begun.current[id] = (begun.current[id] ?? 0) + 1)
      const keep = (told: Availability | null) => {
        if (begun.current[id] !== mine) return false
        setFull(was => ({ ...was, [id]: { told, stamp } }))
        setReads(n => n + 1)
        return true
      }
      try {
        const told = await (again ? onAvailability(id, false, true) : onAvailability(id))
        keep(told)
        // (Its list read again lets a model that was refused be tried again: its row as kept now.)
        if (again) onProviders?.().catch(() => {})
        return told
      } catch (err) {
        if (keep(null)) throw err
        return null
      }
    },
    [onAvailability, onProviders],
  )
  useEffect(() => {
    for (const p of providers) {
      const stamp = stampOf(p, keys)
      const whole = p.id === opened || paidOf(p) === 'this machine'
      const wanted = `${whole ? 'full' : 'free'} ${stamp}`
      // (Read in full, it is not read again for less.)
      if (read.current[p.id] === wanted || read.current[p.id] === `full ${stamp}`) continue
      read.current[p.id] = wanted
      if (whole)
        check(p.id, stamp).catch(() => {}) // said as "not known" on its frame
      else
        onAvailability?.(p.id, true)
          .catch(() => null)
          .then(told => {
            // (Opened or checked meanwhile: that reading is the fuller one.)
            if (read.current[p.id] !== wanted) return
            setFree(was => ({ ...was, [p.id]: told }))
            setFull(({ [p.id]: _old, ...rest }) => rest)
          })
    }
  }, [providers, opened, keys, onAvailability, check])
  // The providers as kept, read again as the page opens - nothing is asked of any account; a failure leaves what was known.
  useEffect(() => void onProviders?.().catch(() => {}), [onProviders])
  return {
    /** How many full readings came: a CLI's own list may have come with one. */
    reads,
    availOf: (id: string) => (full[id] ? full[id].told : free[id]),
    fullOf: (id: string): Availability | null | undefined => full[id]?.told,
    staleOf: (p: Provider) => full[p.id]?.stamp !== stampOf(p, keys),
    check: (p: Provider, again = false) => {
      const stamp = stampOf(p, keys)
      read.current[p.id] = `full ${stamp}`
      return check(p.id, stamp, again)
    },
    keySaved: (id: string) => setKeys(was => ({ ...was, [id]: (was[id] ?? 0) + 1 })),
  }
}

/** What each CLI last said of its plan, and when a plan key's quota was last seen used up: read as it is, and
 *  again `every` so often: one read in the background lands by itself. `readNow`: read afresh, only on the user's own click. */
export function useLimits(providers: Provider[], onLimits: Props['onLimits'], every: Props['every']) {
  const [limits, setLimits] = useState<Record<string, Limits | null>>({})
  const clis = providers
    .filter(p => paidOf(p) === 'subscription' || (paidOf(p) === 'API key' && p.plan))
    .map(p => p.id)
    .join(' ')
  useEffect(() => {
    let live = true
    const ask = () => {
      for (const id of clis.split(' ').filter(Boolean))
        onLimits?.(id, false).then(
          told => live && setLimits(was => ({ ...was, [id]: told })),
          () => live && setLimits(was => ({ ...was, [id]: null })),
        )
    }
    ask()
    const timer = every && setInterval(() => document.hidden || ask(), every)
    return () => {
      live = false
      clearInterval(timer)
    }
  }, [clis, onLimits, every])
  const readNow = async (id: string) => {
    try {
      const told = await onLimits!(id, true, true)
      setLimits(was => ({ ...was, [id]: told }))
    } catch (err) {
      // The last reading stays, with why this one failed beside it.
      setLimits(was => ({ ...was, [id]: { ...(was[id] ?? { windows: [] }), failed: errorText(err) } }))
    }
  }
  return { limits, readNow }
}

/** Each frame's own: one ending leaves another's going, and a second click on one going starts nothing (Claude Code's
 *  would be a second paid request). */
export function useBusy() {
  const running = useRef(new Set<string>())
  const [busy, setBusy] = useState<ReadonlySet<string>>(new Set())
  async function busyWith(id: string, work: () => Promise<unknown>) {
    if (running.current.has(id)) return
    running.current.add(id)
    setBusy(new Set(running.current))
    try {
      await work()
    } finally {
      running.current.delete(id)
      setBusy(new Set(running.current))
    }
  }
  return { busy, busyWith }
}

/** What the record says was used today (an API key's spend) and in the last 30 days (a model's use). */
export function useUse(onUsage: Props['onUsage']) {
  const [today, setToday] = useState<Usage['by_model'] | null>()
  const [month, setMonth] = useState<Usage['by_model'] | null>()
  useEffect(() => {
    if (!onUsage) return
    let live = true
    onUsage(since('today')!).then(
      told => live && setToday(told.by_model),
      () => live && setToday(null),
    )
    onUsage(since('30')!).then(
      told => live && setMonth(told.by_model),
      () => live && setMonth(null),
    )
    return () => {
      live = false
    }
  }, [onUsage])
  return { today, month }
}

/** The lists with a model put at a place of one: out of where it stood. */
function placed(tiers: Tiers, one: Listed, tier: Tier, at: number): Tiers {
  const next = Object.fromEntries(TIERS.map(t => [t, tiers[t].filter(other => !sameModel(other, one))])) as Tiers
  next[tier].splice(at, 0, one)
  return next
}

/** The spare order: each tier's models as they are tried, read again whenever a provider changes and after an order was
 *  refused; or why it could not be read. */
export function useTierOrder(
  providers: Provider[],
  { onTiers, onSaveTiers }: Pick<Props, 'onTiers' | 'onSaveTiers'>,
  onTier: (one: Listed, tier: Tier) => Promise<void>,
) {
  const [tiers, setTiers] = useState<Tiers | string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reread, setReread] = useState(0)
  const moving = useRef(0)
  const stamps = providers.map(p => `${p.id}:${p.updated_at}`).join(' ')
  useEffect(() => {
    if (!onTiers) return
    let live = true
    // (Not over an order being saved: its own answer is the newer.)
    const keep = (told: Tiers | string) => live && !moving.current && setTiers(told)
    onTiers().then(keep, err => keep(errorText(err)))
    return () => {
      live = false
    }
  }, [stamps, onTiers, reread])
  /** Puts a model at a place of a list; in another list its tier is changed first, as the order must hold each tier's
   *  models and no other. */
  async function place(one: Listed, tier: Tier, at: number) {
    if (!tiers || typeof tiers === 'string' || !onSaveTiers) return
    const was = tiers
    const next = placed(tiers, one, tier, at)
    setTiers(next)
    setError(null)
    moving.current += 1
    try {
      if (!was[tier].some(other => sameModel(other, one))) await onTier(one, tier)
      const kept = await onSaveTiers(next)
      if (moving.current === 1) setTiers(kept)
    } catch (err) {
      setTiers(was)
      setError(errorText(err))
      setReread(n => n + 1)
    } finally {
      moving.current -= 1
    }
  }
  return { tiers, error, place }
}

/** What every cell shows with nobody asked; read again where a provider or its own list changed. Null until then. */
export function useKnown(onKnown: Props['onKnown'], of: string): ModelsKnown | null {
  const [known, setKnown] = useState<ModelsKnown | null>(null)
  useEffect(() => {
    let live = true
    onKnown?.().then(
      told => live && setKnown(told),
      () => {}, // (what was known stays; an unknown window says so)
    )
    return () => {
      live = false
    }
  }, [onKnown, of])
  return known
}

/** The catalogue read, as the app says it, and as the last "Update catalogue" kept it; or why that failed. */
export function useCatalogue({
  onCatalogue,
  onUpdateCatalogue,
  onKeepFresh,
}: Pick<Props, 'onCatalogue' | 'onUpdateCatalogue' | 'onKeepFresh'>) {
  const [catalogue, setCatalogue] = useState<CatalogueUpdate | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const [updating, setUpdating] = useState(false)
  useEffect(() => {
    let live = true
    onCatalogue?.().then(
      told => live && setCatalogue(told),
      () => {},
    )
    return () => {
      live = false
    }
  }, [onCatalogue])
  const ask = async (work: () => Promise<CatalogueUpdate>) => {
    setFailed(null)
    try {
      setCatalogue(await work())
    } catch (err) {
      setFailed(errorText(err))
    }
  }
  return {
    catalogue,
    failed,
    updating,
    update: async () => {
      if (!onUpdateCatalogue) return
      setUpdating(true)
      await ask(onUpdateCatalogue)
      setUpdating(false)
    },
    keepFresh: (on: boolean) => onKeepFresh && ask(() => onKeepFresh(on)),
  }
}
