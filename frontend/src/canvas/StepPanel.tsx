import { X } from '@phosphor-icons/react'
import { useLayoutEffect, useRef, useState } from 'react'
import { ChosenBy } from '../agents/AgentDetails'
import { PanelQuestion } from '../chat/AskCard'
import { AT_WORK } from '../agents/agentStatus'
import { Found } from '../agents/Found'
import { looksOf } from '../agents/foundLooks'
import { FoundMark } from '../agents/FoundMark'
import { foundState } from '../agents/foundWords'
import { agentWhere } from '../agents/AgentWindow'
import type { Agent } from '../api/types'
import { appendDraft } from '../chat/askAbout'
import { Markdown } from '../chat/Markdown'
import { InspectorFrame } from '../inspector/Inspector'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { clock } from '../views/views'
import { StopAndMessage } from './agentStop'
import { type GraphNode, findingsOf } from './deriveGraph'
import { holdsOf, stood } from './bestWay'
import { type StepDetails, stepDetails, takenUp } from './planMap'
import { Took } from './PlanNodes'
import { Bubble, SAID_LINES } from './SaidBox'
import { SharedRows } from './SharedNode'
import type { SharedData } from './sharedColumn'
import { decisionWords, filesOf, nameOf, soFar, sourceName } from './stepRecord'
import './stepPanel.css'

interface Props {
  state: ConvState | null
  node?: GraphNode
  onSelect(id: string | null): void
  onMemory?(): void
}

type Details = { state: ConvState; details: StepDetails }

function Files({ state, agents, tried = false }: { state: ConvState; agents: Agent[]; tried?: boolean }) {
  const files = filesOf(state, agents, tried)
  if (!files.length) return null
  return (
    <section>
      <h3>Files</h3>
      {files.map(({ path, additions, deletions, copy }) => (
        <button
          type="button"
          className="step-file mono"
          key={path}
          onClick={() => useApp.getState().openFiles(copy ? `copy:${copy}/${path}` : path)}
        >
          <span>{path}</span>
          {additions != null && <span style={{ color: 'var(--ok)' }}>+{additions}</span>}
          {deletions != null && <span style={{ color: 'var(--del)' }}>−{deletions}</span>}
        </button>
      ))}
    </section>
  )
}

function Who({ state, agent }: { state: ConvState; agent: Agent }) {
  const on = agentWhere(state, agent)
  const running = AT_WORK.has(agent.status)
  return (
    <div>
      <p>
        <b>{nameOf(agent)}</b>
        {on && `, ${on}`}
        {agent.started_at && (running || agent.ended_at) && (
          <>
            , <Took since={agent.started_at} until={running ? null : agent.ended_at} />
          </>
        )}
        <span className="muted">
          <ChosenBy state={state} agent={agent} />
        </span>
      </p>
      <Found state={state} agent={agent} />
    </div>
  )
}

/** One that did something for the step and is on another now. */
const WentOn = ({ one }: { one: StepDetails['box']['gone'][number] }) => (
  <p>
    <b>{one.name}</b>, went on with step {one.to}
    {one.line && (
      <>
        : {one.found && <FoundMark look={one.found} />}
        {one.line}
      </>
    )}
  </p>
)

