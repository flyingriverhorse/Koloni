import { CaretDown, CaretRight, CaretUp, CheckCircle, Circle, CircleNotch } from '@phosphor-icons/react'
import { type KeyboardEvent, useId, useLayoutEffect, useRef, useState } from 'react'
import { titleOf } from '../agents/agentStatus'
import { useNow } from '../agents/useNow'
import type { Agent } from '../api/types'
import { took } from '../canvas/timeline'
import type { ConvState } from '../state/applyEvent'
import { type Step, type StepList, doneOf, pinnedSteps, workersOf } from './stepList'

/** `turns`: somebody is at work on it right now; else its step stands still, not done yet. */
function Mark({ status, turns = false }: { status: Step['status']; turns?: boolean }) {
  if (status === 'completed')
    return <CheckCircle size={16} weight="fill" className="step-mark step-mark-done" aria-hidden />
  return turns && status === 'inProgress' ? (
    <CircleNotch size={16} weight="bold" className="step-mark spin" aria-hidden />
  ) : (
    <Circle size={16} className="step-mark" aria-hidden />
  )
}

/** What a step says beside its mark: to who cannot see it - and, left open once the work is over, to everybody: the
 *  Orchestrator did not tick it, whether it was done nobody can say. */
function Said({ status, turns, over }: { status: Step['status']; turns: boolean; over: boolean }) {
  if (over && status !== 'completed') return <em>not ticked</em>
  const said = status === 'completed' ? 'done' : status === 'inProgress' && turns ? 'at work on it' : 'not done yet'
  return <span className="visually-hidden">{said}</span>
}

function Steps({ list: { steps, turns, look } }: { list: StepList }) {
  return (
    <ol className={turns ? 'steps-turn' : undefined}>
      {steps.map((step, index) => (
        <li key={index} className={`step-${step.status}`}>
          <Mark status={step.status} turns={turns} />
          <span>{step.step}</span>
          <Said status={step.status} turns={turns} over={look !== 'working'} />
        </li>
      ))}
    </ol>
  )
}

/** Who is at work and for how long, from KOLONİ's record: which step an agent is at is on no record, so none is named beside a step. */
function Workers({ agents }: { agents: Agent[] }) {
  const now = useNow(1000)
  return agents.map((one, index) => (
    <span key={one.id}>
      {index > 0 && ', '}
      {titleOf(one.name || one.role_name)}
      {/* (its time ticks: not read out again each second) */}
      {one.started_at && <span aria-hidden> · {took(now - Date.parse(one.started_at))}</span>}
    </span>
  ))
}

/** A request's steps at their place in its answer: one quiet line that opens (0.2.3). Over, it names those not ticked. */
export function StepsCard({ list }: { list: StepList }) {
  const { steps, look } = list
  const count = `${doneOf(steps)} of ${steps.length}`
  const over = `${count} steps ${doneOf(steps) === steps.length ? 'done' : 'ticked'}`
  const line = { working: `Steps · ${count} done`, stopped: `Stopped · ${over}`, over }
  const left = look === 'working' ? [] : steps.filter(step => step.status !== 'completed')
  return (
    <details className="step-list">
      <summary>
        <Mark status={doneOf(steps) === steps.length ? 'completed' : 'pending'} />
        <span>
          {line[look]}
          {left.length > 0 && <small>Not ticked: {left.map(step => step.step).join(' · ')}</small>}
        </span>
        <CaretRight size={12} className="turn-steps-caret" aria-hidden />
      </summary>
      <Steps list={list} />
    </details>
  )
}

/**
 * The steps of the newest request at work, in one line over the message box however far the chat is scrolled: how many
 * are done, the step at work, who is at work and since when. Closed at first; it opens upwards, over the chat.
 */
export function StepsLine({ conv }: { conv: ConvState | null }) {
  // Open or closed, by the chat's id, while the page is open.
  const [opened, setOpened] = useState<Record<string, boolean>>({})
  const list = conv && pinnedSteps(conv)
  if (!list) return null
  const chat = conv.conversation.id
  return (
    <Line
      list={list}
      workers={workersOf(conv, list)}
      open={opened[chat] ?? false}
      onOpen={to => setOpened(was => ({ ...was, [chat]: to }))}
    />
  )
}

interface LineProps {
  list: StepList
  workers: Agent[]
  open: boolean
  onOpen: (to: boolean) => void
}

function Line({ list, workers, open, onOpen }: LineProps) {
  const id = useId()
  const line = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const { steps, turns } = list
  const at = steps.find(step => step.status === 'inProgress')
  // Gone with the focus in it, the focus goes on into the message box.
  useLayoutEffect(() => {
    const drawn = line.current
    const chat = drawn?.closest('.chat')
    return () => {
      if (drawn?.contains(document.activeElement)) chat?.querySelector<HTMLElement>('.composer-input')?.focus()
    }
  }, [])
  function onKeyDown(event: KeyboardEvent) {
    if (event.key !== 'Escape' || !open) return
    event.stopPropagation() // (the line's: the chat stays open)
    onOpen(false)
    button.current?.focus()
  }
  return (
    <div ref={line} className="steps-line" onKeyDown={onKeyDown}>
      <button ref={button} type="button" aria-expanded={open} aria-controls={id} onClick={() => onOpen(!open)}>
        <Mark status={doneOf(steps) === steps.length ? 'completed' : (at?.status ?? 'pending')} turns={turns} />
        <span className="steps-line-count">
          <span className="visually-hidden">Steps: </span>
          {doneOf(steps)} of {steps.length} done
        </span>
        <span className="steps-line-step">{at?.step}</span>
        <span className="steps-line-who">
          <Workers agents={workers} />
        </span>
        {open ? <CaretDown size={12} aria-hidden /> : <CaretUp size={12} aria-hidden />}
      </button>
      {open && (
        // (it scrolls: a keyboard's user has to reach it)
        <section id={id} className="steps-line-list" aria-label="Steps" tabIndex={0}>
          <Steps list={list} />
        </section>
      )}
    </div>
  )
}
