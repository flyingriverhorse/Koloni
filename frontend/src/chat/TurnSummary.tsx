import { type ReactNode, useEffect, useState } from 'react'
import type { Price, Run, Usage } from '../api/types'
import { lastEnd, took } from '../canvas/timeline'
import { answersOf, atWorkIn, requestsByRun, workOf, workText } from '../canvas/turns'
import { isBeside, isKept } from '../changes/copies'
import { partTokens, tokensSaid, turnTokens } from '../shell/tokens'
import type { ConvState } from '../state/applyEvent'
import { knownCost, unitsSaid } from '../usage/cost'

interface Props {
  state: ConvState
  run: Run
  onOpenChange: (changeId: string) => void
  /** What the turn's agents spent by model, with what is known of its cost; without it the cost is not known. */
  onUsage?: (runId: string, whole?: boolean) => Promise<Usage>
  prices?: Price[]
}

/** What of the turn is left for you, in words ('': nothing). */
const leftOpen = (merges: number, proposed: boolean, serving: boolean) =>
  [merges > 0 && 'changes to take in or discard', proposed && 'changes to approve', serving && 'a server running']
    .filter(Boolean)
    .join(', ')

/**
 * The questions the turn's agents put to you ('': none). Not KOLONİ's own cards (leave for a tool),
 * which are asked as a command's are - not counted here either - nor those the Orchestrator answered for you: Decided
 * for you has those.
 */
function askedOf(state: ConvState, runId: string): string {
  const asked = state.questions.filter(q => q.run_id === runId && !q.leave && q.lead_why == null).length
  return asked === 0 ? '' : `${asked} question${asked === 1 ? '' : 's'}`
}

/** The tokens of an answer - or of `runs`, a request's. */
function tokensOf(state: ConvState, run: Run, runs?: Run[]): string {
  const { input_tokens: sent, output_tokens: wrote } = turnTokens(state, run, runs)
  return tokensSaid(partTokens(state, run, runs), sent, wrote)
}

/** What a request is known to have cost, and the models of which nothing is known: never left out as if they were free. */
function costSaid(rows: Usage['by_model'], prices: Price[]): string {
  const known = knownCost(rows, prices)
  const missing = rows.filter(row => !row.cost && unitsSaid([row]) === null).map(row => row.model_id ?? 'a model')
  return known === '–' || !missing.length ? known : `${known} · not known: ${missing.join(', ')}`
}

/**
 * The whole of your request, under its last answer once nothing of it is at work: its answers - the one to your message
 * and those its agents' reports woke - and the time from your message to the last end. Null for a request of one answer,
 * and under any answer but the last.
 */
function wholeOf(state: ConvState, run: Run): { runs: Run[]; time: string } | null {
  if (state.runs.some(one => one.woken_by === run.id)) return null
  const runs = answersOf(state, run)
  const ids = runs.map(one => one.id)
  if (runs.length < 2 || run.id !== ids[ids.length - 1] || atWorkIn(state, ids)) return null
  const asked = requestsByRun(state.messages).get(runs[0].id)?.created_at ?? runs[0].created_at
  const end = lastEnd(state, runs)
  return { runs, time: took(end === null ? null : end - Date.parse(asked)) }
}

/**
 * Under an answer whose message did work (slice 107): one quiet line - "2 agents · 3 files
 * changed · details ▸" - of what is known, and nothing at all under a plain answer. "details"
 * opens the summary: what it changed (with the way to Changes), the sub-agents, the tokens and
 * the cost as far as they are known, and what is left for you; there what is not known is a dash.
 * The cost is read only then: one request per message opened, not one per message of the chat.
 * Under the last answer of a request whose agents' reports woke answers, the whole of it too (`wholeOf`).
 */
export function TurnSummary({ state, run, onOpenChange, onUsage, prices = [] }: Props) {
  const [spent, setSpent] = useState<Usage['by_model'] | null>(null)
  const [allSpent, setAllSpent] = useState<Usage['by_model'] | null>(null)
  const whole = wholeOf(state, run)
  const several = whole !== null
  const [open, setOpen] = useState(false)
  // Read again when a price is written: the server prices what was spent (by what the prices say, not by the array).
  const priced = JSON.stringify(prices)
  useEffect(() => {
    if (!open) return
    let mine = true
    // A reading that fails leaves the cost unknown: a dash, as when nothing is priced.
    onUsage?.(run.id).then(
      usage => mine && setSpent(usage.by_model),
      () => {},
    )
    if (several)
      onUsage?.(run.id, true).then(
        usage => mine && setAllSpent(usage.by_model),
        () => {},
      )
    return () => {
      mine = false
    }
  }, [open, onUsage, run.id, priced, several])

  const changed = state.fileChanges.filter(
    f => f.run_id === run.id && !isBeside(f) && (f.status === 'applied' || f.status === 'merged'),
  )
  const work = workOf(state, [run.id])
  const merges = state.merges.filter(m => m.run_id === run.id && (m.status === 'pending' || isKept(m))).length
  const proposed = state.fileChanges.some(f => f.run_id === run.id && f.status === 'proposed')
  // (a server it started keeps running after it: slice 42b)
  const serving = state.commands.some(c => c.run_id === run.id && c.keep_running && c.status === 'running')
  const left = leftOpen(merges, proposed, serving)
  const line = [
    workText(work, true),
    askedOf(state, run.id),
    left,
    whole && `your request: ${whole.runs.length} answers in ${whole.time}`,
  ]
    .filter(Boolean)
    .join(' · ')
  if (!line) return null
  const rows: [string, ReactNode][] = [
    [
      'Files changed',
      <>
        {work.files}
        {work.files > 0 && (
          <>
            {' '}
            <button type="button" className="btn btn-small" onClick={() => onOpenChange(changed[0].id)}>
              View changes
            </button>
          </>
        )}
      </>,
    ],
    ['Sub-agents', work.agents],
    ['Tokens', tokensOf(state, run)],
    ['Known cost', spent ? knownCost(spent, prices) : '–'],
    ['Left open', left || 'nothing'],
  ]
  if (whole)
    rows.push(
      ['Your whole request', `${whole.runs.length} answers`],
      ['Its time', `${whole.time} from your message to the last end, waiting included`],
      ['Its tokens', tokensOf(state, run, whole.runs)],
      ['Its known cost', allSpent ? costSaid(allSpent, prices) : '–'],
    )
  return (
    <section className="turn-summary" aria-label="What it did">
      <div className="turn-summary-line">
        <span title={line}>{line}</span>
        <button type="button" className="link-btn" aria-expanded={open} onClick={() => setOpen(!open)}>
          details {open ? '▾' : '▸'}
        </button>
      </div>
      {open && (
        <dl>
          {rows.map(([term, value]) => (
            <div key={term}>
              <dt>{term}</dt> <dd>{value}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  )
}
