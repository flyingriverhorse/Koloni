import { Fragment, type ReactNode } from 'react'
import type { Budget, CataloguePrice, Limits, Price, Provider } from '../api/types'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { modelName } from '../shell/modelName'
import { cents } from '../shell/tokens'
import { Bar } from './Bar'
import { inNearest, several, SEVERAL } from './budgetText'
import { money } from './cost'
import { RowFacts } from './Facts'
import {
  amount,
  asOf,
  balance,
  darkWords,
  limitName,
  NEAR_AT,
  NO_LIMITS,
  NONE_ON_PLAN,
  SAYS_NOTHING,
  onCredits,
  readAgo,
  refills,
  stepsDown,
} from './limitsText'
import { onServer, type Plan, type Window } from './plans'
import { PriceForm } from './PriceForm'
import { agentsAnd, short, tokensOf } from './usageText'
import { atMost, budgetLeft, capital, type Open, overBy, toGo } from './view'
import type { Spent } from './Where'

/** The top of a reading: what it is of, and a line under it. */
export function Title({ children, under }: { children: ReactNode; under?: ReactNode }) {
  return (
    <>
      <h3 className="usage-big">{children}</h3>
      {under && <p className="usage-under-title">{under}</p>}
    </>
  )
}

/** What is said under a limit's bar. */
const limitNotes = (w: Window, left: number | null, at: number) =>
  [
    left === null ? `${darkWords(w)}.` : left === 0 ? 'Used up.' : w.used_percent! >= NEAR_AT && 'Near its limit.',
    typeof w.remaining === 'number' &&
      typeof w.limit === 'number' &&
      `${amount(w.remaining)} of ${amount(w.limit)} left.`,
    w.resets_at && !w.stale && `Refills ${refills(w.resets_at, at)}.`,
    // (one the last reading did not name: when it was read itself, B-74)
    w.read_at && `Its own reading: ${readAgo(w.read_at)}.`,
  ]
    .filter(Boolean)
    .join(' ')

/** One limit of a plan: how much is left as a bar, with the line where its picks go a tier lower, and when it is full again. */
function LimitBar({ plan, level: { w, left }, at }: { plan: Plan; level: Plan['levels'][number]; at: number }) {
  const mark = plan.step !== null && stepsDown(w) ? 100 - plan.step : null
  return (
    <div className="usage-limit">
      <p>
        <span>{limitName(w)}</span> <b>{left === null ? 'Not known' : `${left}% left`}</b>
      </p>
      {left !== null && (
        <Bar
          label={`${plan.provider.name}: ${limitName(w)} left`}
          value={left}
          mark={mark}
          hot={w.used_percent! >= NEAR_AT || (mark !== null && w.used_percent! >= plan.step!)}
        />
      )}
      <small>{limitNotes(w, left, at)}</small>
    </div>
  )
}

/** What llm/limits.py says of a plan nobody asked for yet. */
const NOT_READ = 'not read yet'

/** When a plan was read and from where; and why it could not be just now, the last good reading kept. */
function readWords(limits: Limits): string {
  if (limits.unknown === NOT_READ) return 'Not read yet. Check now asks it.'
  if (limits.unknown === NO_LIMITS) return NO_LIMITS
  if (limits.unknown) return `Not known: ${limits.unknown}`
  const last = limits.read_at
    ? `${readAgo(limits.read_at)} (${asOf(limits.read_at)})${limits.source ? `, from ${limits.source}` : ''}`
    : 'when it was read is not known'
  if (limits.failed === NO_LIMITS) return `${NO_LIMITS}. Last ${last}`
  if (limits.failed) return `Could not be read just now: ${limits.failed}. Last ${last}`
  return capital(last)
}

/** The credits an account has beside its plan: what they are for, or that it runs on them now. */
function creditsWords(limits: Limits): string | null {
  const on = onCredits(limits)
  if (on) return `It runs ${on}. A limit is used up, and what runs now spends them.`
  if (limits.credits?.unlimited) return 'Its credits are unlimited.'
  return limits.credits?.balance ? `Credits: ${balance(limits.credits.balance)}.` : null
}

