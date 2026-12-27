import { Fragment, type ReactNode, useEffect, useRef, useState } from 'react'
import { errorText } from '../api/client'
import type { Budget, CataloguePrice, Limits, Price, Project, Provider, Usage } from '../api/types'
import { totalCost } from './cost'
import { Days } from './Days'
import { Facts, shortly } from './Facts'
import { type Period, PERIODS, since, stripFrom, WHEN } from './period'
import { apisOf, type Plan, plansOf } from './plans'
import { Reading } from './Reading'
import type { Prices } from './Readings'
import { Shelf } from './Shelf'
import {
  type By,
  count,
  currenciesOf,
  type ModelRow,
  onCreditsSaid,
  plansSaid,
  agentsIn,
  restOnPlans,
  started,
  summarySentence,
} from './usageText'
import { useLimits } from './useLimits'
import { HOME, type Open, same, type View } from './view'
import { spentOf, Where } from './Where'

interface Props {
  /** The open chat's project; "This project" is this one. None for a plain chat: all are shown. */
  project: Project | null
  projects: Project[]
  /** Reads the usage of one project, or of all (null), from a moment on (null: all of it). Throws ApiError. */
  onLoad: (projectId: string | null, since: string | null) => Promise<Usage>
  /** Opens a conversation. */
  onOpen: (conversationId: string) => void
  /** The providers, and how the plan of one is read: with both, the plans are on the shelf. */
  providers?: Provider[]
  onLimits?: (providerId: string, afresh: boolean) => Promise<Limits>
  /** How often those readings are looked up again. */
  every?: number
  /** What the user says models cost, and how one is written or taken away: with both, the page has its prices. Each throws ApiError. */
  prices?: Price[]
  /** models.dev's price of the models in use, where the user wrote none. */
  cataloguePrices?: CataloguePrice[]
  onPrice?: (price: Price) => Promise<void>
  onRemovePrice?: (modelId: string) => Promise<void>
  /** This month's spend of all of KOLONİ against its budget: shown with "All projects" (and in a chat with no folder). */
  budget?: Budget | null
  /** Opened at "All projects", where the budget is (its pill, its note): not "This project". */
  allFirst?: boolean
  /** Where they are set: a provider's own limit on Models, the budget in Settings' Limits and money. */
  onModels?: (providerId: string) => void
  onSettings?: () => void
  /** The open project's day (tek-ev §3): shown with "This project" in the Today period. */
  today?: ReactNode
  /** The open project's decisions in the period, in a line (karar defteri): shown with "This project". */
  decisions?: (period: Period) => ReactNode
}

const THESE: ['this' | 'all', string][] = [
  ['this', 'This project'],
  ['all', 'All projects'],
]

/**
 * A column's total over the rows: "–" where no row knows it, "≥" where a row does not know it
 * or an agent of the row reported nothing or only part - with how many rows that is, said
 * apart. Never a made-up zero.
 */
function total(rows: ModelRow[], of: (row: ModelRow) => number | null): { value: ReactNode; short: string | null } {
  const known = rows.map(of).filter(n => n !== null)
  if (known.length === 0) return { value: '–', short: null }
  const part = rows.filter(row => of(row) === null || row.unknown_agents > 0).length
  return {
    value: shortly(
      known.reduce((a, b) => a + b, 0),
      part > 0,
    ),
    short: part ? `${part} of ${rows.length} models not fully known` : null,
  }
}

/**
 * The period's numbers, with a line or two under each. Tokens and cost add up the rows by model; answers and agents those by
 * who started them, where each answer is counted once.
 */
