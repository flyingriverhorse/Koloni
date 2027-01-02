import { Check, Circle, Robot, X } from '@phosphor-icons/react'
import { Handle, type Node, type NodeProps, Position } from '@xyflow/react'
import { type CSSProperties, type ReactNode, useContext } from 'react'
import { FoundList } from '../agents/FoundList'
import { FoundMark } from '../agents/FoundMark'
import { FEW, outcomes, tight } from '../agents/foundWords'
import { begun } from '../agents/liveLine'
import { useNow } from '../agents/useNow'
import { type Holds, agentTop, saidOf, told } from './bestWay'
import { BACK, BACK_NEXT } from './planLayout'
import { type GoalData, type StepData, type StepLook, type Worker } from './planMap'
import { took } from './timeline'
import { NodeActions } from './toggleGroup'
import type { Gone } from './wentOn'

/** How a step stands, to who cannot see its frame. */
const LOOKS: Record<StepLook, string> = {
  wait: 'waits',
  begun: 'begun',
  run: 'at work',
  asks: 'waits for you',
  done: 'done',
  out: 'left out',
}

/** Where a map's lines are held; they run by the layout's own corners. */
export const Doors = () => (
  <>
    <Handle type="target" position={Position.Top} isConnectable={false} className="found-handle" />
    <Handle type="source" position={Position.Bottom} isConnectable={false} className="found-handle" />
  </>
)

/** For how long its agent has worked, or did. */
export function Took({ since, until }: { since: string; until: string | null }) {
  const now = useNow(1000)
  return <span className="step-time">{took((until ? Date.parse(until) : now) - Date.parse(since))}</span>
}

/** How far over a box the line it hangs on begins: at the foot of the one it hangs under, or at the last beside it. */
export function hangsFrom(team: Worker[], at: number): number {
  const beside = team.findLastIndex((one, i) => i < at && one.under <= team[at].under)
  return beside < 0 || team[beside].under < team[at].under ? 10 : agentTop(team, at) - agentTop(team, beside) - 22
}

/** How many letters of what was found an agent's box has room for (canvas.css `.step-found`). */
const ROOM = 40

/** What is cut off, and why some of what was found was left. */
const titled = (words: string, whys?: string) => (whys ? `${words}\n${whys}` : words)

const wayClass = ({ way }: Worker) => (way ? ` way${way.taken ? ' way-taken' : way.left ? ' way-left' : ''}` : '')

const HoldsOf = ({ short, whole, misses }: Holds) => (
  <span className="way-holds" title={`${whole}.${misses.length ? ` Not: ${misses.join('; ')}` : ''}`}>
    {short}
    <span className="visually-hidden"> hold</span>
  </span>
)

/** What was found, in one line of its box: without how many it was, where that has no room. */
const fitted = (line: string) => (tight(line, ROOM).length > ROOM ? outcomes(line) : tight(line, ROOM))

/** What it does now or came to: what it found, with its mark; and, at work, what it did before that. */
function Line({ line, before, found, looks, whys, look, since }: Worker) {
  const now = useNow(1000)
  const said = look === 'run' ? begun(line, now, since) : line
  return (
    <>
      <span
        className={`step-said${found ? ' step-found' : ''}`}
        title={titled(looks ? `${said}\n${looks}` : said, whys)}
      >
        {found && <FoundMark look={found} />}
        {found ? fitted(line) : said}
      </span>
      {look === 'run' && (
        <span className="step-before" title={before ? `Before: ${before}` : undefined}>
          {before ? `before: ${before}` : 'nothing finished yet'}
        </span>
      )}
    </>
  )
}

/** An agent of a step, hanging under it or under the one of them that opened it - of those side by side, `at` its place:
 *  pressed, its window. */
export function StepAgent({ agent, up, at }: { agent: Worker; up: number; at?: CSSProperties }) {
  const { openAgent } = useContext(NodeActions)
  const { way } = agent
  return (
    <button
      type="button"
      className={`step-agent step-agent-${agent.look}${at && !agent.under ? ' step-agent-top' : ''}${wayClass(agent)}`}
      style={{ '--up': `${up}px`, '--under': agent.under, ...at } as CSSProperties}
      onClick={event => {
        event.stopPropagation() // (not a press on the step)
        openAgent?.(agent.id)
      }}
      onDoubleClick={event => event.stopPropagation()}
    >
      <span className="step-agent-head">
        <Robot size={14} aria-hidden />
        <b>{agent.name}</b>
        {agent.model && (
          <span className="step-model" title={agent.model}>
            {agent.model}
          </span>
        )}
        {agent.since && <Took since={agent.since} until={agent.until} />}
        {way?.seen && (
          <span className="way-now" title={told(way.now).join('\n')}>
            <span className="visually-hidden">{way.seen.what}: </span>
            {way.seen.value}
          </span>
        )}
        {way?.holds && <HoldsOf {...way.holds} />}
      </span>
      {way?.what && (
        <span className="step-said way-what" title={way.what}>
          {way.what}
        </span>
      )}
      <Line {...agent} />
      {way?.taken && (
        <span className="step-said way-why" title={saidOf(way)}>
          {saidOf(way)}
        </span>
      )}
    </button>
  )
}