/** What a plan's limits mean: those it has none of, its credits, its line, and what else reads a Claude Code that did not say. */
function PlanNotes({ plan: { provider, told, step, past } }: { plan: Plan }) {
  const limits = typeof told === 'object' ? told : null
  const credits = limits && creditsWords(limits)
  const why = limits?.failed || limits?.unknown
  const unsaid = why && ![NOT_READ, NO_LIMITS, SAYS_NOTHING].includes(why)
  return (
    <>
      {limits?.windows
        .filter(w => w.limit === 0)
        .map(w => (
          <p key={w.name} className="usage-note">
            {limitName(w)}: {NONE_ON_PLAN}.
          </p>
        ))}
      {credits && <p className="usage-note">{credits}</p>}
      {step !== null && (
        <p className="usage-note">
          {past
            ? `Under ${100 - step}% left: a model picked by tier on this plan is one tier lower now.`
            : `Under ${100 - step}% left, at the line, a model picked by tier on this plan is one tier lower.`}
        </p>
      )}
      {provider.kind === 'claude_cli' && unsaid && (
        <p className="usage-note">
          Read now on its Models card can still read it: a Claude Code that does not answer takes one short request on
          your plan.
        </p>
      )}
    </>
  )
}

/** What a reading says while the period's usage is not there: not that nothing ran. */
export const NOT_KNOWN = 'What ran in this period could not be read.'

/** A plan: each of its limits, when it was read, what its limits mean, and the models that used it in the period. */
export function PlanReading({
  plan,
  at,
  rows,
  everywhere,
  when,
  checking,
  onCheck,
  onModels,
  onOpen,
}: {
  /** None once its provider was taken away. */
  plan?: Plan
  at: number
  /** The models that ran on it in the period, the most first. */
  rows: Spent[]
  /** Whether `rows` are of every project: said, for its jars are the whole account's. */
  everywhere: boolean
  when: string
  checking: boolean
  onCheck?: () => void
  onModels?: (providerId: string) => void
  onOpen: Open
}) {
  if (!plan) return null
  const { provider, told, levels } = plan
  const limits = typeof told === 'object' ? told : null
  const words = limits ? readWords(limits) : told === undefined ? 'Reading…' : `Could not be read: ${told}`
  return (
    <>
      <Title under={[limits?.plan && `Plan: ${limits.plan}`, words].filter(Boolean).join('. ')}>{provider.name}</Title>
      {levels.map((level, nth) => (
        <LimitBar key={nth} plan={plan} level={level} at={at} />
      ))}
      <PlanNotes plan={plan} />
      <div className="usage-acts">
        {onCheck && (
          <button type="button" className="btn btn-primary btn-small" disabled={checking} onClick={onCheck}>
            {checking ? 'Checking…' : 'Check now'}
          </button>
        )}
        {onModels && (
          <button type="button" className="btn btn-small" onClick={() => onModels(provider.id)}>
            Set its limit in Models
          </button>
        )}
      </div>
      {rows.length > 0 && (
        <>
          <h4>
            What used it {everywhere ? 'in KOLONİ' : 'in this project'}, {when}
          </h4>
          <Small
            rows={rows.map(row => ({
              key: row.view.id!,
              name: row.text,
              said: tokensOf(row.numbers) === null ? 'not reported' : `${short(tokensOf(row.numbers)!)} tokens`,
              open: from => onOpen(row.view, from),
            }))}
          />
        </>
      )}
    </>
  )
}

/** Names that open a reading of their own, a word on each at its end. */
function Small({ rows }: { rows: { key: string; name: string; said: string; open: (from: HTMLElement) => void }[] }) {
  return (
    <ul className="usage-small">
      {rows.map(({ key, name, said, open }) => (
        <li key={key}>
          <button type="button" onClick={event => open(event.currentTarget)}>
            <span className="mono">{name}</span> <span className="muted">{said}</span>
          </button>
        </li>
      ))}
    </ul>
  )
}