function Totals({
  usage,
  prices,
  plansOnly,
  onPrices,
}: {
  usage: Usage
  prices: Price[]
  plansOnly: boolean
  onPrices?: (from: HTMLElement) => void
}) {
  const rows = usage.by_model
  const sent = total(rows, row => row.input_tokens)
  const written = total(rows, row => row.output_tokens)
  const cache = [
    [total(rows, row => row.cache_read_tokens), 'of it read again from the cache'],
    [total(rows, row => row.cache_write_tokens), 'written to the cache'],
  ] as const
  const cost = totalCost(rows, prices)
  const priced = cost !== '–'
  // (KOLONİ's own requests are no agents: said apart, as in their row of "Who started it".)
  const agents = usage.by_start.reduce((n, row) => n + (row.started_by === 'koloni' ? 0 : row.agents), 0)
  const itself = usage.by_start.find(row => row.started_by === 'koloni')
  return (
    <Facts
      facts={[
        [
          'Answers',
          count(usage.by_start.reduce((n, row) => n + row.runs, 0)),
          agentsIn(agents),
          itself && started(itself),
        ],
        [
          'Tokens sent',
          sent.value,
          ...cache.map(([sum, what]) => sum.value !== '–' && <Fragment key={what}>{[sum.value, ' ', what]}</Fragment>),
          sent.short,
        ],
        ['Tokens written', written.value, written.short],
        [
          'Cost',
          priced ? cost : plansOnly ? 'On your plans' : '–',
          // The page's one word on prices: what has none counts nothing, here and in the budget.
          <>
            {priced
              ? 'of what has a price'
              : plansOnly
                ? 'a plan has no price for a token'
                : prices.length === 0
                  ? 'no price set'
                  : 'nothing priced yet'}
            {onPrices && (
              <>
                {' · '}
                <button type="button" className="usage-open" onClick={event => onPrices(event.currentTarget)}>
                  Set prices
                </button>
              </>
            )}
          </>,
        ],
      ]}
    />
  )
}

/** A choice of one, as pressed buttons: the period, the projects. */
function Choice<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string
  options: [T, string][]
  value: T
  onChange: (value: T) => void
}) {
  return (
    <div role="group" aria-label={label} className="usage-seg">
      {options.map(([one, name]) => (
        <button key={one} type="button" aria-pressed={one === value} onClick={() => onChange(one)}>
          {name}
        </button>
      ))}
    </div>
  )
}

/** The page's head: its name, and the period and the projects it counts ("This project" only where one is open). */
function Head({
  period,
  onPeriod,
  everywhere,
  onEverywhere,
  here,
}: {
  period: Period
  onPeriod: (period: Period) => void
  everywhere: boolean
  onEverywhere: (all: boolean) => void
  here: boolean
}) {
  return (
    <div className="conv-head usage-head">
      <div>
        <h2>Usage</h2>
        <p className="muted memory-hint">What is left, what was spent, and where it went.</p>
      </div>
      <div className="usage-filters">
        <Choice<Period> label="Period" options={PERIODS} value={period} onChange={onPeriod} />
        <Choice
          label="Projects"
          options={here ? THESE : THESE.slice(1)}
          value={everywhere ? 'all' : 'this'}
          onChange={one => onEverywhere(one === 'all')}
        />
      </div>
    </div>
  )
}

type Usages = { rows: Usage; at: Date } | null

/** The strip's 30 days of a project or of all, whatever the period, and the moment they were asked as of; read again
 *  when `again` changes (a price). Null until read, or where they cannot be: the period's reading says why. */
function useDays(onLoad: Props['onLoad'], scope: string | null, again: number) {
  const [days, setDays] = useState<Usages>(null)
  useEffect(() => {
    let latest = true
    const at = new Date()
    onLoad(scope, stripFrom(at)).then(
      rows => latest && setDays({ rows, at }),
      () => latest && setDays(null),
    )
    return () => {
      latest = false
    }
  }, [onLoad, scope, again])
  return days
}

/** The period's usage, the moment it is from, and the period it is of: the page is worded by that until the next one comes. */
interface PeriodRead {
  usage: Usage
  period: Period
  since: string | null
}

function usePeriod(onLoad: Props['onLoad'], scope: string | null, period: Period, again: number) {
  const [reading, setReading] = useState<PeriodRead | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    // Only the latest reading counts: an earlier one that answers late is not shown.
    let latest = true
    const from = since(period)
    onLoad(scope, from).then(
      usage => {
        if (!latest) return
        setReading({ usage, period, since: from })
        setError(null)
      },
      err => {
        if (!latest) return
        // What was read before is of another project or period: it is not left under this one.
        setReading(null)
        setError(errorText(err))
      },
    )
    return () => {
      latest = false
    }
  }, [onLoad, scope, period, again])
  // (Until the first comes, the page is of the period chosen.)
  return { reading, error, shown: reading ?? { usage: undefined, period, since: since(period) } }
}

const folderName = (projects: Project[], id: string | null) =>
  id ? (projects.find(p => p.id === id)?.name ?? 'another project') : 'No folder'

