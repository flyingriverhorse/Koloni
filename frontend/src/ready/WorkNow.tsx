import { type ReactNode, useId, useState } from 'react'
import { AGENT_STATUS, titleOf } from '../agents/agentStatus'
import type { Work, WorkAgent, WorkDone, WorkWatch } from '../api/types'
import { count, since } from '../board/columns'
import { Committed } from '../changes/Committed'
import { decidedBy } from '../changes/copies'
import { Markdown } from '../chat/Markdown'
import { StopButton, watchStop } from '../chat/StopButton'
import { Cell } from '../shell/Cell'
import { CELL, type Stands } from './cells'
import { stamp } from './decisionLog'
import { readyId } from './ready'
import { useReport } from './work'

const files = (n: number) => `${n} file${n === 1 ? '' : 's'}`

/** Open a chat - `runId`: at that message's answer; `agentId`: with that agent's window. */
export type OpenWork = (conversationId: string, at?: { runId: string; agentId?: string }) => void

/** A line of the page's lists: its cell (`word`: what it says), who, what, the line under it, and what stands at its end. */
function Line(props: { stands: Stands; word: string; who: string; what: string; under: ReactNode; end: ReactNode }) {
  return (
    <>
      <Cell {...CELL[props.stands]} label={props.word} hidden />
      <b className="work-who">{props.who}</b>{' '}
      {/* (a space between the parts: a row that is a button is named by them) */}
      <span className="work-what">
        <span className="work-task" title={props.what}>
          {props.what}
        </span>{' '}
        <span className="muted work-under">{props.under}</span>
      </span>{' '}
      <span className="work-end">{props.end}</span>
    </>
  )
}

/** Whether an agent waits for your answer: it is not counted as working. */
export const asks = (agent: WorkAgent) => agent.status === 'waiting_approval' || agent.status === 'proposed'

function AgentRow({ agent, onOpen, onStopped }: { agent: WorkAgent; onOpen: OpenWork; onStopped: () => void }) {
  const who = titleOf(agent.name)
  // (An Orchestrator's task is what you asked; an answer KOLONİ began has none: its chat says what it is on.)
  const under = [
    AGENT_STATUS[agent.status][0],
    agent.started_at && since(agent.started_at),
    agent.model_id,
    agent.task && `“${agent.chat}”`,
  ]
  return (
    <li className="work-row">
      <Line
        stands={asks(agent) ? 'yours' : 'running'}
        word={AGENT_STATUS[agent.status][0]}
        who={who}
        what={agent.task ?? `“${agent.chat}”`}
        under={under.filter(Boolean).join(' · ')}
        end={
          <>
            <button
              type="button"
              className="btn btn-small"
              aria-label={`Open ${who}`}
              onClick={() =>
                onOpen(agent.conversation_id, { runId: agent.run_id, agentId: agent.depth > 0 ? agent.id : undefined })
              }
            >
              Open
            </button>
            {agent.stoppable && (
              <StopButton
                path={agent.depth > 0 ? `/agents/${agent.id}/stop` : `/runs/${agent.run_id}/cancel`}
                label={`Stop ${who}`}
                title={agent.depth > 0 ? `Stop ${who}: its work so far is kept` : 'Stop its answer'}
                onStopped={onStopped}
              />
            )}
          </>
        }
      />
    </li>
  )
}

function WatchRow({ watch, onOpen, onStopped }: { watch: WorkWatch; onOpen: OpenWork; onStopped: () => void }) {
  return (
    <li className="work-row">
      <Line
        stands="running"
        word="at work"
        who="GitHub"
        what={`Checks of ${watch.what}`}
        under={
          watch.total ? (
            <>
              <progress className="work-bar" aria-hidden value={watch.done ?? 0} max={watch.total} /> {watch.done ?? 0}{' '}
              of {watch.total} done
            </>
          ) : (
            'no check listed yet'
          )
        }
        end={
          <>
            <button
              type="button"
              className="btn btn-small"
              aria-label={`Open the chat that watches ${watch.what}`}
              onClick={() => onOpen(watch.conversation_id)}
            >
              Open
            </button>
            <StopButton {...watchStop(watch)} onStopped={onStopped} />
          </>
        }
      />
    </li>
  )
}

