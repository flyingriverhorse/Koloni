import { useCallback, useEffect, useRef, useState } from 'react'
import type { Price, Run, Usage } from '../api/types'
import { lastEnd, took } from '../canvas/timeline'
import { answersOf, overIn, requestsByRun, workOf, workText } from '../canvas/turns'
import { isBeside, isKept } from '../changes/copies'
import { partTokens, ranIn, tokensSaid, tokensShort, tokensSpent, turnTokens } from '../shell/tokens'
import type { ConvState } from '../state/applyEvent'
import { costShort, knownCost, unknownOf } from '../usage/cost'

interface Props {
  state: ConvState
  run: Run
  onOpenChange: (changeId: string) => void
  /** What the turn's agents spent by model, with what is known of its cost; without it the cost is not known. */
  onUsage?: (runId: string, whole?: boolean) => Promise<Usage>
  prices?: Price[]
}

/** How long an answer ran itself. */
const ownTime = (run: Run) =>
  took(run.started_at && run.ended_at ? Date.parse(run.ended_at) - Date.parse(run.started_at) : null)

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

/** One cell of the table: what it says, and the exact of it under the pointer. */
type Cell = { said: string; exact?: string }
type Spent = Usage['by_model'] | null

/** The tokens and the cost of an answer, or of `runs`, a request's: of the same agents and requests, as the server read
 *  them; until it has, the page's own count of the agents' tokens, and no cost. */
function spentCells(
  state: ConvState,
  run: Run,
  runs: Run[],
  rows: Spent,
  prices: Price[],
): { tokens: Cell; cost: Cell } {
  if (rows)
    return {
      tokens: { said: tokensShort(rows), exact: tokensSpent(rows) },
      cost: { said: costShort(rows), exact: knownCost(rows, prices) },
    }
  const agents = ranIn(state, runs)
  const { input_tokens: sent, output_tokens: wrote } = turnTokens(state, run, runs)
  const exact = tokensSaid(partTokens(state, run, runs), sent, wrote)
  return { tokens: { said: tokensShort(agents.length > 0 ? agents : [run]), exact }, cost: { said: '–' } }
}

/** What stands under the table, said once: what the "+" leaves out, at what prices the cost is, what the time holds. */
function notesOf(rows: Spent, plus: boolean, whole: boolean): string[] {
  // (Until they are read, a "+" is of an agent that reported none.)
  const missing = rows ? unknownOf(rows) : plus ? ['what was not reported'] : []
  // (A model you wrote no price for: the catalogue's, by its name.)
  const whose = new Set((rows ?? []).flatMap(row => (row.cost ? [row.cost.price_from ?? ''] : [])))
  const priced = [...whose].sort((a, b) => a.localeCompare(b)).map(from => (from ? `${from}’s` : 'your'))
  const listed = rows?.some(row => row.list_cost != null)
  const at = [
    priced.length > 0 && `at ${priced.join(' and ')} prices`,
    listed && `${priced.length > 0 ? 'worth ' : ''}at list prices`,
  ]
    .filter(Boolean)
    .join(', ')
  return [
    ...missing.map((one, i) => `${plus && i === 0 ? `+ and ${one}` : `${one[0].toUpperCase()}${one.slice(1)}`}.`),
    ...(at ? [`Cost ${at}.`] : []),
    ...(whole ? ['The whole request’s time counts the waiting.'] : []),
  ]
}

const count = (n: number): Cell => ({ said: n ? String(n) : '–' })

/** The table of "details": a row with nothing in it is not there. */
function DetailsTable({
  rows,
  left,
  answers,
  notes,
  onChanges,
}: {
  rows: [string, Cell[]][]
  left: string
  /** How many answers the whole request has; null: only this answer's column. */
  answers: number | null
  notes: string[]
  /** Opens Changes at what this answer changed; null: it changed nothing. */
  onChanges: (() => void) | null
}) {
  return (
    <>
      <table className="turn-table">
        <thead>
          <tr>
            <td />
            <th scope="col">This answer</th>
            {answers && <th scope="col">Whole request · {answers} answers</th>}
          </tr>
        </thead>
        <tbody>
          {rows
            .filter(([, cells]) => cells.some(cell => cell.said !== '–'))
            .map(([name, cells]) => (
              <tr key={name}>
                <th scope="row">
                  {name}{' '}
                  {name === 'Files' && onChanges && (
                    <button type="button" className="link-btn" onClick={onChanges}>
                      View changes
                    </button>
                  )}
                </th>
                {cells.map((cell, i) => (
                  <td key={i} title={cell.exact}>
                    {cell.said}
                  </td>
                ))}
              </tr>
            ))}
          {left && (
            <tr>
              <th scope="row">Left open</th>
              <td colSpan={answers ? 2 : 1}>{left}</td>
            </tr>
          )}
        </tbody>
      </table>
      {notes.length > 0 && <p className="turn-table-notes">{notes.join(' ')}</p>}
    </>
  )
}

/** What of these answers is left for you, in words ('': nothing). */
function leftIn(state: ConvState, ids: string[]): string {
  const merges = state.merges.filter(m => ids.includes(m.run_id) && (m.status === 'pending' || isKept(m))).length
  const proposed = state.fileChanges.some(f => ids.includes(f.run_id) && f.status === 'proposed')
  // (a server it started keeps running after it: slice 42b)
  const serving = state.commands.some(c => ids.includes(c.run_id) && c.keep_running && c.status === 'running')
  return leftOpen(merges, proposed, serving)
}

