import { ArrowsOutSimple, Check, PencilSimple, X } from '@phosphor-icons/react'
import { type ReactNode, type Ref, useRef, useState } from 'react'
import { errorText, overWhat } from '../api/client'
import type { Run } from '../api/types'
import { TERMINAL } from '../state/applyEvent'
import { useApp } from '../state/store'
import { focusShown } from '../views/rowEnd'
import { cardKey, carry, useCardDraft } from './cardDrafts'
import { Asked, PlanText } from './PlanWords'
import { PlanAdd, PlanSteps, usePlanSteps } from './PlanSteps'
import { askedIn, isShort, meanwhilePlan, planSteps, planParts, plannedBy, stalePlan, unlisted } from './planText'

interface Props {
  /** A plan turn (slice 49), or an answer whose Orchestrator put its plan on the card (agree_first, 0.2.3). */
  run: Run
  /** A later turn has started since: it can only be turned down (the server says the same). */
  stale?: boolean
  /** A later turn made a plan: this one is past, nothing is asked. */
  replaced?: boolean
  /** An answer after it is being written: the plan may go on waiting under that one. */
  meanwhile?: boolean
  /** It stands without its answer (Work): the card holds the plan's text itself, in a part that scrolls. */
  alone?: boolean
  /** The chat it is of; none: the open one. */
  chat?: string
  openChat?: (chat: string) => Promise<void>
  /** Approve (`text`: the plan as edited) or reject (`text`: why). `overBudget`: the user's word to start the work over the month's budget. */
  onDecide: (decision: 'approve' | 'reject', text?: string, overBudget?: boolean) => Promise<void>
}

type Plan = NonNullable<Run['plan']>
type Steps = ReturnType<typeof usePlanSteps>

/** What the card calls it: Spec and plan puts a design on the same card. */
const nameOf = (plan: Plan) => (plan.design ? 'design' : 'plan')

/** The plan's text in the card, folded. */
const folded = (name: ReactNode, text: string) => (
  <details className="card-more">
    <summary>{name}</summary>
    <div className="markdown">
      <PlanText>{text}</PlanText>
    </div>
  </details>
)
const whole = (plan: Plan) => folded(<>The {nameOf(plan)}</>, plan.text)

/** Where the card stands alone: what its boxes do not say, open where it is short. A long one, or one with the steps in
 *  it, is folded - named, where it may be more to do - under what it asks. No boxes: all of it. */
function Alone({ plan, steps }: { plan: Plan; steps: Steps | null }) {
  const rest = steps?.has ? unlisted(plan.text) : plan.text
  if (!rest) return null
  if (!steps?.has || (rest !== plan.text && isShort(rest)))
    return (
      <div className="markdown">
        <PlanText waits>{rest}</PlanText>
      </div>
    )
  return (
    <>
      <div className="markdown">
        <Asked>{askedIn(rest, planSteps(planParts(plan.text).plain) ?? [])}</Asked>
      </div>
      {folded(
        <>
          Read the whole {nameOf(plan)}
          {!steps.covers && ': it says more than its steps'}
        </>,
        rest,
      )}
    </>
  )
}

/** What the card says of an approved plan. */
const approvedLine = (plan: Plan) =>
  `${plan.design ? 'Design' : 'Plan'} approved${plan.changed ? ' as the Orchestrator changed it' : ''}: its work starts as a new answer.`

/** A plan nothing is asked of any more: what became of it, whose it was, and its text. */
const past = (said: string, plan: Plan, children: ReactNode) => (
  <div role="note" className="muted cmd-approval-note">
    {said}
    <div className="mono">{plannedBy(plan)}</div>
    {children}
  </div>
)

/** A plan that was decided, on record: approved, or rejected with why. */
const decided = (plan: Plan, children: ReactNode) => {
  const said =
    plan.status === 'approved'
      ? approvedLine(plan)
      : `${plan.design ? 'Design' : 'Plan'} rejected${plan.why ? `: ${plan.why}` : '.'}`
  if (!plan.changed) return past(said, plan, children)
  // (Changed by the user's own words, as the Orchestrator wrote it: seen here first, so it stands open.)
  return (
    <>
      <div className="msg msg-assistant markdown">
        <PlanText waits open>
          {plan.text}
        </PlanText>
      </div>
      {past(said, plan, null)}
    </>
  )
}