/** What was handed to one of the step's agents, each as it stands now. */
function Handed({ state, message }: { state: ConvState; message: StepDetails['findings'][number] }) {
  const by = sourceName(state, message.from_agent_id)
  const finder = state.agents.find(one => one.id === message.from_agent_id)
  const looks = finder ? looksOf(state, finder) : []
  const markOf = (what: string) => {
    for (const look of [...looks].reverse()) {
      const one = look.findings.find(f => f.what === what)
      if (one) return <FoundMark look={foundState([one], look).look} />
    }
    return null
  }
  const found = findingsOf(message.content)
  return (
    <section>
      <h3>{by ? `What the ${by} found` : 'Findings'}</h3>
      {found.length ? (
        <ul>
          {found.map((one, i) => (
            <li key={i}>
              {markOf(one)}
              <div className="markdown">
                <Markdown written>{one}</Markdown>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p>{message.content}</p>
      )}
    </section>
  )
}

function Way({ state, way }: { state: ConvState; way: StepDetails['ways'][number] }) {
  const { line, cards, taken, tried, origin } = way
  const decision = taken ?? cards.find(card => card.status === 'discarded')
  const holds = holdsOf(tried, !!taken)
  const words = (taken && tried?.why) || (decision && decisionWords(state, decision, origin.name))
  return (
    <section className="step-way">
      <h3>
        Round {origin.try_round}
        {tried?.rounds && tried.rounds > 1 ? ` of ${tried.rounds}` : ''}
      </h3>
      {line.map(one => (
        <Who key={one.id} state={state} agent={one} />
      ))}
      {stood(tried, 'now').map(({ what, value }) => {
        const was = way.before.find(one => one.what === what)
        return (
          <p key={what}>
            {what}: {value}
            {was && `, before ${was.value}`}
          </p>
        )
      })}
      {holds && <p>{holds.whole}</p>}
      {holds?.misses.map(miss => (
        <p key={miss}>Not: {miss}</p>
      ))}
      {taken && <b className="step-taken">Taken{taken.taken?.by === 'orchestrator' && ' by the Orchestrator'}</b>}
      {words && <p>Orchestrator · {words}</p>}
      {decision?.taken?.said && (
        <p>
          The Orchestrator quoted <q>{decision.taken.said}</q>
        </p>
      )}
      <Files state={state} agents={line} tried />
    </section>
  )
}

function whyHead({ step, round, ways }: StepDetails) {
  if (step.status === 'left_out') return 'Why it was left out'
  if (step.added) return 'Why it was added'
  if (round) return 'Why it went back'
  return ways.length ? 'Why several ways' : 'Why'
}

function plannedFor({ step, orchestrator, box, agents }: StepDetails) {
  if (agents.length || box.look === 'out' || !step.who) return null
  if (orchestrator && (box.look === 'done' || box.running)) return 'The Orchestrator itself'
  return `Meant for ${orchestrator ? 'the Orchestrator' : step.who}. That can change.`
}

function Work({ state, details }: Details) {
  const { step, agents, ways, waits, box } = details
  const other = agents.filter(a => !ways.some(w => w.line.includes(a)))
  const intended = plannedFor(details)
  return (
    <>
      {step.why && (
        <section>
          <h3>{whyHead(details)}</h3>
          <p>{step.why}</p>
        </section>
      )}
      {(intended || agents.length > 0 || box.gone.length > 0) && (
        <section>
          <h3>Who</h3>
          {intended && <p>{intended}</p>}
          {box.gone.map(one => (
            <WentOn key={one.id} one={one} />
          ))}
          {other.map(agent => (
            <Who key={agent.id} state={state} agent={agent} />
          ))}
          {ways.map(way => (
            <Way key={way.agent.id} state={state} way={way} />
          ))}
          {box.look === 'done' && ways.length > 1 && !ways.some(way => way.taken) && <p>None taken</p>}
        </section>
      )}
      {box.look === 'wait' && waits.length > 0 && (
        <section>
          <h3>Waits for</h3>
          {waits.map(one => (
            <p key={one.n}>
              {one.n}. {one.step}
            </p>
          ))}
        </section>
      )}
      {details.findings.map(message => (
        <Handed key={message.id} state={state} message={message} />
      ))}
      <Files state={state} agents={other} />
    </>
  )
}

/** What its agents noted, remembered and made: on a map no cards of their own. */
function Noted({ shared, onMemory }: { shared: SharedData[]; onMemory?(): void }) {
  const [all, setAll] = useState(false)
  if (!shared.length) return null
  return (
    <section className="step-noted">
      <h3>Noted and made</h3>
      {shared.map((card, i) => (
        <div key={i}>
          <SharedRows
            data={all && card.all ? { ...card, rows: card.all } : card}
            onMemory={onMemory}
            onMore={() => setAll(!all)}
          />
        </div>
      ))}
    </section>
  )
}

/** What its agents and the Orchestrator said to each other, the task and the report too: the map draws no lines for it. */
function Said({ state, details: { agents } }: Details) {
  const its = new Set(agents.map(agent => agent.id))
  const said = state.channelMessages
    .filter(m => m.kind !== 'findings' && (its.has(m.from_agent_id) || its.has(m.to_agent_id)))
    .slice(-SAID_LINES)
  if (!said.length) return null
  const name = (id: string) => sourceName(state, id) ?? 'An agent'
  return (
    <section>
      <h3>What was said</h3>
      <ol className="step-said">
        {said.map(m => (
          <Bubble
            key={m.id}
            message={m}
            from={name(m.from_agent_id)}
            to={name(m.to_agent_id)}
            both
            colour="var(--accent)"
            right={!its.has(m.from_agent_id)}
          />
        ))}
      </ol>
    </section>
  )
}

function Log({ state, details }: Details) {
  const events = soFar(state, details)
  if (!events.length) return null
  return (
    <section>
      <h3>So far</h3>
      <ol>
        {events.map(({ at, words }, i) => (
          <li key={i}>
            <time dateTime={at}>{clock(at)}</time>
            <span>{words}</span>
          </li>
        ))}
      </ol>
    </section>
  )
}

function Requests({ state, details: { box } }: Details) {
  const step = `step ${box.n}`
  const ask = (label: string, words: string) => (
    <button
      className="btn btn-small"
      type="button"
      onClick={() => appendDraft(`${words} ("${box.name}"): `, state.conversation.id)}
    >
      {label}
    </button>
  )
  if (box.look === 'done') return ask('Do it again', `Do ${step} again`)
  if (box.look === 'out') return ask('Do it after all', `Do ${step} after all`)
  if (box.look !== 'wait') return null
  return (
    <>
      {ask('Change it', `Change ${step}`)}
      {ask('Leave it out', `Leave ${step} out of the plan`)}
    </>
  )
}

function Actions({ details, onSelect }: { details: StepDetails; onSelect: Props['onSelect'] }) {
  return details.agents.map(agent => {
    const working = AT_WORK.has(agent.status)
    if (!working && agent.status !== 'completed' && !agent.report) return null
    const name = nameOf(agent)
    return (
      <div key={agent.id} className="step-buttons">
        <button type="button" className="btn btn-small" onClick={() => onSelect(`agent:${agent.id}`)}>
          {working ? `Open ${name}` : `${name}’s report`}
        </button>
        {working && <StopAndMessage agentId={agent.id} name={name} panel />}
      </div>
    )
  })
}

const labels = {
  wait: 'Not started',
  begun: 'Begun',
  run: 'At work',
  asks: 'Waits for you',
  done: 'Done',
  out: 'Left out',
}

function statusOf({ box, step, round, agents, ways }: StepDetails) {
  if (box.lost || box.look === 'begun' || (box.look === 'wait' && agents.length)) return box.line
  const status = step.status === 'left_out' && box.running ? 'Left out · ' : ''
  const again = round ? ` · ${ways.length ? takenUp(round) : `Round ${round + 1}`}` : ''
  return status + labels[box.look] + again + (step.added ? ' · Added on the way' : '')
}

export function StepPanel({ state, node, onSelect, onMemory }: Props) {
  const panel = useRef<HTMLElement>(null)
  const open = node?.kind === 'step'
  function close() {
    onSelect(null)
    if (node) document.getElementById(node.id)?.focus({ preventScroll: true })
  }
  useLayoutEffect(() => {
    panel.current?.focus({ preventScroll: true })
  }, [node?.id])
  if (!open || !state) return null
  const details = stepDetails(state, node)
  const { box, questions } = details
  return (
    <InspectorFrame
      id="step-panel"
      aside={panel}
      onClose={close}
      tabIndex={-1}
      aria-labelledby="step-title"
      className="step-panel"
    >
      <div className="insp-body">
        <header>
          <div>
            <h2 id="step-title">
              {box.n}. {box.name}
            </h2>
            <b className={`step-state-${box.look}`}>{statusOf(details)}</b>
          </div>
          <button type="button" aria-label="Close" className="icon-btn" onClick={close}>
            <X size={15} />
          </button>
        </header>
        {questions.map(q => (
          <PanelQuestion key={q.id} conv={state} question={q} onAnswer={useApp.getState().answerQuestion} />
        ))}
        <Work state={state} details={details} />
        <Noted shared={box.shared} onMemory={onMemory} />
        <Said state={state} details={details} />
        <Log state={state} details={details} />
        <footer>
          <Actions details={details} onSelect={onSelect} />
          <Requests state={state} details={details} />
        </footer>
      </div>
    </InspectorFrame>
  )
}