/** Who is at work in the project's chats, and GitHub's checks KOLONİ watches for them. */
export function AtWorkNow(props: {
  agents: WorkAgent[]
  watches: WorkWatch[]
  onOpen: OpenWork
  onStopped: () => void
}) {
  const { agents, watches, onOpen, onStopped } = props
  const id = useId()
  const asking = agents.filter(asks).length
  // (In words, as "Since you last looked" counts them: an agent that waits for you is not at work.)
  const said = [
    agents.length > asking && count(agents.length - asking, 'agent'),
    asking > 0 && `${asking} ${asking === 1 ? 'waits' : 'wait'} for you`,
    watches.length > 0 && count(watches.length, 'GitHub watch', 'GitHub watches'),
  ].filter(Boolean)
  return (
    <section className="work-part" aria-labelledby={id}>
      <h3 id={id}>At work now {said.length > 0 && <span className="muted">{said.join(' · ')}</span>}</h3>
      {said.length === 0 ? (
        <p className="muted">Nothing is at work.</p>
      ) : (
        <ul className="work-rows work-now">
          {agents.map(agent => (
            <AgentRow key={agent.id} agent={agent} onOpen={onOpen} onStopped={onStopped} />
          ))}
          {watches.map(watch => (
            <WatchRow key={watch.id} watch={watch} onOpen={onOpen} onStopped={onStopped} />
          ))}
        </ul>
      )}
    </section>
  )
}

const WHERE: Record<NonNullable<WorkDone['where']>, [word: string, tag: string, stands: Stands]> = {
  project: ['in the project', 'tag tag-ok', 'done'],
  pull_request: ['pull request', 'tag tag-ok', 'done'],
  branch: ['on its branch', 'tag tag-accent', 'yours'],
  copy: ['in its copy', 'tag tag-accent', 'yours'],
  discarded: ['discarded', 'tag', 'queued'],
}

/** Whether a finished piece of work still stands on its branch or in its copy. */
export const standing = (done: WorkDone) => done.where === 'branch' || done.where === 'copy'

/** Lines added and removed; nothing where they are not known. */
function Lines({ added, removed }: { added: number | null; removed: number | null }) {
  if (added === null || removed === null) return null
  return (
    <span className="mono">
      {added > 0 && <span className="work-added"> +{added}</span>}
      {removed > 0 && <span className="work-removed"> −{removed}</span>}
    </span>
  )
}

/** A number of all the files, where each says its own. */
const sum = (of: (number | null)[]) => (of.includes(null) ? null : of.reduce<number>((all, one) => all + one!, 0))

/** A finished piece's words and cell: where its work is, else how its agent ended. `waits`: for you - while its chat is
 *  still at work, work on its branch does not yet. */
function endOf(done: WorkDone, waits: boolean): [string, string, Stands] {
  if (done.where) {
    const [word, tag, stands] = WHERE[done.where]
    return [word, tag, stands === 'yours' && !waits ? 'queued' : stands]
  }
  return [AGENT_STATUS[done.status][0], 'tag', done.status === 'completed' ? 'done' : 'stuck']
}

/** The line under a finished piece's title: how its agent ended where it did not finish, its files, and when. */
function DoneUnder({ done }: { done: WorkDone }) {
  const broke = done.where && done.status !== 'completed' && `${AGENT_STATUS[done.status][0]} · `
  return (
    <>
      {broke}
      {done.depth === 0 && done.task && `“${done.chat}” · `}
      {done.files.length > 0 && (
        <>
          {files(done.files.length)}
          <Lines added={sum(done.files.map(f => f.additions))} removed={sum(done.files.map(f => f.deletions))} />
          {' · '}
        </>
      )}
      {stamp(done.ended_at)}
    </>
  )
}

