import type { CSSProperties } from 'react'
import type { Budget, Limits, Provider } from '../api/types'
import { cents } from '../shell/tokens'
import { apiLine, limitName, limitWord, onCredits, readAgo, balance, refills, stepsDown } from './limitsText'
import { Jar, JarColours, type JarProps } from './Jar'
import type { Plan } from './plans'
import { atMost, budgetLeft, capital, type Open, overBy, same, toGo, type View } from './view'

/** A plan or the budget on the shelf: its jars, and what is said under them. */
interface Item {
  view: View
  name: string
  jars: JarProps[]
  /** What each jar says, for a screen reader: they are pictures. */
  said: string
  /** The lines under its name; `hot`: in the warning colour, which its words say too. */
  lines: { text: string; hot?: boolean }[]
}

/** What a plan's credits add under its jars: what it runs on once a limit is used up, else how many it has beside it. */
function creditsLine(limits: Limits): string | null {
  const on = onCredits(limits)
  if (on) return capital(on)
  if (limits.credits?.unlimited) return 'Unlimited credits beside it'
  const left = limits.credits?.balance
  return left && Number(left) !== 0 ? `${balance(left)} credits beside it` : null
}

function planLines({ told, levels, dark, unread, near, past }: Plan, at: number): Item['lines'] {
  if (told === undefined) return [{ text: 'Reading…' }]
  const main = levels[0]
  const credits = typeof told === 'object' && creditsLine(told)
  const failed = typeof told === 'object' && told.failed
  const spent = levels.filter(level => level.left === 0)
  return [
    ...(failed
      ? [{ text: `Not read just now${told.read_at ? `, last ${readAgo(told.read_at)}` : ''}`, hot: true }]
      : []),
    ...(dark ? [{ text: `${dark}, so no level`, hot: unread }] : []),
    ...spent.map(({ w }) => ({
      text: `${limitName(w)} used up${w.resets_at ? `, refills ${refills(w.resets_at, at)}` : ''}`,
      hot: true,
    })),
    ...(near ? [{ text: 'Near its limit', hot: true }] : []),
    ...(past ? [{ text: 'Picks go one tier lower', hot: true }] : []),
    ...(main?.left && main.w.resets_at
      ? [{ text: `${limitWord(main.w)}: refills ${refills(main.w.resets_at, at)}` }]
      : []),
    ...(credits ? [{ text: credits }] : []),
  ]
}

function planItem(plan: Plan, at: number): Item {
  const { provider, levels, step } = plan
  return {
    view: { of: 'plan', id: provider.id },
    name: provider.name,
    jars: levels.length
      ? levels.map(({ w, left }, nth) => ({
          large: nth === 0,
          left,
          big: left === null ? '–' : `${left}%`,
          word: limitWord(w),
          mark: step !== null && left !== null && stepsDown(w) ? 100 - step : null,
        }))
      : [{ large: true, left: null, big: '–', word: 'Plan' }],
    said: levels.map(({ w, left }) => `${limitName(w)}: ${left === null ? 'not known' : `${left}% left`}`).join(', '),
    lines: planLines(plan, at),
  }
}

/** A month with a budget: the money left. A spend known only in part is the least it was: what is left is the most. */
function monthItem(budget: Budget, { left, of, whole, currency }: NonNullable<ReturnType<typeof budgetLeft>>): Item {
  const most = budget.at_least && left > 0
  const said = atMost(cents(Math.max(left, 0)), most)
  const over = left < 0 ? `Over${overBy(budget, left)}` : 'All of it is spent'
  return {
    view: { of: 'budget' },
    name: 'Monthly budget',
    jars: [
      {
        large: true,
        left: Math.max(0, (left / of) * 100),
        big: left <= 0 ? '0' : `${most ? '≤ ' : ''}${left < 1000 ? said : Math.floor(left).toLocaleString('en-US')}`,
        word: `${currency.slice(0, 5)} left`,
      },
    ],
    said: `${most ? 'at most ' : ''}${said} of ${whole} left`,
    lines: budget.over
      ? [{ text: over, hot: true }, { text: 'New work asks you first' }]
      : [...(budget.warn ? [{ text: 'Near its limit', hot: true }] : []), { text: `of ${whole}, ${toGo()}` }],
  }
}

