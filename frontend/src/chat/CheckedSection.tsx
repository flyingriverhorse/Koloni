import { CaretDown, CaretRight } from '@phosphor-icons/react'
import { type ReactNode, useState } from 'react'
import { useNow } from '../agents/useNow'
import { api, errorText } from '../api/client'
import type { Message } from '../api/types'
import { useApp } from '../state/store'
import { keptCount, originUndone, runClock } from './checked'
import { type Folded, type Shown, SUMMARY_FROM, sortChecked, summaryParts } from './checkedGroups'

type Row = NonNullable<Message['checked']>[number]

/** Each row's mark by its state; the rest (not run, timed out, a note) "–". */
const MARK: Partial<Record<Row['state'], string>> = { passed: '✓', failed: '✗', running: '…' }

/**
 * Under an answer, once it is over: what was checked of its work and what was not - run_checks' rows (an old chat's: its
 * end check's, as history) - one line a row, from KOLONİ's records, never the model's words. A test run still going ticks
 * its clock, and Stop this check ends it.
 */
export function CheckedSection({ message, over, latest }: { message?: Message; over: boolean; latest: boolean }) {
  const rows = message?.checked
  if (!message || !over || !rows?.length) return null
  return (
    <section
      className="checked"
      id={message.run_id ? `checked-${message.run_id}` : undefined}
      tabIndex={-1}
      aria-label="Checked"
      title="From KOLONİ’s records, not the model’s words"
    >
      <span className="checked-head">Checked</span>
      <CheckedRows rows={rows} runId={message.run_id} at={message.id} />
      {latest && <LatestActions rows={rows} runId={message.run_id} />}
      {message.run_id && rows.some(row => row.state === 'running') && <StopCheck runId={message.run_id} />}
    </section>
  )
}

/** The latest answer's buttons: Keep N as the count (N10b: not once the answer its lines come from is undone), Run these. */
function LatestActions({ rows, runId }: { rows: Row[]; runId: string | null }) {
  const undone = useApp(s => Boolean(s.conv && runId && originUndone(s.conv, runId)))
  const offer = rows.find(row => row.kind === 'ci_offer')?.offer
  return (
    <>
      <KeepCount runId={undone ? null : runId} rows={rows} />
      {runId && offer && <RunThese runId={runId} offer={offer} />}
    </>
  )
}
// The groups left open, by their section's message and group: kept while the page is open (a reload folds them again).
const opened = new Set<string>()

/**
 * The rows: in sight, in the server's order, what ran or runs, what failed and what asks you (`sortChecked`); under them each
 * kind of note one folded line that counts it. A long section opens on a summary: "4 ran · 1 running · 23 notes".
 */
function CheckedRows({ rows, runId, at }: { rows: Row[]; runId: string | null; at: string }) {
  const [, redraw] = useState(0)
  const { top, groups, counts } = sortChecked(rows)
  const toggle = (key: string) => {
    if (!opened.delete(key)) opened.add(key)
    redraw(n => n + 1)
  }
  const item = (one: Shown | Folded, index: number) => {
    if ('row' in one) return <CheckedRow key={index} row={one.row} runId={runId} />
    const key = `${at}:${'links' in one ? `links:${one.links[0].text}` : one.id}`
    return 'links' in one ? (
      <Fold key={index} open={opened.has(key)} onToggle={() => toggle(key)} rows={one.links} runId={runId} passed>
        Links: {one.links.length} files, all found
      </Fold>
    ) : (
      <Fold key={index} open={opened.has(key)} onToggle={() => toggle(key)} rows={one.rows} runId={runId}>
        {one.label} · {one.count}
      </Fold>
    )
  }
  return (
    <>
      {rows.length >= SUMMARY_FROM && (
        <span className="checked-summary">
          {summaryParts(counts).map((part, index) => (
            <span key={part.text} className={part.failed ? 'checked-failed' : undefined}>
              {index > 0 && ' · '}
              {part.text}
            </span>
          ))}
        </span>
      )}
      <ul className="checked-rows">
        {top.map(item)}
        {groups.map((one, index) => item(one, top.length + index))}
      </ul>
    </>
  )
}

