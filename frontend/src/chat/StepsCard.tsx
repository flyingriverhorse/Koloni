import { CaretRight, CheckCircle, Circle, CircleNotch } from '@phosphor-icons/react'
import { titleOf } from '../agents/agentStatus'
import { useNow } from '../agents/useNow'
import type { Agent } from '../api/types'
import { took } from '../canvas/timeline'
import type { Step, StepList } from './stepList'

/** What a step says to who cannot see its mark - and, where the work stopped, to everybody. */
const SAID: Record<Step['status'], string> = {
  completed: 'done',
  inProgress: 'not finished',
  pending: 'not started',
}

function Mark({ status, spins = false }: { status: Step['status']; spins?: boolean }) {
  if (status === 'completed')
    return <CheckCircle size={16} weight="fill" className="step-mark step-mark-done" aria-hidden />
  return spins && status === 'inProgress' ? (
    <CircleNotch size={16} weight="bold" className="step-mark spin" aria-hidden />
  ) : (
    <Circle size={16} className="step-mark" aria-hidden />
  )
}

function Steps({ steps, look }: Pick<StepList, 'steps' | 'look'>) {
  return (
    <ol>
      {steps.map((step, index) => (
        <li key={index} className={`step-${step.status}`}>
          <Mark status={step.status} spins={look === 'working'} />
          <span>{step.step}</span>
          {look === 'stopped' && step.status !== 'completed' ? (
            <em>{SAID[step.status]}</em>
          ) : (
            <span className="visually-hidden">
              {look === 'working' && step.status === 'inProgress' ? 'at work on it' : SAID[step.status]}
            </span>
          )}
        </li>
      ))}
    </ol>
  )
}

/** The request's agents at work and for how long, from KOLONİ's record: which step an agent is at is on no record, so none is named beside a step. */
function AtWork({ agents }: { agents: Agent[] }) {
  const now = useNow(1000)
  const said = agents.map(one => {
    const name = titleOf(one.name || one.role_name)
    return one.started_at ? `${name} · ${took(now - Date.parse(one.started_at))}` : name
  })
  return <div className="step-list-who">At work: {said.join(', ')}</div>
}

/** The steps the Orchestrator set itself for a job, in its answer (0.2.3): its words and marks, its last list whole. `agents`: the request's at work. */
export function StepsCard({ list: { steps, look }, agents }: { list: StepList; agents: Agent[] }) {
  const done = steps.filter(step => step.status === 'completed').length
  if (look === 'line')
    return (
      <details className="step-list">
        <summary>
          <Mark status={done === steps.length ? 'completed' : 'pending'} />
          <span>
            {done} of {steps.length} steps done
          </span>
          <CaretRight size={12} className="turn-steps-caret" aria-hidden />
        </summary>
        <Steps steps={steps} look={look} />
      </details>
    )
  const title = look === 'stopped' ? 'Stopped' : 'Steps'
  return (
    <section className={`step-list step-list-${look}`} aria-label={title}>
      <div className="step-list-head">
        <b>{title}</b>
        <span>
          {done} of {steps.length} done
        </span>
      </div>
      <div className="step-list-bar" aria-hidden>
        <i style={{ width: `${(100 * done) / steps.length}%` }} />
      </div>
      <Steps steps={steps} look={look} />
      {agents.length > 0 && <AtWork agents={agents} />}
    </section>
  )
}
