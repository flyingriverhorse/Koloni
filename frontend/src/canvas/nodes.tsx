import {
  AppWindow,
  CaretDown,
  CaretRight,
  ChatsCircle,
  Clock,
  FileText,
  ListChecks,
  Robot,
  User,
} from '@phosphor-icons/react'
import { Handle, type Node, type NodeProps, Position } from '@xyflow/react'
import { type CSSProperties, type ReactNode, useContext } from 'react'
import { AGENT_STATUS, standsAs } from '../agents/agentStatus'
import { Facts } from '../agents/LiveFacts'
import { begun, liveFactList } from '../agents/liveLine'
import { FoundMark } from '../agents/FoundMark'
import { outcomes } from '../agents/foundWords'
import { useNow } from '../agents/useNow'
import { SignChip } from '../agents/signs'
import { knownModel, ranOn } from '../shell/modelName'
import { StatusLabel } from '../shell/StatusLabel'
import { useApp } from '../state/store'
import { StopAndMessage } from './agentStop'
import {
  type AgentData,
  type AttachmentData,
  type DiscussionData,
  type GroupData,
  type PlanData,
  type RequestData,
  statusWords,
} from './deriveGraph'
import { ToggleGroup } from './toggleGroup'

type Tone = 'idle' | 'running' | 'approval'

/** A side of a box as it is where the work goes to the right, turned where it goes down: out at the foot, in at the top. */
const DOWN = {
  [Position.Right]: Position.Bottom,
  [Position.Left]: Position.Top,
  [Position.Bottom]: Position.Right,
  [Position.Top]: Position.Left,
}
const turned = (side: Position, sourcePosition?: Position) => (sourcePosition === Position.Bottom ? DOWN[side] : side)

/** The two sides of a node lines go by where the work goes to the right: a findings arc, an approved plan to its Lead. And
 * where they leave it, a line in from one beside it (the user's option A, 21 Nov). Only the line shows. (After the first
 * dot: a line that names none still comes in there.) */
const ENDS: [type: 'source' | 'target', id: string, side: Position][] = [
  ['source', 'found-out', Position.Bottom],
  ['target', 'found-in', Position.Top],
  ['source', 'up-out', Position.Top],
  ['target', 'up-in', Position.Bottom],
  ['source', 'plan-out', Position.Bottom],
  ['target', 'plan-in', Position.Top],
  ['target', 'side-in', Position.Right],
]
const Ends = ({ to }: { to?: Position }) =>
  ENDS.map(([type, id, side]) => (
    <Handle key={id} type={type} id={id} position={turned(side, to)} isConnectable={false} className="found-handle" />
  ))

/** Which of a card's two dots no line ever uses: hidden, the Handle kept (a line that names none still finds it). */
type Unused = 'in' | 'out' | 'both'
const hiddenIf = (unused: Unused | undefined, side: 'in' | 'out') =>
  unused === side || unused === 'both' ? 'found-handle' : undefined

interface CardProps {
  icon: ReactNode
  title: string
  /** Its title's hover, where the title alone does not say what the box is (the Scout). */
  tip?: string
  label?: string
  tone?: Tone
  selected?: boolean
  unused?: Unused
  /** The side its lines leave by (React Flow's `sourcePosition`): its foot where the work goes down. */
  to?: Position
  children: ReactNode
}

function Card({ icon, title, tip, label, tone = 'idle', selected, unused, to, children }: CardProps) {
  return (
    <div className={`node node-${tone}${selected ? ' node-selected' : ''}`}>
      <Handle
        type="target"
        position={turned(Position.Left, to)}
        isConnectable={false}
        className={hiddenIf(unused, 'in')}
      />
      <div className="node-head">
        <span className="node-icon">{icon}</span>
        {/* (Whole on hover where the card's width cuts it: "Ended: nothin…" is how a discussion ended.) */}
        <span className="node-title" title={tip ?? title}>
          {title}
        </span>
        {label && (
          <span className="node-label mono" title={label}>
            {label}
          </span>
        )}
      </div>
      <div className="node-body">{children}</div>
      <Handle
        type="source"
        position={turned(Position.Right, to)}
        isConnectable={false}
        className={hiddenIf(unused, 'out')}
      />
      <Ends to={to} />
    </div>
  )
}

function clock(iso: string): string {
  return new Date(iso).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
}

export function RequestNode({
  data,
  selected,
  sourcePosition: to,
}: NodeProps<Node<RequestData & Record<string, unknown>>>) {
  return (
    <Card
      icon={data.trigger === null ? <User size={13} /> : <Clock size={13} />}
      // Nobody wrote this just now: a trigger started the turn.
      title={data.trigger === null ? 'You' : 'Trigger'}
      label={clock(data.time)}
      selected={selected}
      to={to}
      // (No line comes into what started a turn.)
      unused="in"
    >
      {/* (Three lines at most - the user's, 5 Nov: what was written, whole, is in the side panel.) */}
      {data.trigger !== null && data.trigger !== '' && (
        <div className="node-meta mono">{data.trigger} · nobody watching</div>
      )}
      <div className={`node-text${data.trigger ? ' node-text-one' : ''}`}>
        {data.queued && <span className="tag tag-accent">Queued</span>} {data.text}
      </div>
    </Card>
  )
}