/** This calendar month against KOLONİ's budget - of the currency nearest it, where prices are in several (each is held on
 *  its own); messages with no price said apart. Without a budget: what one does, and where it is set. */
export function BudgetReading({ budget, onSettings }: { budget: Budget; onSettings?: () => void }) {
  const month = budgetLeft(budget)
  return (
    <>
      {month ? (
        <MonthReading budget={budget} month={month} />
      ) : (
        <Title under="Once it is spent, new work asks you before it starts.">No monthly budget is set</Title>
      )}
      {onSettings && (
        <div className="usage-acts">
          <button type="button" className="btn btn-primary btn-small" onClick={onSettings}>
            {month ? 'Change in Settings' : 'Set one in Settings'}
          </button>
        </div>
      )}
    </>
  )
}

function MonthReading({ budget, month }: { budget: Budget; month: NonNullable<ReturnType<typeof budgetLeft>> }) {
  const unpriced = budget.unpriced_runs
  const { left, of, whole, spent, currency } = month
  return (
    <>
      <Title under="All of KOLONİ, every project">
        {left < 0
          ? `Over this month’s budget${overBy(budget, left)}`
          : `${budget.at_least ? 'At most ' : ''}${atMost(cents(left), Boolean(budget.at_least))} ${currency} left this month`}
      </Title>
      <div className="usage-limit">
        <p>
          <span>
            {money({ amount: spent, currency, at_least: budget.at_least })} spent of {whole}
          </span>
        </p>
        <Bar label="Monthly budget left" value={(left / of) * 100} hot={budget.warn} />
        <small>
          {capital(toGo())}
          {budget.warn && !budget.over && '. Near its limit'}.
        </small>
      </div>
      <p className="usage-note">
        {budget.over
          ? `The budget is spent${inNearest(budget)}: a new message asks before its work starts.`
          : 'Once the jar is empty, new work waits for your word.'}{' '}
        Work on your plans counts no money.
      </p>
      {several(budget) && (
        <p className="usage-note">
          {SEVERAL}. {budget.currency}’s spend, the nearest it, is shown.
        </p>
      )}
      {unpriced > 0 && (
        <p className="usage-note">
          {unpriced === 1 ? '1 message' : `${unpriced} messages`} this month ran on a model with no price (or a CLI, or
          one that reported nothing): not counted in the spend.
        </p>
      )}
    </>
  )
}

/** The prices the page knows, and how one is written or taken away. */
export interface Prices {
  prices: Price[]
  catalogue: CataloguePrice[]
  /** Both, or neither: the page then has no prices to write. */
  onPrice?: (price: Price) => Promise<void>
  onRemovePrice?: (modelId: string) => Promise<void>
}

/** A model: its numbers in the period, and its price where it can have one - a price belongs to the model's name, whichever
 *  provider runs it. */
export function ModelReading({
  model,
  provider,
  rows,
  when,
  priced,
  prices: { prices, catalogue, onPrice, onRemovePrice },
  onOpen,
}: {
  model: string | null
  /** Its provider now, where it is known. */
  provider?: Provider
  /** Its numbers in the period: one of each provider it ran on; none where the usage could not be read. */
  rows?: Spent[]
  when: string
  /** Whether it is among the models that can have a price (`pricedModels`). */
  priced: boolean
  prices: Prices
  onOpen: Open
}) {
  const price = prices.find(p => p.model_id === model)
  const known = catalogue.find(c => c.model_id === model)
  return (
    <>
      <Title
        under={[rows?.map(row => row.sub).join(' and ') || provider?.name, capital(when)].filter(Boolean).join('. ')}
      >
        <span className="mono">{modelName(model)}</span>
      </Title>
      {!rows && <p className="usage-note">{NOT_KNOWN}</p>}
      {rows?.length === 0 && <p className="usage-note">It did not run in this period.</p>}
      {rows?.map(row => (
        <Fragment key={row.view.id}>
          {rows.length > 1 && <h4>{row.sub}</h4>}
          <RowFacts row={row} worked={agentsAnd(row.numbers.agents)} cost={row.costText} />
        </Fragment>
      ))}
      {provider?.kind.endsWith('_cli') && !onServer(provider) && (
        <div className="usage-acts">
          <button
            type="button"
            className="btn btn-small"
            onClick={event => onOpen({ of: 'plan', id: provider.id }, event.currentTarget)}
          >
            See what is left of {provider.name}
          </button>
        </div>
      )}
      {model && priced && onPrice && onRemovePrice && (
        <>
          <PriceForm
            // What is saved is what the boxes start from: a saved price is a new form.
            key={`${model}:${price?.input}:${price?.output}:${price?.currency}:${price?.cache_read}:${price?.cache_write}`}
            model={model}
            price={price}
            catalogue={known}
            onPrice={onPrice}
            onRemovePrice={onRemovePrice}
          />
          <button type="button" className="usage-open" onClick={event => onOpen({ of: 'prices' }, event.currentTarget)}>
            All prices
          </button>
        </>
      )}
    </>
  )
}