/**
 * The whole of your request, under its last answer once nothing of it is at work: its answers - the one to your message
 * and those its agents' reports woke - and the time from your message to the last end. Null for a request of one answer,
 * and under any answer but the last.
 */
function wholeOf(state: ConvState, run: Run): { runs: Run[]; time: string } | null {
  if (state.runs.some(one => one.woken_by === run.id)) return null
  const runs = answersOf(state, run)
  if (runs.length < 2 || run.id !== runs[runs.length - 1].id || !overIn(state, runs)) return null
  const asked = requestsByRun(state.messages).get(runs[0].id)?.created_at ?? runs[0].created_at
  const end = lastEnd(state, runs)
  return { runs, time: took(end === null ? null : end - Date.parse(asked)) }
}

/**
 * "details", once opened: this answer and, under a request's last (`whole`), all of it, side by side. What was spent is
 * read only now: one request per message opened, not one per message of the chat.
 */
function Details({
  state,
  run,
  whole,
  onOpenChange,
  onUsage,
  prices = [],
  onGrown,
}: Props & {
  whole: ReturnType<typeof wholeOf>
  /** It is drawn, and again with what was read: longer. */
  onGrown: () => void
}) {
  // Each column's, once all are read (both of one kind: the page's own count of the tokens until then).
  const [read, setRead] = useState<Usage['by_model'][] | null>(null)
  const [failed, setFailed] = useState(false)
  // Read again when a price is written: the server prices what was spent (by what the prices say, not by the array).
  const priced = JSON.stringify(prices)
  const several = whole !== null
  useEffect(() => {
    if (!onUsage) return
    let mine = true
    Promise.all([onUsage(run.id), ...(several ? [onUsage(run.id, true)] : [])]).then(
      all => {
        if (!mine) return
        setRead(all.map(usage => usage.by_model))
        setFailed(false)
      },
      () => mine && setFailed(true),
    )
    return () => {
      mine = false
    }
  }, [onUsage, run.id, priced, several])

  // (Not once more for a price written later: what the user looks at by then stays.)
  const settled = read !== null || failed
  useEffect(onGrown, [onGrown, settled])

  const changed = state.fileChanges.find(
    f => f.run_id === run.id && !isBeside(f) && (f.status === 'applied' || f.status === 'merged'),
  )
  const columns = whole ? [[run], whole.runs] : [[run]]
  const all = columns[columns.length - 1]
  const works = columns.map(runs =>
    workOf(
      state,
      runs.map(one => one.id),
    ),
  )
  // (A request that is seen to be over only now has a column not read yet.)
  const known = read?.length === columns.length ? read : null
  const cells = columns.map((runs, i) => spentCells(state, run, runs, known && known[i], prices))
  const times = [ownTime(run), ...(whole ? [whole.time] : [])]
  const plus = cells.some(one => [one.tokens, one.cost].some(cell => cell.said.endsWith('+')))
  return (
    <DetailsTable
      rows={[
        ['Time', times.map(said => ({ said }))],
        ['Agents', works.map(one => count(one.agents))],
        ['Files', works.map(one => count(one.files))],
        [known ? 'Tokens' : 'Agents’ tokens', cells.map(one => one.tokens)],
        ['Cost', cells.map(one => one.cost)],
      ]}
      left={leftIn(
        state,
        all.map(one => one.id),
      )}
      answers={whole && all.length}
      notes={[
        ...(failed && !known ? ['What it cost could not be read.'] : []),
        ...notesOf(known && known[known.length - 1], plus, several),
      ]}
      onChanges={changed ? () => onOpenChange(changed.id) : null}
    />
  )
}

/**
 * Under an answer whose message did work (slice 107): one quiet line - "2 agents · 3 files
 * changed · details ▸" - of what is known, and nothing at all under a plain answer. "details"
 * opens a small table: its time, the agents, what it changed (with the way to Changes), the tokens and the cost as
 * far as they are known - a "+" where a part is not, named under it -, and what is left for you.
 * Under the last answer of a request whose agents' reports woke answers, the whole of it in a second column (`wholeOf`).
 */
export function TurnSummary(props: Props) {
  const { state, run } = props
  const whole = wholeOf(state, run)
  const [open, setOpen] = useState(false)
  const section = useRef<HTMLElement>(null)
  // (Under the last answer the table opens below the edge of the messages.)
  const intoView = useCallback(() => {
    section.current?.scrollIntoView?.({ block: 'nearest' })
  }, [])
  // (The request first: a narrow chat cuts the line at its end.)
  const line = [
    whole && `your request: ${whole.runs.length} answers in ${whole.time}`,
    workText(workOf(state, [run.id]), true),
    askedOf(state, run.id),
    leftIn(state, [run.id]),
  ]
    .filter(Boolean)
    .join(' · ')
  if (!line) return null
  return (
    <section ref={section} className="turn-summary" aria-label="What it did">
      <div className="turn-summary-line">
        <span title={line}>{line}</span>
        <button type="button" className="link-btn" aria-expanded={open} onClick={() => setOpen(!open)}>
          details {open ? '▾' : '▸'}
        </button>
      </div>
      {open && <Details {...props} whole={whole} onGrown={intoView} />}
    </section>
  )
}