/** A file the user attached (slice 85b): small, in its kind's colour; a click opens it in the inspector. */
export function AttachmentNode({
  data,
  selected,
  sourcePosition: to,
}: NodeProps<Node<AttachmentData & Record<string, unknown>>>) {
  return (
    <div
      className={`node node-attachment${selected ? ' node-selected' : ''}`}
      style={{ '--c': `var(${data.colour})` } as CSSProperties}
    >
      {/* (No line comes into a file.) */}
      <Handle type="target" position={turned(Position.Left, to)} isConnectable={false} className="found-handle" />
      <span className="file-ic mono" aria-hidden="true">
        {data.label}
      </span>
      <span className="att-text">
        <b className="node-title" title={data.name}>
          {data.name}
        </b>
        <span className="att-meta">{data.meta}</span>
      </span>
      {/* (At its side whichever way the work goes: going down, the next file stands under it.) */}
      <Handle type="source" position={Position.Right} isConnectable={false} />
    </div>
  )
}

/** More files than FOLD_FILES on a message: one box, "N files", folded until it is opened. */
export function FilesNode({
  id,
  data,
  selected,
  sourcePosition: to,
}: NodeProps<Node<GroupData & Record<string, unknown>>>) {
  const toggle = useContext(ToggleGroup)
  return (
    <div className={`node group files-group${data.open ? ' group-open' : ''}${selected ? ' node-selected' : ''}`}>
      <div className="group-head files-head node-head">
        <span className="node-icon">
          <FileText size={13} />
        </span>
        <span className="node-title">{data.summary}</span>
        <button
          type="button"
          className="group-fold nodrag"
          aria-expanded={data.open}
          aria-label={`${data.open ? 'Collapse' : 'Expand'} ${data.summary}`}
          onClick={event => {
            event.stopPropagation()
            toggle(id)
          }}
          onDoubleClick={event => event.stopPropagation()}
        >
          {data.open ? <CaretDown size={12} /> : <CaretRight size={12} />}
        </button>
      </div>
      {/* Closed, its files' lines leave from it, one to each agent handed files (foldGraph): only the line shows. */}
      <Handle type="source" position={turned(Position.Right, to)} isConnectable={false} className="found-handle" />
    </div>
  )
}

export function DiscussionNode({
  data,
  selected,
  sourcePosition: to,
}: NodeProps<Node<DiscussionData & Record<string, unknown>>>) {
  return (
    <Card
      icon={<ChatsCircle size={13} />}
      title="Discussion"
      label={data.line}
      tone={data.running ? 'running' : 'idle'}
      selected={selected}
      to={to}
      // (Every line to a discussion goes into it. One inside a frame may be drawn from its right dot, but its
      // arrow is there and covers the dot.)
      unused="out"
    >
      <div className="node-line" title={data.topic}>
        {data.topic}
      </div>
      {/* Whose turn it is, or who takes part: the last things said are in the side panel (the user's, 5 Nov). */}
      {data.speaking ? (
        <div className="node-meta mono" style={{ color: 'var(--accent)' }}>
          {data.speaking} is speaking…
        </div>
      ) : (
        <div className="node-meta mono" title={data.members.join(' · ')}>
          {data.members.join(' · ')}
        </div>
      )}
    </Card>
  )
}

/** A plan turn's plan (slice 49), at the turn's start: what became of it, and who wrote it. */
export function PlanNode({ data, selected, sourcePosition: to }: NodeProps<Node<PlanData & Record<string, unknown>>>) {
  return (
    <Card
      icon={<ListChecks size={13} />}
      title="Plan"
      label={data.status === 'writing' ? 'being written' : data.status}
      tone={data.status === 'proposed' ? 'approval' : data.status === 'writing' ? 'running' : 'idle'}
      selected={selected}
      to={to}
      // (Its lines come and go at its plan-in and plan-out ends, never at its two dots.)
      unused="both"
    >
      <div className="node-said">{data.by ?? 'Only reads; nothing changes before you approve.'}</div>
    </Card>
  )
}

type AgentProps = NodeProps<Node<AgentData & Record<string, unknown>>>

export function AgentNode(props: AgentProps) {
  return <AgentCard {...props} />
}

/**
 * Its window, from its node (the user's, 21 Nov): what the Inspector's Open window opens, at the right of its head. Only that:
 * the node is not picked, dragged or opened a second time by the same click or key.
 */