/** The month's budget; the way to set one, where work has a price and none is set; null: neither. */
function budgetItem(budget: Budget | null | undefined): Item | null {
  const month = budgetLeft(budget)
  if (month) return monthItem(budget!, month)
  if (budget?.budget !== null || !budget.currencies?.length) return null
  return {
    view: { of: 'budget' },
    name: 'No monthly budget',
    jars: [{ large: true, left: null, big: '+', word: 'Set one' }],
    said: 'set one',
    lines: [{ text: 'With one, new work asks you once the jar is empty' }],
  }
}

/**
 * What is left, on a shelf: a jar of honey for each plan's limits and for the month's budget. The honey is what is left; a
 * limit that is not known now has none, and says so. Each is a button to its own reading. Under them, a line for each API
 * that says its limits. Without a plan, a budget or such an API there is no shelf.
 */
export function Shelf({
  plans,
  apis,
  budget,
  at,
  view,
  checking,
  onCheck,
  onOpen,
  onModels,
}: {
  plans: Plan[]
  apis: { provider: Provider; said: Limits | string }[]
  /** KOLONİ's, with All projects alone: a project's spend never reads as its share of it (0.1.11). */
  budget?: Budget | null
  /** When the plans were read. */
  at: number
  view: View
  checking: boolean
  onCheck?: () => void
  onOpen: Open
  onModels?: (providerId: string) => void
}) {
  const money = budgetItem(budget)
  const items = [...plans.map(plan => planItem(plan, at)), ...(money ? [money] : [])]
  if (items.length + apis.length === 0) return null
  return (
    <section className="usage-shelf" aria-label="What is left">
      <div className="usage-shelf-head">
        <h3>What is left</h3>
        {plans.length > 0 && <span className="muted">Your plans, as the CLIs last said</span>}
        {plans.length + apis.length > 0 && onCheck && (
          <button type="button" className="usage-open" disabled={checking} onClick={onCheck}>
            {checking ? 'Checking…' : 'Check now'}
          </button>
        )}
      </div>
      {items.length > 0 && (
        <div className="usage-jars">
          <JarColours />
          {items.map(item => (
            <button
              key={item.view.id ?? item.view.of}
              type="button"
              className="usage-jar"
              aria-pressed={same(view, item.view)}
              aria-label={[item.name, item.said, ...item.lines.map(line => line.text)].filter(Boolean).join('. ')}
              onClick={event => onOpen(item.view, event.currentTarget)}
            >
              <span className="usage-stand" style={{ '--full': (item.jars[0].left ?? 0) / 100 } as CSSProperties}>
                {item.jars.map((jar, nth) => (
                  <Jar key={nth} {...jar} />
                ))}
              </span>
              <span className="usage-jar-words">
                <b>{item.name}</b>
                {item.lines.map((line, nth) => (
                  <span key={nth} className={line.hot ? 'usage-hot' : undefined}>
                    {line.text}
                  </span>
                ))}
              </span>
            </button>
          ))}
        </div>
      )}
      {apis.length > 0 && (
        <ul className="usage-apis" aria-label="What the APIs say">
          {apis.map(({ provider, said }) => (
            <li key={provider.id}>
              <b>{provider.name}</b>{' '}
              {typeof said === 'string'
                ? `could not be read: ${said}`
                : [apiLine(said), said.read_at && readAgo(said.read_at)].filter(Boolean).join(', ')}
              {onModels && (
                <>
                  {' · '}
                  <button
                    type="button"
                    className="usage-open"
                    aria-label={`Set the limit of ${provider.name} in Models`}
                    onClick={() => onModels(provider.id)}
                  >
                    Set its limit in Models
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
