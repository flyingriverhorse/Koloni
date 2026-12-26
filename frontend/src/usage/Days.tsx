import { type KeyboardEvent, useState } from 'react'
import type { Usage } from '../api/types'
import { DAYS } from './period'
import { type By, dayWords, valueOf } from './usageText'
import type { Open, View } from './view'

type Day = Usage['by_day'][number]

/** A day as the server names it: YYYY-MM-DD by this machine's clock. */
const keyOf = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const named = (d: Date) => d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })

/**
 * The last 30 days in one strip, a bar a day: the tokens the models reported, or the money. Those of the chosen period are in
 * honey, the others pale. Each is a button to its own reading; the strip is one stop of the Tab key, the arrows move along
 * it. A day that ran with nothing known has a dashed stub, not a zero.
 */
export function Days({
  read,
  since,
  by,
  plansOnly,
  view,
  onOpen,
}: {
  /** The days, and the moment they were asked as of: not a clock read as the page draws. */
  read: { rows: Day[]; at: Date }
  /** The chosen period's first moment; null for all of it. */
  since: string | null
  by: By
  /** Whether what has no cost in these days is a plan's work. */
  plansOnly: boolean
  view: View
  onOpen: Open
}) {
  const { rows, at: now } = read
  const [stop, setStop] = useState(DAYS - 1)
  const days = Array.from({ length: DAYS }, (_, at) => {
    const date = new Date(now.getFullYear(), now.getMonth(), now.getDate() - (DAYS - 1) + at)
    const row = rows.find(one => one.day === keyOf(date))
    return {
      id: keyOf(date),
      row,
      // (Work on plans alone costs no money: that is known, and not a stub.)
      value: row ? (valueOf(row, by) ?? (by === 'money' && plansOnly ? 0 : null)) : 0,
      said: `${named(date)}: ${dayWords(row, by, plansOnly)}`,
      name: named(date),
      // (Only a day wholly in it: "7 days" are the last seven, not a part of an eighth.)
      inPeriod: since === null || date >= new Date(since),
    }
  })
  const most = Math.max(0, ...days.map(day => day.value ?? 0))
  const top = most > 0 && days.find(day => day.value === most)
  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const to = ({ ArrowRight: stop + 1, ArrowLeft: stop - 1, Home: 0, End: DAYS - 1 } as Record<string, number>)[
      event.key
    ]
    if (to === undefined) return
    event.preventDefault()
    ;(event.currentTarget.children[to] as HTMLElement | undefined)?.focus()
  }
  return (
    <>
      <div className="usage-strip" role="group" aria-label="Each day" onKeyDown={onKeyDown}>
        {days.map(({ id, value, said, inPeriod }, at) => (
          <button
            key={id}
            type="button"
            className={inPeriod ? 'usage-in' : undefined}
            tabIndex={at === stop ? 0 : -1}
            aria-pressed={view.of === 'day' && view.id === id}
            aria-label={said}
            title={said}
            onFocus={() => setStop(at)}
            onClick={event => onOpen({ of: 'day', id }, event.currentTarget)}
          >
            {value === null ? (
              <i className="usage-strip-unknown" />
            ) : (
              value > 0 && <i style={{ height: `${Math.max((value / most) * 100, 4)}%` }} />
            )}
          </button>
        ))}
      </div>
      <p className="usage-axis">
        <span>{days[0].name}</span>
        {rows.length === 0 && <span>Nothing ran in these 30 days</span>}
        {top && <span>Most on {top.said}</span>}
        <span>Today</span>
      </p>
    </>
  )
}
