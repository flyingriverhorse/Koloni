import { useEffect, useState } from 'react'
import type { Budget, Limits, Provider } from '../api/types'
import { paidOf } from '../models/cards'
import { usePanel } from '../shell/usePanel'
import { budgetWarning, leftPercent, leftSaid } from './budgetText'
import { leftNow, type Near, nearOf, nearWords, onCredits, readAgo, refills, windowWords } from './limitsText'

type Window = Limits['windows'][number]

interface Props {
  providers: Provider[]
  /** What a CLI last said of its plan; never read afresh from here. */
  onLimits: (providerId: string) => Promise<Limits>
  /** How often it is asked again. */
  every: number
  /** This month's budget, as last read: it joins the plans from 80% of it used (tek-ev §3). */
  budget?: Budget | null
  /** "Open Usage". */
  onOpen: () => void
  /** Usage at All projects, where the budget - KOLONİ's, no project's - is read. */
  onBudget?: () => void
  /** The windows near their limit in what was read (the bell says each once): told after every reading. */
  onNear?: (near: Near[]) => void
}

/** The window the bar shows: the one with the least left of those known now - a week running out is not hidden behind a
 *  quiet 5 hours (B-48, the user's decision of 25 Oct); on a tie the first the plan names. */
function shownWindow(limits: Limits, at: number): { w: Window; left: number } | null {
  return limits.windows.reduce<{ w: Window; left: number } | null>((least, w) => {
    const left = leftNow(w, limits, at)
    return left === null || (least && least.left <= left) ? least : { w, left }
  }, null)
}

/** One of the strip's meters, as its panel says it too. */
interface Meter {
  key: string
  name: string
  /** What is left, of 100; below 0 once over the budget. */
  left: number
  /** On the strip: "82%", "on credits". */
  short: string
  /** In the panel: "82% left this week". */
  words: string
  /** Under its meter in the panel: when it fills again, how old the reading is, why the last one failed. */
  notes: string
}

const hot = (meter: Meter) => meter.left <= 20

/** A small jar, filled as far as what is left. */
function Jar({ left }: { left: number }) {
  const level = 15 * (Math.max(0, Math.min(left, 100)) / 100)
  return (
    <svg className="plan-jar" viewBox="0 0 18 21" aria-hidden="true">
      <rect className="plan-jar-fill" x="2" y={19.5 - level} width="14" height={level} rx="3" />
      <rect x="2" y="4.5" width="14" height="15" rx="4" fill="none" stroke="currentColor" strokeWidth="1.7" />
      <path d="M4 2h10" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  )
}

/** The month's budget near its end, as one more of the meters; none before. */
function budgetMeter(budget: Budget | null | undefined): Meter[] {
  if (!budget?.warn) return []
  const said = leftSaid(budget)
  return [
    {
      key: 'budget',
      name: 'Budget',
      left: leftPercent(budget),
      short: said.replace(' left', ''),
      words: `${said} this month`,
      notes: `${budgetWarning(budget)}.`,
    },
  ]
}

/**
 * In the strip: how much of each subscription's window is left, as its CLI last said it, and of the month's budget once
 * it is near. A plan with no reading shows nothing; with none at all, nothing is there. One button: its panel says each
 * with when it fills again and how old the reading is, and opens Usage.
 */
export function PlanUse({ providers, onLimits, every, budget, onOpen, onBudget, onNear }: Props) {
  const { open, setOpen, close, button, panel } = usePanel()
  const clis = providers.filter(p => paidOf(p) === 'subscription')
  const ids = clis.map(p => p.id).join(' ')
  const [read, setRead] = useState<Record<string, { limits: Limits; at: number } | null>>({})
  useEffect(() => {
    let live = true
    const ask = () => {
      for (const id of ids.split(' ').filter(Boolean))
        onLimits(id).then(
          limits => live && setRead(was => ({ ...was, [id]: limits.unknown ? null : { limits, at: Date.now() } })),
          () => live && setRead(was => ({ ...was, [id]: null })),
        )
    }
    ask()
    // Asked as often as the Board: the last reading is looked up. Each CLI is asked
    // afresh by the server meanwhile, with no model called, at most once in 10 minutes.
    const timer = setInterval(() => document.hidden || ask(), every)
    return () => {
      live = false
      clearInterval(timer)
    }
  }, [ids, onLimits, every])

  useEffect(() => {
    onNear?.(
      providers.flatMap(provider => {
        const told = read[provider.id]
        return told
          ? nearOf(told.limits, told.at).map(w => ({
              // (near it and at it are two things to say)
              key: `${provider.id} ${w.name ?? w.minutes}${w.used_percent! >= 100 ? ' used up' : ''}`,
              resets_at: w.resets_at,
              text: nearWords(provider.name, w),
            }))
          : []
      }),
    )
  }, [read, providers, onNear])

  const meters: Meter[] = clis.flatMap(provider => {
    const told = read[provider.id]
    const shown = told && shownWindow(told.limits, told.at)
    if (!shown) return []
    const { w, left } = shown
    const on = onCredits(told.limits)
    const notes = [
      w.resets_at && `resets ${refills(w.resets_at, told.at)}`,
      told.limits.read_at && readAgo(told.limits.read_at),
      told.limits.failed && `not read now: ${told.limits.failed}`,
    ]
    return {
      key: provider.id,
      name: provider.name,
      left,
      short: on ? 'on credits' : `${left}%`,
      words: `${left}% left ${windowWords(w)[0]}${on ? `, ${on}` : ''}`,
      notes: notes.filter(Boolean).join(', '),
    }
  })
  meters.push(...budgetMeter(budget))
  if (meters.length === 0) return null
  const least = meters.reduce((a, b) => (b.left < a.left ? b : a))
  return (
    <>
      <button
        ref={button}
        type="button"
        className="plan-use"
        aria-label={`Left on your plans: ${meters.map(({ name, words }) => `${name} ${words}`).join('; ')}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        title="What is left on your plans"
        onClick={() => (open ? close() : setOpen(true))}
      >
        {meters.map(meter => (
          <span
            key={meter.key}
            className={`plan-use-meter${hot(meter) ? ' plan-use-hot' : ''}${meter === least ? ' plan-use-least' : ''}`}
          >
            <Jar left={meter.left} />
            {/* Its own name (K-claude-hesap: two Claude Code accounts side by side), cut short where long. */}
            <span className="plan-use-name">{meter.name}</span>
            <b>{meter.short}</b>
          </span>
        ))}
      </button>
      {open && (
        <div ref={panel} tabIndex={-1} className="allow-list-panel bar-panel" role="dialog" aria-label="What is left">
          <h3 className="folder-panel-title">What is left</h3>
          <ul className="plan-list">
            {meters.map(meter => (
              <li key={meter.key} className={hot(meter) ? 'plan-use-hot' : undefined}>
                <div className="context-row">
                  <b className="context-name">{meter.name}</b>
                  <span>{meter.words}</span>
                </div>
                <span className="plan-use-bar" aria-hidden="true">
                  <span style={{ width: `${Math.max(0, meter.left)}%` }} />
                </span>
                {meter.notes && <span className="muted context-note">{meter.notes}</span>}
              </li>
            ))}
          </ul>
          <div className="change-actions">
            <button
              type="button"
              className="btn btn-small"
              onClick={() => {
                close()
                onOpen()
              }}
            >
              Open Usage
            </button>
            {budget?.warn && onBudget && (
              <button
                type="button"
                className="btn btn-small"
                onClick={() => {
                  close()
                  onBudget()
                }}
              >
                Open the budget
              </button>
            )}
          </div>
        </div>
      )}
    </>
  )
}