/** What the page opens with: the period in a sentence or three, and its numbers. */
function Summary({
  reading: { usage, period },
  prices: { prices, onPrice },
  providers,
  budget,
  plans,
  onOpen,
}: {
  reading: PeriodRead
  prices: Prices
  providers: Provider[]
  budget?: Budget | null
  plans: Plan[]
  onOpen: Open
}) {
  const plansOnly = restOnPlans(usage.by_model, providers)
  const toPrices = onPrice && ((from: HTMLElement) => onOpen({ of: 'prices' }, from))
  return (
    <>
      <p className="usage-big">
        {summarySentence({
          period,
          usage,
          cost: totalCost(usage.by_model, prices),
          plansOnly,
          budget,
          credits: onCreditsSaid(plans, usage),
          plans: plansSaid(plans),
        })}
      </p>
      {/* (Today's day may count a message that failed before any agent reported: not "none ran".) */}
      {usage.by_model.length > 0 ? (
        <Totals usage={usage} prices={prices} plansOnly={plansOnly} onPrices={toPrices} />
      ) : (
        toPrices && (
          <button type="button" className="usage-open" onClick={event => toPrices(event.currentTarget)}>
            Set prices
          </button>
        )
      )}
    </>
  )
}

/** The summary, or that there is none to read: a model can be priced all the same. */
function Opening({
  reading,
  error,
  ...rest
}: Omit<Parameters<typeof Summary>[0], 'reading'> & { reading: PeriodRead | null; error: string | null }) {
  if (reading) return <Summary reading={reading} {...rest} />
  return (
    <>
      <p className="muted">{error ? 'The usage could not be read.' : 'Reading the usage…'}</p>
      {error && rest.prices.onPrice && (
        <button
          type="button"
          className="usage-open"
          onClick={event => rest.onOpen({ of: 'prices' }, event.currentTarget)}
        >
          Set prices
        </button>
      )}
    </>
  )
}

/** What the project's record adds to its usage: its day under Today, and the period's decisions. */
const OfProject = ({ period, today, decisions }: { period: Period } & Pick<Props, 'today' | 'decisions'>) => (
  <>
    {period === 'today' && today}
    {decisions?.(period)}
  </>
)

/** Tokens or money, for the days and the lists alike: money only where all of it is in one currency. */
function CountBy({ currencies, by, onBy }: { currencies: number; by: By; onBy: (by: By) => void }) {
  if (currencies > 1) return <span className="muted">by tokens: costs are in more than one currency</span>
  return currencies === 0 ? null : (
    <Choice<By>
      label="Count by"
      options={[
        ['tokens', 'Tokens'],
        ['money', 'Money'],
      ]}
      value={by}
      onChange={onBy}
    />
  )
}

/** What the reading place shows, and the focus with it: opened, the place takes it; "‹ Summary" gives it back to what
 *  opened it, where that is still on the page. */
function useView() {
  const [view, setView] = useState<View>(HOME)
  const place = useRef<HTMLElement>(null)
  const opener = useRef<HTMLElement | null>(null)
  const moved = useRef<'in' | 'back' | null>(null)
  const open: Open = (to, from) => {
    const inside = place.current?.contains(from)
    // (Pressed again, a jar, a day or a row closes its reading.)
    const closes = !inside && same(view, to)
    if (view.of === 'home' || !inside) opener.current = from
    moved.current = closes ? null : 'in'
    setView(closes ? HOME : to)
  }
  const home = () => {
    moved.current = 'back'
    setView(HOME)
  }
  useEffect(() => {
    const how = moved.current
    moved.current = null
    const box = place.current
    if (!how || !box) return
    if (how === 'back' && opener.current?.isConnected) return opener.current.focus()
    box.focus({ preventScroll: true })
    // (Where the page is one column the place is above or below what was pressed.)
    const { top } = box.getBoundingClientRect()
    if (top < 0 || top > window.innerHeight / 2) box.scrollIntoView?.({ block: 'start' })
  }, [view])
  return { view, place, open, home }
}