/** A folded line: a real button that says what it holds and how many; opened, its rows as they are. */
function Fold({
  open,
  onToggle,
  rows,
  runId,
  passed = false,
  children,
}: {
  open: boolean
  onToggle: () => void
  rows: Row[]
  runId: string | null
  passed?: boolean
  children: ReactNode
}) {
  return (
    <li className="checked-group">
      <button type="button" className="checked-fold" aria-expanded={open} onClick={onToggle}>
        <span className="checked-mark" aria-hidden>
          {open ? <CaretDown size={11} /> : <CaretRight size={11} />}
        </span>
        <span>
          {passed && <span className="checked-ok">✓ </span>}
          {children}
        </span>
      </button>
      {open && (
        <ul className="checked-rows checked-group-rows">
          {rows.map((row, index) => (
            <CheckedRow key={index} row={row} runId={runId} />
          ))}
        </ul>
      )}
    </li>
  )
}

function CheckedRow({ row, runId }: { row: Row; runId: string | null }) {
  return (
    <li className="checked-row" data-state={row.state}>
      <span className="checked-mark" aria-hidden>
        {MARK[row.state] ?? '–'}
      </span>
      <span>{row.text}</span>
      {row.state === 'running' && row.started_at && <RunningFor since={row.started_at} />}
      {row.kind === 'changed_during' && runId && <PutBack runId={runId} />}
    </li>
  )
}

/** CL-329: files that changed while KOLONİ's own run went on - Put back is the user's click (never KOLONİ's by itself): each as it was before the run, where it is still as the run left it. Each turn's button is its own run's (CL-340: an older turn's too - a file changed since is refused, said). */
const PUT_BACK_TITLE =
  'Puts back the files this line names, as they were before this check’s run - not one changed since'

function PutBack({ runId }: { runId: string }) {
  const [said, setSaid] = useState<string | null>(null)
  const put = () =>
    api.post<{ put_back: string[]; refused: { path: string; why: string }[] }>(`/runs/${runId}/check/put-back`).then(
      done =>
        setSaid(
          [
            done.put_back.length ? `Put back: ${done.put_back.join(', ')}.` : '',
            ...done.refused.map(one => `Not put back: ${one.why}.`),
          ]
            .filter(Boolean)
            .join(' '),
        ),
      err => setSaid(errorText(err)),
    )
  return (
    <span className="checked-fix">
      <button type="button" className="btn btn-small" title={PUT_BACK_TITLE} onClick={() => void put()}>
        Put back
      </button>
      {said && <span role="status">{said}</span>}
    </span>
  )
}

/** " (2:14)": how long it has run, read every second. */
export function RunningFor({ since }: { since: string }) {
  return <span className="muted"> ({runClock(since, useNow(1000))})</span>
}

/** 0.1.14: the user's word that the tests this turn's work in the project took away were meant to go - its count is the project's from now on (said on its row); never an agent's. */
function KeepCount({ runId, rows }: { runId: string | null; rows: Row[] }) {
  const [said, setSaid] = useState<string | null>(null)
  const count = keptCount(rows)
  if (count === null || !runId) return null
  return (
    <span className="checked-fix">
      <button
        type="button"
        className="btn btn-small"
        title="These tests were meant to go: later checks are measured against this count"
        onClick={() =>
          api.post(`/runs/${runId}/green/keep`).then(
            () => setSaid(null),
            err => setSaid(errorText(err)),
          )
        }
      >
        Keep {count} as the count
      </button>
      {said && <span role="alert">{said}</span>}
    </span>
  )
}

/** S8 (decision 3): the CI lines offered under the answer - Run these approves exactly them, once a project; a change to a workflow asks again. */
function RunThese({ runId, offer }: { runId: string; offer: string }) {
  const [said, setSaid] = useState<string | null>(null)
  return (
    <span className="checked-fix">
      <button
        type="button"
        className="btn btn-small"
        onClick={() =>
          api.post(`/runs/${runId}/ci/approve`, { offer }).then(
            () => setSaid('Approved: they run at the next check.'),
            err => setSaid(errorText(err)),
          )
        }
      >
        Run these
      </button>
      {said && <span role="status">{said}</span>}
    </span>
  )
}

/** The user's stop of a running check (plan decision 17): what finished stays; its row says stopped, never passed. */
function StopCheck({ runId }: { runId: string }) {
  const [error, setError] = useState<string | null>(null)
  return (
    <span className="checked-fix">
      <button
        type="button"
        className="btn btn-small"
        onClick={() =>
          api.post(`/runs/${runId}/check/stop`).then(
            () => setError(null),
            err => setError(errorText(err)),
          )
        }
      >
        Stop this check
      </button>
      {error && <span role="alert">{error}</span>}
    </span>
  )
}