/** What a finished agent said at its end: its report - of an Orchestrator the last words of its answer. */
function Report({ projectId, done }: { projectId: string; done: WorkDone }) {
  const { said, error } = useReport(projectId, done.agent_id)
  const lead = done.depth === 0
  if (error) return <p role="alert">Its report could not be read: {error}</p>
  if (!said) return <p className="muted">Reading its report…</p>
  if (!said.report) return <p className="muted">It left no report.</p>
  return (
    <div className="work-report markdown">
      <span className="kicker">{lead ? 'Its answer' : 'Its report'}</span>
      <Markdown>{said.report}</Markdown>
      {said.cut && <p className="muted">The rest is in its {lead ? 'chat' : 'window'}.</p>}
    </div>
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
  const who = titleOf(done.name)
  const status = done.where === 'discarded' ? 'discarded' : 'applied'
  return (
    <>
      <Report projectId={projectId} done={done} />
      {card ?? (
        <>
          {done.by_orchestrator && <p className="muted">{decidedBy({ status, commit: done.commit })}</p>}
          {done.commit && (
            <Committed
              merge={{ commit: done.commit, files: done.files.map(() => ({ state: 'applied' })) }}
              name={who}
            />
          )}
          {done.files.length > 0 && (
            <ul className="work-files" aria-label="Its files">
              {done.files.map(file => (
                <li key={file.path}>
                  <span className="mono">{file.path}</span>
                  <Lines added={file.additions ?? null} removed={file.deletions ?? null} />
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      <div className="work-end">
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

/** A finished piece of work: a line, which opens to the rest. */
function DoneRow({ waits, open, onPick, ...of }: DoneProps & { waits: boolean; open: boolean; onPick: () => void }) {
  const { done } = of
  const id = useId()
  const who = titleOf(done.name)
  const what = done.task ?? `“${done.chat}”`
  const [word, tag, stands] = endOf(done, waits)
  return (
    <li id={readyId(done.merge_id ?? done.agent_id)} tabIndex={-1} aria-label={`${who}: ${what}`}>
      <button
        type="button"
        className="work-row work-fold"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={onPick}
      >
        <Line
          stands={stands}
          word={word}
          who={who}
          what={what}
          under={<DoneUnder done={done} />}
          end={<span className={tag}>{word}</span>}
        />
      </button>
      {open && (
        <div id={id} className="work-body">
          <DoneBody {...of} />
        </div>
      )}
    </li>
  )
}

const MOST = 5 // rows shown before "Show all", beside those that wait for you

/** What finished in the project: what still stands on its branch first, then the last week's. `cardOf`: such a one's card;
 *  `waits`: whether it waits for you. */
export function Finished(props: {
  projectId: string
  work: Pick<Work, 'finished' | 'more' | 'waiting_more'>
  cardOf: (mergeId: string) => ReactNode
  waits: (mergeId: string) => boolean
  onOpen: OpenWork
}) {
  const { projectId, cardOf, waits, onOpen } = props
  const { finished, more, waiting_more: left } = props.work
  const id = useId()
  const [all, setAll] = useState(false)
  const [picked, setPicked] = useState<Record<string, boolean>>({})
  const most = finished.filter(standing).length + MOST
  // (One you opened stays, however many finish after it: it went out from under your eyes.)
  const shown = finished.filter((done, i) => all || i < most || picked[done.agent_id])
  return (
    <section className="work-part" aria-labelledby={id}>
      <h3 id={id}>
        Finished <span className="muted">last 7 days</span>
      </h3>
      {finished.length === 0 ? (
        <p className="muted">No agent finished in the last 7 days.</p>
      ) : (
        <ul className="work-rows">
          {shown.map(done => {
            const yours = standing(done) && done.merge_id !== null && waits(done.merge_id)
            // (Open from the start where it waits for you.)
            const open = picked[done.agent_id] ?? yours
            return (
              <DoneRow
                key={done.agent_id}
                projectId={projectId}
                done={done}
                waits={yours}
                open={open}
                onPick={() => setPicked(was => ({ ...was, [done.agent_id]: !open }))}
                card={standing(done) && done.merge_id ? cardOf(done.merge_id) : null}
                onOpen={onOpen}
              />
            )
          })}
        </ul>
      )}
      {left > 0 && <p className="muted">And {left} more on their branches, in their chats.</p>}
      {finished.length > shown.length && (
        <button type="button" className="usage-open" onClick={() => setAll(true)}>
          Show all {finished.length}
          {more && ', the newest'}
        </button>
      )}
    </section>
  )
}