/** What was spent: each of 30 days, and where the period's went; both counted in tokens or in money. */
function Spending({
  usage,
  days,
  since,
  providers,
  here,
  nameOf,
  view,
  onOpen,
}: {
  usage?: Usage
  days: Usages
  /** The period's first moment. */
  since: string | null
  providers: Provider[]
  here: Project | null
  nameOf: (projectId: string | null) => string
  view: View
  onOpen: Open
}) {
  const [counted, setCounted] = useState<By>('tokens')
  // Money compares days and rows only in one currency, of the 30 days and the period alike.
  const currencies = currenciesOf([usage, days?.rows].flatMap(read => read?.by_model ?? [])).size
  const by: By = currencies === 1 ? counted : 'tokens'
  return (
    <div className="usage-rest">
      {days && (
        <section aria-label="Day by day">
          <div className="usage-line">
            <h3>Day by day</h3>
            <CountBy currencies={currencies} by={by} onBy={setCounted} />
          </div>
          <Days
            read={{ rows: days.rows.by_day, at: days.at }}
            since={since}
            by={by}
            plansOnly={restOnPlans(days.rows.by_model, providers)}
            view={view}
            onOpen={onOpen}
          />
        </section>
      )}
      {usage && (
        <Where
          usage={usage}
          spent={spentOf(usage, { by, providers, nameOf })}
          by={by}
          here={here}
          view={view}
          onOpen={onOpen}
        />
      )}
    </div>
  )
}

/**
 * What is left and what was spent: the plans and the month's budget as jars of honey, the days, where it went, and beside
 * them one reading at a time. Only what a model or a CLI reported is counted; what none reported is not known, and money is
 * counted only from prices.
 */
export function UsagePage({
  project,
  projects,
  onLoad,
  onOpen,
  providers = [],
  onLimits,
  every,
  prices = [],
  cataloguePrices = [],
  onPrice,
  onRemovePrice,
  budget,
  allFirst = false,
  onModels,
  onSettings,
  today,
  decisions,
}: Props) {
  const [all, setAll] = useState(allFirst)
  // A plain chat has no folder of its own: every one's is shown.
  const everywhere = all || !project
  const [period, setPeriod] = useState<Period>('today')
  // Counted up when a price changes: the usage is then read again, with its cost.
  const [priced, setPriced] = useState(0)
  const limits = useLimits(providers, onLimits, every)
  const { view, place, open, home } = useView()
  const scope = everywhere ? null : project.id
  // (Read first: the period's own reading is the last asked.)
  const days = useDays(onLoad, scope, priced)
  const { reading, error, shown } = usePeriod(onLoad, scope, period, priced)
  const nameOf = (projectId: string | null) => folderName(projects, projectId)
  // (KOLONİ's, 0.1.11: under This project a project's spend never reads as its share of it.)
  const ours = everywhere ? budget : null
  const plans = plansOf(providers, limits.told, limits.at)
  /** A price written or taken away: the usage is read again at it. */
  const again = () => setPriced(n => n + 1)
  const priceable: Prices = {
    prices,
    catalogue: cataloguePrices,
    ...(onPrice &&
      onRemovePrice && {
        onPrice: price => onPrice(price).then(again),
        onRemovePrice: model => onRemovePrice(model).then(again),
      }),
  }

  return (
    <div className="memory-page usage-page">
      <Head period={period} onPeriod={setPeriod} everywhere={everywhere} onEverywhere={setAll} here={!!project} />
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <div className="usage-two">
        <Shelf
          plans={plans}
          apis={apisOf(providers, limits.told)}
          budget={ours}
          at={limits.at}
          view={view}
          checking={limits.checking}
          onCheck={limits.check}
          onOpen={open}
          onModels={onModels}
        />
        <section ref={place} tabIndex={-1} className="usage-read" aria-label="Reading">
          {/* (Kept under another reading: the day's words in it were paid for.) */}
          <div hidden={view.of !== 'home'}>
            <Opening
              reading={reading}
              error={error}
              prices={priceable}
              providers={providers}
              budget={ours}
              plans={plans}
              onOpen={open}
            />
            {!everywhere && <OfProject period={period} today={today} decisions={decisions} />}
            <button type="button" className="usage-open" onClick={event => open({ of: 'how' }, event.currentTarget)}>
              How this is counted
            </button>
          </div>
          {view.of !== 'home' && (
            <>
              <button type="button" className="usage-back" onClick={home}>
                ‹ Summary
              </button>
              <Reading
                view={view}
                usage={shown.usage}
                nameOf={nameOf}
                days={days?.rows}
                when={WHEN[shown.period]}
                everywhere={everywhere}
                plans={plans}
                limits={limits}
                budget={ours}
                providers={providers}
                prices={priceable}
                onOpen={open}
                onOpenChat={onOpen}
                onModels={onModels}
                onSettings={onSettings}
              />
            </>
          )}
        </section>
        <Spending
          usage={shown.usage}
          days={days}
          since={shown.since}
          providers={providers}
          here={everywhere ? null : project}
          nameOf={nameOf}
          view={view}
          onOpen={open}
        />
      </div>
    </div>
  )
}