/** Every model that can have a price, with the one it has: each opens its reading, where it is changed. */
export function PricesReading({
  models,
  prices: { prices, catalogue },
  onOpen,
}: {
  models: string[]
  prices: Prices
  onOpen: Open
}) {
  const said = (model: string) => {
    const own = prices.find(p => p.model_id === model)
    const price = own ?? catalogue.find(c => c.model_id === model)
    return price ? `${price.input} / ${price.output} ${price.currency}, ${own ? 'yours' : 'models.dev’s'}` : 'no price'
  }
  return (
    <>
      <Title under="Choose a model to change its price">Prices</Title>
      {models.length === 0 ? (
        <p className="usage-note">No model has a price, ran in this period or is named by an API provider.</p>
      ) : (
        <Small
          rows={models.map(model => ({
            key: model,
            name: modelName(model),
            said: said(model),
            open: from => onOpen({ of: 'model', id: `/${model}`, model }, from),
          }))}
        />
      )}
      <p className="usage-note">
        For a million tokens sent / written, in a currency you name. A price belongs to the model’s name, whichever
        provider runs it. Where you write none, models.dev’s is used, in USD, and the cost says so. A CLI on a plan has
        no price for a token and is not listed.
      </p>
    </>
  )
}

/** How the page counts: what a "–" and a "≥" mean, where money comes from, where what is left comes from. */
export function HowReading() {
  return (
    <>
      <Title>Nothing here is estimated</Title>
      <p className="usage-note">
        Tokens are what the models reported, for work started in the period. What was not reported is “–”, and “≥” means
        a part is missing. An agent from before totals were kept has no total of what it sent.
      </p>
      <p className="usage-note">
        An agent sends the whole conversation again at every step, so “sent” is much larger than “written”. Most of it
        is read from the cache.
      </p>
      <p className="usage-note">
        What KOLONİ asks a model outside any message (the day in words, an expert’s guide, a Check that runs a CLI)
        shows as “KOLONİ itself”, in the totals and in KOLONİ’s budget.
      </p>
      <div className="usage-note">
        Money is counted only where a model has a price: yours, or else models.dev’s. Cache reads and writes are counted
        at the cache prices you gave, and not at all without them: the cost then says “≥”.{' '}
        <Hint doc={GUIDE.prices}>
          Where a provider said nothing about a cache, all that was sent is counted at the input price. Work on a plan
          has no price for a token: it says “plan” and counts no money. Copilot also counts in its own unit, AI credits.
        </Hint>
      </div>
      <div className="usage-note">
        What is left of a plan is what its CLI last said, for the account it is signed in to on this machine.{' '}
        <Hint doc={GUIDE.planMeters}>
          The page shows the last reading; each CLI is read again in the background once it is over 10 minutes old.
          “Check now” asks them all at once, without calling a model. Claude Code’s limits are also read from its own
          runs and your own Claude Code sessions. Each last reading is kept with its time, also after KOLONİ restarts.
          An API says its rate limits in each answer (kept until KOLONİ restarts); “Check now” asks DeepSeek its
          balance.
        </Hint>
      </div>
    </>
  )
}
