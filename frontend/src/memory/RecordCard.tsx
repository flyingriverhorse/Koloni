import { titleOf } from '../agents/agentStatus'
import type { ReactNode } from 'react'
import type { MemoryRecord } from '../api/types'
import {
  checkedHow,
  day,
  foundAt,
  KIND_SAYS,
  moment,
  ordersSaid,
  proofFiles,
  sourceOf,
  triedSays,
  whereOf,
  whoWhen,
} from './memoryText'
import { TestRun } from './TestRun'
import { Ways } from './Ways'

/** Lines of a file as they are, under where they are. */
function Lines({ label, text }: { label: string; text: string }) {
  return (
    <figure role="group" aria-label={label} className="memory-lines">
      <figcaption className="mono muted">{label}</figcaption>
      <pre className="mono">{text}</pre>
    </figure>
  )
}

/**
 * The evidence for a record you decide on: the lines it rests on as the file has them now,
 * where the same block was found if it is no longer there, and whether the file was last
 * changed while agents were at work.
 */
export function Evidence({ record }: { record: MemoryRecord }) {
  const where = whereOf(record)
  const found = foundAt(record)
  if (!where) return null
  return (
    <div className="memory-evidence">
      {record.excerpt !== null ? (
        <Lines label={`${where} as it reads now`} text={record.excerpt} />
      ) : (
        <div className="memory-meta muted">{where} cannot be read now</div>
      )}
      {found && record.found_at && (
        <>
          {record.found_at.excerpt !== null && (
            <Lines label={`the lines as they were noted, found at ${found}`} text={record.found_at.excerpt} />
          )}
          <div className="memory-meta memory-state-moved">
            The same lines stand at {found} now. That may be a copy. Not given at the start until you have looked.
          </div>
        </>
      )}
      {record.modified_in_turn && record.source_modified && (
        <div className="memory-meta memory-state-changed">
          this file was last changed while agents were at work ({moment(record.source_modified)})
        </div>
      )}
    </div>
  )
}

/** What stands behind a sentence: what was tried, unfolded on demand, and KOLONİ's own record of that answer. */
function Behind({ record }: { record: MemoryRecord }) {
  return (
    <>
      {record.detail && (
        <details>
          <summary className="memory-hint">{triedSays(record)}</summary>
          <div className="memory-text" style={{ whiteSpace: 'pre-wrap' }}>
            {record.detail}
          </div>
        </details>
      )}
      <Ways ways={record.ways} />
      {record.proof?.test && (
        <div className="memory-meta muted">
          <span>last test run before it:</span> <TestRun proof={record.proof} />
        </div>
      )}
      {!!record.proof?.files.length && (
        <div className="memory-meta muted">changed in that answer: {proofFiles(record.proof)}</div>
      )}
    </>
  )
}

/** What a record says and what it rests on; no more is claimed than the record holds. */
export function RecordBody({ record }: { record: MemoryRecord }) {
  const where = whereOf(record)
  const change = record.last_change
  return (
    <>
      <div className="memory-text">
        {record.text} {record.about && <span className="tag">{record.about}</span>}{' '}
        {record.kind && <span className="tag">{KIND_SAYS[record.kind]}</span>}{' '}
        {/* Noted in a turn a trigger started: nobody saw it being written. */}
        {record.unattended && <span className="tag tag-warn">written with nobody watching</span>}
      </div>
      <div className="memory-meta">
        {where && <span>{where}</span>}
        {record.tier !== 'preference' && (
          <span className={`memory-state memory-state-${record.source_state}`}>{sourceOf(record)}</span>
        )}
        <span className="muted">{whoWhen(record)}</span>
      </div>
      <Behind record={record} />
      {/* (Of a fact with no file behind it - put forward from a working state - it says so on its own.) */}
      {record.checked_how && (
        <div className="memory-meta muted">
          {record.source && record.source_state !== 'confirmed' && 'how the file was looked at: '}
          {checkedHow(record.checked_how)}
        </div>
      )}
      {change && record.source && (
        <div className="memory-meta muted">
          last recorded change to {record.source.path} by an agent: {titleOf(change.agent_name)} · {day(change.at)}
        </div>
      )}
      {/* (kept, not refused: `memory.orders`) */}
      {!!record.injection?.length && (
        <div role="note" className="memory-meta muted">
          {ordersSaid(record.injection)}
        </div>
      )}
    </>
  )
}

interface Props {
  record: MemoryRecord
  /** Said above the record, e.g. how it left the memory. */
  note?: string
  /** A reason the server gave for refusing something asked of this record. */
  error?: string | null
  /** For a search hit to go to: the row takes the focus. */
  id?: string
  /** At the row's right end: its few buttons. */
  actions?: ReactNode
}

/** One record on the Memory page, one row: what can be done about it at its end. */
export function RecordCard({ record, note, error, id, actions }: Props) {
  return (
    <article className="memory-record" id={id} tabIndex={id ? -1 : undefined}>
      {note && <div className="memory-meta muted">{note}</div>}
      <div className="memory-row-line">
        <div className="memory-row-body">
          <RecordBody record={record} />
        </div>
        {actions}
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </article>
  )
}