/** Not to be chosen from while an answer writes: its messages come under the card and make it anew. The line there then. */
function whileWriting(run: Run, plan: NonNullable<Run['plan']>, meanwhile: boolean) {
  if (!run.plan_turn && !TERMINAL.has(run.status)) return `The ${nameOf(plan)} waits for you once this answer ends.`
  return meanwhile && meanwhilePlan(nameOf(plan))
}

/**
 * Under a plan turn: the plan it wrote (shown above, as the Lead's answer) put before the
 * user - approved as it is, step by step or edited, or turned down with why. Decided, it stays on record.
 */
export function PlanCard({ run, stale, replaced, meanwhile = false, alone = false, chat, openChat, onDecide }: Props) {
  const plan = run.plan
  if (!plan) {
    // (Queued, its message says so; ended with no plan, the turn's own notice says why.)
    if (run.status === 'queued' || TERMINAL.has(run.status)) return null
    return (
      <div role="note" className="msg-status mono">
        Writing a plan: this message’s work only reads, and nothing changes before you approve it.
      </div>
    )
  }
  // (A plan turn's plan is its answer, shown above; one put on the card stands nowhere else.)
  const own = !run.plan_turn
  const text = own && whole(plan)
  if (plan.status !== 'proposed') return decided(plan, text)
  if (replaced) return past(`A newer one took this ${nameOf(plan)}’s place.`, plan, text)
  const waits = whileWriting(run, plan, meanwhile)
  if (waits)
    return (
      <div role="note" className="msg-status mono">
        {waits}
      </div>
    )
  const above = stale ? plan.text : unlisted(plan.text)
  return (
    <>
      {own && !alone && above && (
        <div className="msg msg-assistant markdown">
          <PlanText waits>{above}</PlanText>
        </div>
      )}
      <Proposed plan={plan} run={run.id} {...{ stale, alone, chat, openChat, onDecide }} />
    </>
  )
}

function whatNext(stale: boolean, what: string): string {
  if (stale) return stalePlan(what)
  if (what === 'design') return 'Approve here, or write what you want changed: the design is made anew.'
  return 'Approve here. You can still write: this plan waits until a new one or other work takes its place.'
}

/** The user's word on a plan, on its way: `over` - the server held the work back over the month's budget: the user is asked. */
function useDecide(card: string, onDecide: Props['onDecide']) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [over, setOver] = useState<string | null>(null)
  async function decide(decision: 'approve' | 'reject', text?: string, overBudget = false) {
    setBusy(true)
    setError(null)
    setOver(null)
    try {
      await carry(decision === 'approve' ? [`${card}edit`, `${card}add`] : [`${card}why`], () =>
        overBudget ? onDecide(decision, text, true) : onDecide(decision, text),
      )
    } catch (err) {
      const said = decision === 'approve' && !overBudget ? overWhat(err) : null
      if (said) setOver(said)
      else setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, over, setOver, decide }
}

type ProposedProps = Omit<Props, 'run'> & { plan: Plan; run: string }

