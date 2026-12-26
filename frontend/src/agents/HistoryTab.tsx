import { type CSSProperties, useCallback, useState } from 'react'
import type { Category, RecordRow, Role, RolesHistory } from '../api/types'
import { modelName } from '../shell/modelName'
import { kindColour } from './chart'
import { RecordByModel } from './RecordByModel'
import { RoleFace } from './RoleFace'
import { useRead } from './useRead'

type Count = RolesHistory['roles'][number]
/** How a job ended, in the bars' three colours: the record's word, said plainly. */
const ENDED: Record<string, [string, string]> = {
  completed: ['done', 'done'],
  failed: ['failed', 'failed'],
  cancelled: ['stopped', 'failed'],
  interrupted: ['interrupted', 'failed'],
}
const ENDS = ['done', 'failed', 'running'] as const
const total = (one: Count) => one.done + one.failed + one.running
const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`

/** Done of those that ended, as a whole per cent; null where none has ended. */
function donePart(rows: Count[]) {
  const done = rows.reduce((n, one) => n + one.done, 0)
  const ended = done + rows.reduce((n, one) => n + one.failed, 0)
  return ended ? Math.round((done / ended) * 100) : null
}

/** One role's bar, as long as its jobs beside the most any had, split by how they ended; pressed, its jobs and record. */
function Bar({
  one,
  most,
  face,
  colour,
  chosen,
  onPick,
}: {
  one: Count
  most: number
  face?: Role
  colour?: string
  chosen: boolean
  onPick: () => void
}) {
  const part = donePart([one])
  return (
    <button
      id={rowId(one.name)}
      type="button"
      className="ag-hrow"
      aria-pressed={chosen}
      aria-label={`${one.name}: ${plural(total(one), 'job')}, ${one.done} done, ${one.failed} failed or stopped, ${one.running} in progress`}
      onClick={onPick}
    >
      <span className="ag-hrow-name" style={{ '--c': colour ?? 'var(--muted)' } as CSSProperties}>
        {face && <RoleFace role={face} size={18} />}
        {one.name}
      </span>
      <span className="ag-hbar">
        {ENDS.map(
          end =>
            one[end] > 0 && <i key={end} className={`ag-${end}`} style={{ width: `${(one[end] / most) * 100}%` }} />,
        )}
      </span>
      <span className="muted">
        {plural(total(one), 'job')}
        {part !== null && `, ${part}%`}
      </span>
    </button>
  )
}
const rowId = (name: string) => `agents-history-${name}`

/** The jobs, newest first: when, which role, in which chat, on which model, how it ended. */
function Jobs({
  history,
  role,
  onRole,
  onOpenConversation,
}: {
  history: RolesHistory
  role: string
  onRole: (name: string) => void
  onOpenConversation?: (conversationId: string) => void
}) {
  const [failed, setFailed] = useState(false)
  const jobs = history.jobs.filter(
    job => (!role || job.role_name === role) && (!failed || ENDED[job.status]?.[1] === 'failed'),
  )
  return (
    <section aria-label="Jobs">
      <div className="ag-jobs-head">
        <h3>{role ? `Jobs of the ${role}` : 'Jobs'}</h3>
        {role && (
          <button type="button" className="link-btn" onClick={() => onRole('')}>
            Every role
          </button>
        )}
        <label className="choice">
          <input type="checkbox" checked={failed} onChange={e => setFailed(e.target.checked)} />
          Failed only
        </label>
      </div>
      {jobs.length === 0 ? (
        <p className="muted">No job like that in these days.</p>
      ) : (
        <div className="tools-table">
          <table className="usage-table">
            <thead>
              <tr>
                {['When', 'Role', 'Chat', 'Model', 'Ended'].map(one => (
                  <th key={one} scope="col">
                    {one}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {jobs.map(job => {
                const [word, end] = ENDED[job.status] ?? ['in progress', 'running']
                return (
                  <tr key={job.id}>
                    <td className="muted">{new Date(job.created_at).toLocaleString()}</td>
                    <td>{job.role_name}</td>
                    <td>
                      {onOpenConversation ? (
                        <button
                          type="button"
                          className="link-btn"
                          onClick={() => onOpenConversation(job.conversation_id)}
                        >
                          {job.conversation_title}
                        </button>
                      ) : (
                        job.conversation_title
                      )}
                    </td>
                    <td>{job.model_id ? modelName(job.model_id) : (job.provider_name ?? 'unknown')}</td>
                    <td className={`ag-end-${end}`}>{word}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      {/* shortcut: the newest jobs_limit jobs of the period are listed (the bars count them all); page them if more are wanted. */}
      {history.jobs.length === history.jobs_limit && (
        <p className="muted">The newest {history.jobs_limit} jobs are listed; the bars count them all.</p>
      )}
    </section>
  )
}

/** The totals, a bar for each role, and what the bars' colours say. */
function Totals({
  history,
  roles,
  categories,
  role,
  onRole,
}: Pick<Props, 'roles' | 'categories' | 'role' | 'onRole'> & {
  history: RolesHistory
}) {
  const opened = history.roles.reduce((n, one) => n + total(one), 0)
  const part = donePart(history.roles)
  const most = Math.max(1, ...history.roles.map(total))
  return (
    <>
      <p className="ag-totals">
        {opened
          ? `${plural(opened, 'agent')} opened${part === null ? '' : `, ${part}% ended done`}`
          : 'No agent was opened in these days'}
      </p>
      <p className="muted">
        {opened === 0 && 'What the roles do is kept here: when, in which chat, on which model, and how it ended. '}
        {history.lead_turns > 0 && `The Orchestrator gave ${plural(history.lead_turns, 'answer')} in the same days.`}
      </p>
      {opened > 0 && (
        <>
          <div role="group" aria-label="Roles by their jobs" className="ag-hrows">
            {history.roles.map(one => {
              const its = roles.find(known => known.name === one.name)
              return (
                <Bar
                  key={one.name}
                  one={one}
                  most={most}
                  face={its}
                  colour={its && kindColour(categories, its.kind)}
                  chosen={role === one.name}
                  onPick={() => onRole(role === one.name ? '' : one.name)}
                />
              )
            })}
          </div>
          <p className="muted ag-hkey" aria-hidden="true">
            <i className="ag-done" /> done <i className="ag-failed" /> failed or stopped <i className="ag-running" /> in
            progress
          </p>
        </>
      )}
    </>
  )
}

interface Props {
  days: number
  /** The record of these days (`/roles/history`). Throws ApiError. */
  onHistory?: (days: number) => Promise<RolesHistory>
  roles: Role[]
  categories: Category[]
  /** The role picked, by its name; "" for every one. */
  role: string
  onRole: (name: string) => void
  /** What was measured of the agents that ended in the last 30 days; words where it could not be read. */
  record: RecordRow[] | string
  onOpenConversation?: (conversationId: string) => void
  onOpenRole: (roleId: string) => void
}

/** What the roles did, from the record as it is: totals, a bar each, the jobs; a role picked, its record by model at the
 *  right. A turn's own Lead is no role's job. */
export function HistoryTab(props: Props) {
  const { days, onHistory, roles, role, onRole, record, onOpenConversation, onOpenRole } = props
  const [again, setAgain] = useState(0)
  const ofDays = useCallback(() => onHistory!(days), [onHistory, days])
  const read = useRead(onHistory && ofDays, again)
  const history = typeof read === 'string' ? null : read
  const its = roles.find(one => one.name === role)
  return (
    <>
      <div className="ag-history">
        {typeof read === 'string' && (
          <p role="alert" className="alert">
            The history could not be read: {read}{' '}
            <button type="button" className="link-btn" onClick={() => setAgain(n => n + 1)}>
              Read again
            </button>
          </p>
        )}
        {read === null && <p className="muted">Reading the record…</p>}
        {history && (
          <>
            <Totals {...props} history={history} />
            {history.jobs.length > 0 && (
              <Jobs history={history} role={role} onRole={onRole} onOpenConversation={onOpenConversation} />
            )}
          </>
        )}
      </div>
      <aside className="ag-read" aria-label="A role’s record" tabIndex={-1}>
        {role ? (
          <>
            <button
              type="button"
              className="link-btn ag-back"
              onClick={() => document.getElementById(rowId(role))?.focus()}
            >
              Back to the list
            </button>
            <h2>{role}</h2>
            <RecordByModel role={role} record={record} />
            {its && (
              <button type="button" className="btn" onClick={() => onOpenRole(its.id)}>
                Open the role
              </button>
            )}
          </>
        ) : (
          <>
            <h2>What they did</h2>
            <p className="muted">
              {history?.roles.length
                ? 'Pick a role to read its record: each model it ran on, how it ended, and what it cost.'
                : 'Send a message in a chat. When the Orchestrator opens a role, its work comes here.'}
            </p>
          </>
        )}
      </aside>
    </>
  )
}
