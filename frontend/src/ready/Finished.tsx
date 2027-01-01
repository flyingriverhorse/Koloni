import { type ReactNode, useId, useState } from 'react'
import { AGENT_STATUS, titleOf } from '../agents/agentStatus'
import type { Work, WorkDone } from '../api/types'
import { count } from '../board/columns'
import { Committed } from '../changes/Committed'
import { decidedBy } from '../changes/copies'
import type { OpenWork } from './AtWork'
import type { Stands } from './cells'
import { stamp } from './decisionLog'
import { Line } from './Line'
import { readyId } from './ready'
import { Report } from './Report'
import { CHANGED, usePressGuard } from './usePressGuard'

const WHERE: Record<NonNullable<WorkDone['where']>, [word: string, stands: Stands]> = {
  project: ['in the project', 'done'],
  pull_request: ['pull request', 'done'],
  branch: ['on its branch', 'queued'],
  copy: ['in its copy', 'queued'],
  discarded: ['thrown away', 'queued'],
}

/** Whether a finished piece of work still stands on its branch or in its copy. */
const standing = (done: WorkDone) => done.where === 'branch' || done.where === 'copy'

/** Lines added and removed; nothing where they are not known. */
function Lines({ added, removed }: { added: number | null; removed: number | null }) {
  if (added === null || removed === null) return null
  return (
    <span className="mono">
      {added > 0 && <span className="wk-added"> +{added}</span>}
      {removed > 0 && <span className="wk-removed"> −{removed}</span>}
    </span>
  )
}

/** A number of all the files, where each says its own. */
const sum = (of: (number | null)[]) => (of.includes(null) ? null : of.reduce<number>((all, one) => all + one!, 0))

/** A finished piece's word and cell: where its work is, else how its agent ended. */
function endOf(done: WorkDone): [string, Stands] {
  if (done.where) return WHERE[done.where]
  return [AGENT_STATUS[done.status][0], done.status === 'completed' ? 'done' : 'stuck']
}

/** Its files, folded: how many, and how much of them changed. */
function Files({ files }: { files: WorkDone['files'] }) {
  if (files.length === 0) return null
  return (
    <details className="wk-files">
      <summary>
        {count(files.length, 'file')}
        <Lines added={sum(files.map(f => f.additions))} removed={sum(files.map(f => f.deletions))} />
      </summary>
      <ul aria-label="Its files">
        {files.map(file => (
          <li key={file.path}>
            <span className="mono">{file.path}</span>
            <Lines added={file.additions ?? null} removed={file.deletions ?? null} />
          </li>
        ))}
      </ul>
    </details>
  )
}

/** A finished row's own parts: its record, its card where its work still stands, and the ways out of it. */
interface DoneProps {
  projectId: string
  done: WorkDone
  card: ReactNode
  onOpen: OpenWork
}

/** What a finished piece holds: its report, and - its card where it still stands (`card`) - else its files and how it went. */
function DoneBody({ projectId, done, card, onOpen }: DoneProps) {
  const status = done.where === 'discarded' ? 'discarded' : 'applied'
  return (
    <>
      {done.where && done.status !== 'completed' && (
        <p className="muted">Its agent did not finish: {AGENT_STATUS[done.status][0]}.</p>
      )}
      <Report projectId={projectId} agentId={done.agent_id} lead={done.depth === 0} />
      {card ? (
        <>
          <p className="muted">Its chat is still at work. The Orchestrator may take it in itself; you can too.</p>
          <div data-guarded>{card}</div>
        </>
      ) : (
        <>
          <Files files={done.files} />
          {done.by_orchestrator && <p className="muted">{decidedBy({ status, commit: done.commit })}</p>}
          {done.commit && (
            <Committed
              merge={{ commit: done.commit, files: done.files.map(() => ({ state: 'applied' })) }}
              name={titleOf(done.name)}
            />
          )}
        </>
      )}
      <div className="wk-acts">
        {done.depth > 0 && (
          <button
            type="button"
            className="btn btn-small"
            onClick={() => onOpen(done.conversation_id, { runId: done.run_id, agentId: done.agent_id })}
          >
            Open its window
          </button>
        )}
        <button
          type="button"
          className="btn btn-small"
          onClick={() => onOpen(done.conversation_id, { runId: done.run_id })}
        >
          Open chat
        </button>
      </div>
    </>
  )
}