function Proposed({ plan, stale = false, alone, chat, openChat, run, onDecide }: ProposedProps) {
  const open = useApp(s => s.conv?.conversation.id ?? '')
  const card = cardKey(chat ?? open, run)
  const what = nameOf(plan)
  const steps = usePlanSteps(plan.text, `${card}add`)
  // (Each is there again where it was left half written, its box with it.)
  const edit = useCardDraft(`${card}edit`, steps.text ?? plan.text)
  const [editing, setEditing] = useState(edit.changed)
  // Why it is turned down: asked once Reject is pressed.
  const why = useCardDraft(`${card}why`)
  const [asked, setAsked] = useState(!!why.value)
  const { busy, error, over, setOver, decide } = useDecide(card, onDecide)
  const approveButton = useRef<HTMLButtonElement>(null)
  /** What Approve sends (`text`; undefined: as proposed) and says: the plan as edited, or by its steps. */
  const approval = editing
    ? { text: edit.value, none: edit.value.trim() === '', label: `Approve edited ${what}` }
    : steps

  return (
    <div className="cmd-approval">
      <div className="kicker cmd-approval-kicker">
        {stale ? `This ${what} was not decided` : `Approve this ${what}?`}
      </div>
      <div className="muted mono">{plannedBy(plan)}</div>
      <div className="muted cmd-approval-note">{whatNext(stale, what)}</div>
      {editing && !stale ? (
        <textarea
          aria-label={plan.design ? 'Design' : 'Plan'}
          className="input"
          rows={8}
          maxLength={200000}
          value={edit.value}
          disabled={busy}
          {...edit.on}
        />
      ) : (
        <Body plan={plan} steps={stale ? null : steps} alone={alone} busy={busy} />
      )}
      {asked && (
        <input
          // (Pressed for, not when it is there again with what was typed.)
          autoFocus={!why.value}
          className="input"
          aria-label="Why not (optional)"
          placeholder="Why not, in a sentence (optional)"
          maxLength={500}
          value={why.value}
          disabled={busy}
          {...why.on}
        />
      )}
      <Words
        {...{ what, stale, editing, asked, busy, approval }}
        onWide={async () => {
          if (chat && openChat) await openChat(chat)
          const app = useApp.getState()
          if (app.conv?.conversation.id !== (chat ?? open)) return
          app.showTab(`draft:${run}`)
          focusShown()
        }}
        at={approveButton}
        onApprove={() => void decide('approve', approval.text)}
        onEdit={() => setEditing(true)}
        onReject={() => (asked ? void decide('reject', why.value.trim() || undefined) : setAsked(true))}
      />
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      {over && (
        <OverBudget
          over={over}
          onGoOn={() => void decide('approve', approval.text, true)}
          onCancel={() => {
            setOver(null)
            approveButton.current?.focus()
          }}
        />
      )}
    </div>
  )
}

/** The user's words to a plan: Approve (as it is, or edited), Edit, Reject - one gone stale can only be rejected. */
function Words({
  at,
  ...p
}: {
  what: string
  stale: boolean
  editing: boolean
  asked: boolean
  busy: boolean
  approval: { none: boolean; label: string }
  at: Ref<HTMLButtonElement>
  onApprove: () => void
  onEdit: () => void
  onWide: () => void
  onReject: () => void
}) {
  return (
    <div className="change-actions">
      {!p.stale && (
        <button
          ref={at}
          type="button"
          className="btn btn-small btn-primary"
          disabled={p.busy || p.approval.none}
          onClick={p.onApprove}
        >
          <Check size={13} />
          {p.approval.label}
        </button>
      )}
      {!p.editing && !p.stale && (
        <button type="button" className="btn btn-small" disabled={p.busy} onClick={p.onEdit}>
          <PencilSimple size={13} />
          Edit
        </button>
      )}
      <button type="button" className="btn btn-small" disabled={p.busy} onClick={p.onReject}>
        <X size={13} />
        {p.asked ? `Reject ${p.what}` : 'Reject'}
      </button>
      <button type="button" className="btn btn-small" onClick={p.onWide}>
        <ArrowsOutSimple size={13} />
        Open wide
      </button>
    </div>
  )
}

/** What there is to decide on: the steps as boxes - none where it can only be turned down (`steps` null) - and a line to
 *  add; alone, the rest of its text with them, in a part that scrolls, so that what is pressed under it stays in sight. */
function Body(p: { plan: Plan; steps: Steps | null; alone?: boolean; busy: boolean }) {
  const { plan, steps, alone, busy } = p
  const boxes = steps && <PlanSteps plan={steps} disabled={busy} />
  return (
    <>
      {alone ? (
        <div className="plan-long" tabIndex={0} role="group" aria-label={`The ${nameOf(plan)}`}>
          {/* (First, as in the chat: under a long list it would lie out of sight.) */}
          <Alone plan={plan} steps={steps} />
          {boxes}
        </div>
      ) : (
        boxes
      )}
      {steps && <PlanAdd plan={steps} disabled={busy} />}
    </>
  )
}

function OverBudget({ over, onGoOn, onCancel }: { over: string; onGoOn: () => void; onCancel: () => void }) {
  return (
    <div role="group" aria-label={over} className="composer-warning composer-budget">
      <span role="alert">{over}. Start the work anyway?</span>
      <button type="button" className="btn btn-small" autoFocus onClick={onGoOn}>
        Go on anyway
      </button>
      <button type="button" className="btn btn-small" onClick={onCancel}>
        Cancel
      </button>
    </div>
  )
}