function OpenWindow({ id, name }: { id: string; name: string }) {
  const said = `Open ${name}'s window`
  return (
    <button
      type="button"
      className="node-open nodrag"
      aria-label={said}
      title={said}
      onClick={event => {
        event.stopPropagation()
        useApp.getState().openAgentWindow(id.replace(/^agent:/, ''))
      }}
      onDoubleClick={event => event.stopPropagation()}
      onKeyDown={event => event.stopPropagation()}
    >
      <AppWindow size={12} />
    </button>
  )
}

/**
 * An agent (the user's, 5 Nov): three lines at most - its name and model, its state in plain words, and what it did,
 * counted; or its job's name, where it was given one, the counts behind its state then (K29). The rest - its tools,
 * commands and files, tokens, tier, why it was chosen, its raw stream - is in the side panel and its window, a click
 * away. Waiting for you, it is lit as such.
 */
/** What it did, counted, and what it spent: a piece each. */
const didOf = (data: AgentData) => [...data.summary.split(' · '), data.spent ?? ''].filter(Boolean)

/** As an agent's state is drawn: at work, waiting for you, or neither. */
const toneOf = (status: AgentData['status']): Tone =>
  status === 'running' || status === 'waiting' ? 'running' : status === 'waiting_approval' ? 'approval' : 'idle'

/**
 * An agent's state line, in its state's colour; what was counted of its calls first, so that its state is what gets cut
 * off. Its work over and its job named, what it did stands behind the state, and gives way first (`Facts`).
 */
function StateLine({ data, said }: { data: AgentData; said: string }) {
  const sign = data.sign && <SignChip sign={data.sign} />
  if (data.status === 'running') return <WorkingLine data={data} said={said} sign={sign} />
  const did = data.job && data.finished ? didOf(data) : []
  const line = data.findings?.line ?? ''
  const short = said.replace(line, outcomes(line))
  return (
    <div className={`node-line mono${did.length ? ' node-did' : ''}`} title={data.asks || [said, ...did].join(' · ')}>
      {sign}
      {data.findings && <FoundMark look={data.findings.look} />}
      <StatusLabel color={standsAs({ status: data.left ? 'running' : data.status, failure: data.failure })[1]}>
        {did.length ? <span className="node-live-what">{short}</span> : short}
        <Facts pieces={did} />
      </StatusLabel>
    </div>
  )
}

/**
 * An agent at work's line (0.1.5): what it does, for how long, its tokens and tier - where the box is too narrow its
 * tier goes first, then its tokens, then its time, and only then is what it does cut; all of it under the pointer. Its
 * dot blinks.
 */
function WorkingLine({ data, said, sign }: { data: AgentData; said: string; sign: ReactNode }) {
  const now = useNow(1000)
  const facts = liveFactList(now, data.since, data.wrote, data.kind)
  return (
    <div
      className="node-line mono node-now"
      title={data.asks || [begun(said, now, data.since), ...facts].filter(Boolean).join(' · ')}
    >
      {sign}
      <StatusLabel color={AGENT_STATUS[data.status][1]}>
        <span className="node-live-what">{begun(data.activity, now, data.since)}</span>
        <Facts pieces={facts} />
      </StatusLabel>
    </div>
  )
}

function AgentCard({ id, data, selected, sourcePosition: to }: AgentProps) {
  const tone = toneOf(data.status)
  const name = data.name || data.role
  // Provider and model; nothing with neither on record.
  const where = ranOn(data.provider, knownModel(data.modelId) && data.modelId, data.modelFrom)
  const said = statusWords(data)
  const did = data.before ? `before: ${data.before}` : didOf(data).join(' · ')
  return (
    <div className={`node node-agent node-${tone}${selected ? ' node-selected' : ''}`}>
      <Handle type="target" position={turned(Position.Left, to)} isConnectable={false} />
      <div className="node-head">
        <span className="node-icon">
          <Robot size={13} />
        </span>
        {/* Its name read in full; where it runs gives way first. */}
        <span className="node-names" title={[name, where].filter(Boolean).join(' · ')}>
          <span className="node-title">{name}</span>
          {where && <span className="node-where"> · {where}</span>}
        </span>
        <StopAndMessage agentId={id.replace(/^agent:/, '')} name={name} />
        <OpenWindow id={id} name={name} />
      </div>
      <div className="node-body">
        {/* Its state's colour, as everywhere; its dot blinks while it is at work. Waiting for your answer, what it asks is
            under the pointer. */}
        <StateLine data={data} said={said} />
        {/* Cut short on a narrow card: whole under the pointer. */}
        {(data.job || did) && (
          <div className="node-meta mono" title={[data.job, did].filter(Boolean).join(' · ')}>
            {data.job || did}
          </div>
        )}
      </div>
      <Handle type="source" position={turned(Position.Right, to)} isConnectable={false} />
      <Ends to={to} />
    </div>
  )
}