const MOST = 5 // rows shown before "Show all", beside those that still stand on their branch

/**
 * What finished in the project: what still stands on its branch first, then the last week's. What waits for you now
 * (`waits`) stands on top of the page alone, not here too. `cardOf`: the card of a piece that stands and does not wait
 * yet, with the text that stands on it.
 */
export function Finished(props: {
  projectId: string
  work: Pick<Work, 'finished' | 'more' | 'waiting_more'>
  cardOf: (mergeId: string) => { card: ReactNode; signature: string } | null
  waits: (mergeId: string) => boolean
  onOpen: OpenWork
  /** An element of the page asked for (`openWork`): a row's is opened. */
  asked?: string | null
}) {
  const { projectId, cardOf, waits, onOpen, asked } = props
  const { finished, more, waiting_more: left } = props.work
  const id = useId()
  const [all, setAll] = useState(false)
  const [picked, setPicked] = useState<Record<string, boolean>>({})
  const [picks, setPicks] = useState(0)
  const rows = finished.filter(done => !(standing(done) && done.merge_id !== null && waits(done.merge_id)))
  const idOf = (done: WorkDone) => readyId(done.merge_id ?? done.agent_id)
  const wanted = asked && rows.find(done => idOf(done) === asked && !picked[done.agent_id])
  if (wanted) setPicked(was => ({ ...was, [wanted.agent_id]: true }))
  const most = rows.filter(standing).length + MOST
  // (One you opened stays, however many finish after it: it went out from under your eyes.)
  const shown = rows.filter((done, i) => all || i < most || picked[done.agent_id])
  const standsAt = (done: WorkDone) =>
    picked[done.agent_id] && standing(done) && done.merge_id ? cardOf(done.merge_id) : null
  const guard = usePressGuard(
    shown.map(done => `${done.agent_id}:${done.where}:${standsAt(done)?.signature ?? ''}`).join(),
    picks,
  )
  return (
    <section className="wk-list" aria-labelledby={id} {...guard.on} aria-busy={guard.settling}>
      <header>
        <h3 id={id}>Finished</h3>
        <span>last 7 days</span>
      </header>
      {guard.refused && (
        <p role="alert" className="wk-refused">
          {CHANGED}
        </p>
      )}
      {rows.length === 0 ? (
        <p className="wk-quiet">
          {finished.length === 0 ? 'No agent finished in the last 7 days.' : 'What finished waits for you, above.'}
        </p>
      ) : (
        <ul>
          {shown.map(done => {
            const who = titleOf(done.name)
            const what = done.task ?? `“${done.chat}”`
            const [word, stands] = endOf(done)
            const open = picked[done.agent_id] ?? false
            return (
              <Line
                key={done.agent_id}
                id={idOf(done)}
                tabIndex={-1}
                aria-label={`${who}: ${what}`}
                stands={stands}
                word={word}
                what={what}
                facts={[who, stamp(done.ended_at)]}
                open={open}
                onOpen={() => {
                  setPicked(was => ({ ...was, [done.agent_id]: !open }))
                  setPicks(was => was + 1)
                }}
              >
                <DoneBody projectId={projectId} done={done} card={standsAt(done)?.card} onOpen={onOpen} />
              </Line>
            )
          })}
        </ul>
      )}
      {(left > 0 || rows.length > shown.length) && (
        <p className="wk-foot">
          {rows.length > shown.length && (
            <button
              type="button"
              className="usage-open"
              onClick={() => {
                setAll(true)
                setPicks(was => was + 1)
              }}
            >
              Show all {rows.length}
              {more && ', the newest'}
            </button>
          )}
          {left > 0 && <span>And {left} more on their branches, in their chats.</span>}
        </p>
      )}
    </section>
  )
}
