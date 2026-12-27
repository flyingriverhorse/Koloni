import { useEffect, useState } from 'react'
import { errorText } from '../api/client'
import type { Role, RoleJobs } from '../api/types'
import { ago } from '../memory/memoryText'
import { ranOn } from '../shell/modelName'
import { AGENT_STATUS } from './agentStatus'
import { jobLine } from './SpawnRow'

type Job = RoleJobs['jobs'][number]
/** How many are listed; all of them are on History. */
const LISTED = 5

/** A role's latest jobs, read again as the role or what is at work changes; undefined while read, words where that failed. */
export function useJobs(role: Role, onJobs: ((roleId: string) => Promise<RoleJobs>) | undefined, working: number) {
  const [jobs, setJobs] = useState<RoleJobs | string>()
  useEffect(() => {
    let latest = true
    onJobs?.(role.id).then(
      read => latest && setJobs(read),
      err => latest && setJobs(errorText(err)),
    )
    return () => {
      latest = false
    }
  }, [onJobs, role.id, working])
  return jobs
}

/** Why it ran on that model, as the record has it: the reason given, or that there is none. */
const whyOf = (job: Job) =>
  job.chosen_why ?? (job.chosen ? 'Its opener chose the model and gave no reason.' : 'No model was named for the job.')

function JobRow({ job, onOpenConversation }: { job: Job; onOpenConversation?: (id: string) => void }) {
  const [word, color] = AGENT_STATUS[job.status]
  const line = jobLine(job) || 'No task on record'
  const on = ranOn(job.provider_name, job.model_id, null, job.effort) || 'Model not on record'
  return (
    <li className="ag-job">
      <div>
        {onOpenConversation ? (
          <button
            type="button"
            className="link-btn"
            title={`Open the chat “${job.conversation_title}”`}
            onClick={() => onOpenConversation(job.conversation_id)}
          >
            {line}
          </button>
        ) : (
          <span>{line}</span>
        )}
        <em style={{ color }}>{word}</em>
      </div>
      <p className="muted">
        {on}, {ago(job.created_at, Date.now())}. {whyOf(job)}
      </p>
    </li>
  )
}

/** What a role did last, from the record as it is: each job, the model it ran on, how hard that thought, and why it. */
export function Lately({
  jobs,
  onHistory,
  onOpenConversation,
}: {
  jobs: RoleJobs | string | undefined
  onHistory: () => void
  onOpenConversation?: (conversationId: string) => void
}) {
  if (jobs === undefined) return <p className="muted">Reading the record…</p>
  if (typeof jobs === 'string')
    return (
      <p role="alert" className="alert">
        Its latest jobs could not be read: {jobs}
      </p>
    )
  const { jobs: opened, failed } = jobs.days30
  return (
    <>
      <p className="muted">
        {opened
          ? `${opened} agent${opened === 1 ? '' : 's'} in the last 30 days, ${failed || 'none'} failed.`
          : 'No agent of this role was opened in the last 30 days.'}
      </p>
      {jobs.jobs.length > 0 && (
        <ul className="ag-jobs">
          {jobs.jobs.slice(0, LISTED).map(job => (
            <JobRow key={job.id} job={job} onOpenConversation={onOpenConversation} />
          ))}
        </ul>
      )}
      <button type="button" className="link-btn" onClick={onHistory}>
        All its work, and its record by model
      </button>
    </>
  )
}