/**
 * What one of a step's agents found, back to the one that mends it: out of its box's side, along beside those between and in
 * at the other's - all to one on one line, how many of them at the box that found them. Those being mended now move, over
 * the rest; what is done with is grey, under them.
 */
function Back({ team, back }: Pick<StepData, 'team' | 'back'>) {
  const to = [...new Set(back.map(one => one.to))]
  const rowOf = (id: string) => team.findIndex(one => one.id === id)
  const topOf = (id: string) => agentTop(team, rowOf(id))
  const lines = back.map((one, i) => {
    const more = back.slice(0, i).filter(other => other.from === one.from).length
    const [out, into] = [topOf(one.from) + 45 - more * 16, topOf(one.to) + 21]
    const x = BACK + to.indexOf(one.to) * BACK_NEXT
    const turn = out > into ? -6 : 6
    const path = `M0 ${out}H${x - 6}q6 0 6 ${turn}V${into - turn}q0 ${turn} -6 ${turn}H7`
    return { ...one, out, into, path }
  })
  return (
    <>
      <svg className="step-back" aria-hidden>
        {[...lines]
          .sort((a, b) => Number(a.active) - Number(b.active) || Number(!a.past) - Number(!b.past))
          .map(({ from, to, active, past, path, into }) => (
            <g key={`${from}>${to}`} className={past && 'step-back-past'}>
              <path className="step-back-under" d={path} />
              <path className={active ? 'step-back-run' : undefined} d={path} />
              <path className="step-back-tip" d={`M1 ${into}l8 -4v8z`} />
            </g>
          ))}
      </svg>
      {lines.map(({ from, to, found, past, said, whys, out }) => {
        const words = `${past ?? said}, back to ${team[rowOf(to)].name}`
        return (
          <span
            key={`${from}>${to}`}
            className={`step-back-count${past ? ' edge-arc-past' : ''}`}
            style={{ top: out }}
            title={titled(words, whys)}
          >
            <span aria-hidden>{found}</span>
            <span className="visually-hidden">{words}</span>
          </span>
        )
      })}
    </>
  )
}

/** One that was on the step and works on another now: what it did here stays. */
const GoneRow = ({ one }: { one: Gone }) => (
  <span className="step-try" title={titled(`${one.line || 'No word of it'}. Went on with step ${one.to}`, one.whys)}>
    <Robot size={12} aria-hidden />
    <span className="step-gone-name">{one.name}</span>
    <span className="step-gone">
      {one.found && <FoundMark look={one.found} />}
      {one.short || one.line || `went on with step ${one.to}`}
    </span>
  </span>
)

function Mark({ n, look }: Pick<StepData, 'n' | 'look'>) {
  const icon: ReactNode =
    look === 'done' ? <Check size={13} aria-hidden /> : look === 'out' ? <X size={13} aria-hidden /> : null
  return (
    <span className="step-n">
      {icon ?? n}
      <span className="visually-hidden">
        {icon ? `Step ${n}` : ''}, {LOOKS[look]}:{' '}
      </span>
    </span>
  )
}

export function StepNode({ id, data, selected: open }: NodeProps<Node<StepData & Record<string, unknown>>>) {
  const { n, name, look, team, back, said, line, lost, more, gone } = data
  return (
    <>
      <Doors />
      <button
        type="button"
        id={id}
        className={`plan-step plan-step-${look}${lost ? ' plan-step-lost' : ''}`}
        aria-expanded={open}
        aria-controls={open ? 'step-panel' : undefined}
      >
        <span className="step-head">
          <Mark n={n} look={look} />
          <span className="step-name" title={name}>
            {name}
          </span>
        </span>
        {said && (
          <span className="step-said" title={line}>
            {said}
          </span>
        )}
        {more > 0 && <span className="step-said">and {more} more</span>}
        {gone.map(one => (
          <GoneRow key={one.id} one={one} />
        ))}
      </button>
      {team.length > 0 && (
        <div className="step-crew">
          {team.map((one, i) => (
            <StepAgent key={one.id} agent={one} up={hangsFrom(team, i)} />
          ))}
          <Back team={team} back={back} />
        </div>
      )}
    </>
  )
}

/** When all of it is done, as the Orchestrator said it, and what it says showed each. */
export function GoalNode({
  data: { points, over, undone, measured, found },
}: NodeProps<Node<GoalData & Record<string, unknown>>>) {
  return (
    <div className={`plan-goal${over ? '' : ' plan-goal-open'}`}>
      <Doors />
      <b>{over ? 'Done: what you asked for, and how it is known' : 'It is done when'}</b>
      {over && undone && <small>Some of this work was undone or thrown away since.</small>}
      <ul>
        {points.map(({ point, met, shown_by: shown }, i) => (
          <li key={i} className={met ? 'plan-met' : over ? 'plan-unmet' : undefined}>
            {met ? <Check size={13} aria-hidden /> : <Circle size={11} aria-hidden />}
            <span>
              <span className="visually-hidden">{met ? 'Met: ' : 'Not met: '}</span>
              {point}
              {(shown || (over && !met)) && <span className="plan-shown">{shown ?? 'Not shown'}</span>}
            </span>
          </li>
        ))}
      </ul>
      <FoundList rows={found} most={FEW} />
      <small>In the Orchestrator’s words{measured ? '' : ': KOLONİ did not measure it'}.</small>
    </div>
  )
}
