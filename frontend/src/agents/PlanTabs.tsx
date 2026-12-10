import { useState } from 'react'
import type { PlanTab } from '../api/types'
import { Markdown } from '../chat/Markdown'
import { planOption } from './planCard'

/** Why a candidate's tab has no plan to pick (PlanTab.state). */
const NO_PLAN: Record<Exclude<PlanTab['state'], 'written'>, string> = {
  out: 'It changed files, though it only writes a plan: it is out.',
  none: 'It wrote no plan.',
  failed: 'It did not finish: no plan.',
  stopped: 'It was stopped before its end: no plan.',
}

/** A tab's label: the candidate's name, and the Judge's score where it read the plans. */
const label = (tab: PlanTab) =>
  tab.score === null || tab.score === undefined ? tab.name : `${tab.name} · ${tab.score}`

/**
 * The plans' card's tabs (mock-up 1B): one plan visible at a time, opening on KOLONİ's recommendation (else the
 * first); the arrow keys go from tab to tab, the chosen one alone in the Tab order. Under the plan, "Go with this
 * plan" answers the card with it. A plan is a model's text: rendered as an answer is (`Markdown`), never as HTML.
 */
export function PlanTabs({
  plans,
  busy,
  onPick,
}: {
  plans: PlanTab[]
  busy: boolean
  onPick: (option: string) => void
}) {
  const [at, setAt] = useState(() =>
    Math.max(
      0,
      plans.findIndex(tab => tab.recommended),
    ),
  )
  const shown = plans[Math.min(at, plans.length - 1)]
  const panel = `plan-panel-${plans[0].agent}`
  return (
    <div className="plan-tabs">
      <div
        className="tabs"
        role="tablist"
        aria-label="Plans"
        onKeyDown={e => {
          const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key] ?? 0
          if (!by) return
          e.preventDefault()
          const next = (at + by + plans.length) % plans.length
          setAt(next)
          document.getElementById(`plan-tab-${plans[next].agent}`)?.focus()
        }}
      >
        {plans.map((tab, n) => (
          <button
            key={tab.agent}
            id={`plan-tab-${tab.agent}`}
            type="button"
            role="tab"
            className="tab"
            aria-selected={n === at}
            aria-controls={panel}
            tabIndex={n === at ? 0 : -1}
            onClick={() => setAt(n)}
          >
            {label(tab)}
          </button>
        ))}
      </div>
      <div className="plan-tab-panel" role="tabpanel" id={panel} aria-labelledby={`plan-tab-${shown.agent}`}>
        <PlanShown tab={shown} />
        {shown.state === 'written' && (
          <div>
            <button
              type="button"
              className="btn btn-small btn-primary"
              disabled={busy}
              onClick={() => onPick(planOption(shown))}
            >
              Go with this plan
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

/** The visible tab's plan: its name, the Judge's score and KOLONİ's pick, whether it was cut, and the plan itself. */
function PlanShown({ tab }: { tab: PlanTab }) {
  return (
    <>
      <div className="plan-head">
        <b>{planOption(tab)}</b>
        {tab.score !== null && tab.score !== undefined && <span className="tag">{tab.score} by the Judge</span>}
        {tab.recommended && <span className="tag tag-accent">KOLONİ’s pick</span>}
      </div>
      {tab.state === 'written' ? null : <div className="muted">{NO_PLAN[tab.state]}</div>}
      {tab.cut && <div className="muted">Cut at 16 KB: the rest of it was not kept.</div>}
      {tab.text && <Markdown written>{tab.text}</Markdown>}
    </>
  )
}
