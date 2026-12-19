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
import { AGENT_STATUS } from '../agents/agentStatus'
import { Facts } from '../agents/LiveFacts'
import { liveFactList } from '../agents/liveLine'
import { useNow } from '../agents/useNow'
import { SignChip } from '../agents/signs'
import { ranOn } from '../shell/modelName'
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

/**
 * Where lines leave and come in at a node's top and foot: a findings arc, an approved plan down to its Lead. And at its right side, a line from
 * one under or over it in its column (the user's option A, 21 Nov). Only the line shows. (After the left dot: a line
 * that names none still comes in on the left.)
 */
const Ends = () => (
  <>
    <Handle type="source" id="found-out" position={Position.Bottom} isConnectable={false} className="found-handle" />
    <Handle type="target" id="found-in" position={Position.Top} isConnectable={false} className="found-handle" />
    <Handle type="source" id="up-out" position={Position.Top} isConnectable={false} className="found-handle" />
    <Handle type="target" id="up-in" position={Position.Bottom} isConnectable={false} className="found-handle" />
    <Handle type="source" id="plan-out" position={Position.Bottom} isConnectable={false} className="found-handle" />
    <Handle type="target" id="plan-in" position={Position.Top} isConnectable={false} className="found-handle" />
    <Handle type="target" id="side-in" position={Position.Right} isConnectable={false} className="found-handle" />
  </>
)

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
  children: ReactNode
}

function Card({ icon, title, tip, label, tone = 'idle', selected, unused, children }: CardProps) {
  return (
    <div className={`node node-${tone}${selected ? ' node-selected' : ''}`}>
      <Handle type="target" position={Position.Left} isConnectable={false} className={hiddenIf(unused, 'in')} />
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
      <Handle type="source" position={Position.Right} isConnectable={false} className={hiddenIf(unused, 'out')} />
      <Ends />
    </div>
  )
}

function clock(iso: string): string {
  return new Date(iso).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
}

export function RequestNode({ data, selected }: NodeProps<Node<RequestData & Record<string, unknown>>>) {
  return (
    <Card
      icon={data.trigger === null ? <User size={13} /> : <Clock size={13} />}
      // Nobody wrote this just now: a trigger started the turn.
      title={data.trigger === null ? 'You' : 'Trigger'}
      label={clock(data.time)}
      selected={selected}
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
export function AttachmentNode({ data, selected }: NodeProps<Node<AttachmentData & Record<string, unknown>>>) {
  return (
    <div
      className={`node node-attachment${selected ? ' node-selected' : ''}`}
      style={{ '--c': `var(${data.colour})` } as CSSProperties}
    >
      {/* (No line comes into a file.) */}
      <Handle type="target" position={Position.Left} isConnectable={false} className="found-handle" />
      <span className="file-ic mono" aria-hidden="true">
        {data.label}
      </span>
      <span className="att-text">
        <b className="node-title" title={data.name}>
          {data.name}
        </b>
        <span className="att-meta">{data.meta}</span>
      </span>
      <Handle type="source" position={Position.Right} isConnectable={false} />
    </div>
  )
}

/** More files than FOLD_FILES on a message: one box, "N files", folded until it is opened. */
export function FilesNode({ id, data, selected }: NodeProps<Node<GroupData & Record<string, unknown>>>) {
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
      <Handle type="source" position={Position.Right} isConnectable={false} className="found-handle" />
    </div>
  )
}

export function DiscussionNode({ data, selected }: NodeProps<Node<DiscussionData & Record<string, unknown>>>) {
  return (
    <Card
      icon={<ChatsCircle size={13} />}
      title="Discussion"
      label={data.line}
      tone={data.running ? 'running' : 'idle'}
      selected={selected}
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
export function PlanNode({ data, selected }: NodeProps<Node<PlanData & Record<string, unknown>>>) {
  return (
    <Card
      icon={<ListChecks size={13} />}
      title="Plan"
      label={data.status === 'writing' ? 'being written' : data.status}
      tone={data.status === 'proposed' ? 'approval' : data.status === 'writing' ? 'running' : 'idle'}
      selected={selected}
      // (Its lines are straight, top and foot: from the message over it, or down to the Orchestrator under it.)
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
 * counted. The rest - its tools, commands and files, tokens, tier, why it was chosen, its raw stream - is in the side
 * panel and its window, a click away. Waiting for you, it is lit as such.
 */
/** As an agent's state is drawn: at work, waiting for you, or neither. */
const toneOf = (status: AgentData['status']): Tone =>
  status === 'running' || status === 'waiting'
    ? 'running'
    : status === 'waiting_approval' || status === 'proposed'
      ? 'approval'
      : 'idle'

/** An agent's state line, in its state's colour; what was counted of its calls first, so that its state is what gets cut off. */
function StateLine({ data, said }: { data: AgentData; said: string }) {
  const sign = data.sign && <SignChip sign={data.sign} stopped={data.signStopped} />
  if (data.status === 'running') return <WorkingLine data={data} said={said} sign={sign} />
  return (
    <div className="node-line mono" title={data.asks || said}>
      {sign}
      <StatusLabel color={AGENT_STATUS[data.status][1]}>{said}</StatusLabel>
    </div>
  )
}

/**
 * An agent at work's line (0.1.5): what it does, for how long, its tokens and tier - where the box is too narrow its
 * tier goes first, then its tokens, then its time, and only then is what it does cut; all of it under the pointer. Its
 * dot blinks.
 */
function WorkingLine({ data, said, sign }: { data: AgentData; said: string; sign: ReactNode }) {
  const facts = liveFactList(useNow(1000), data.since, data.wrote, data.kind)
  return (
    <div className="node-line mono node-now" title={data.asks || [said, ...facts].filter(Boolean).join(' · ')}>
      {sign}
      <StatusLabel color={AGENT_STATUS[data.status][1]}>
        <span className="node-live-what">{data.activity}</span>
        <Facts pieces={facts} />
      </StatusLabel>
    </div>
  )
}

function AgentCard({ id, data, selected }: AgentProps) {
  const tone = toneOf(data.status)
  const name = data.name || data.role
  // Provider and model; with neither on record it says so rather than nothing.
  const where = ranOn(data.provider, data.modelId, data.modelFrom) || 'model unknown'
  const said = statusWords(data)
  const counted = [data.summary, data.spent].filter(Boolean).join(' · ')
  return (
    <div className={`node node-agent node-${tone}${selected ? ' node-selected' : ''}`}>
      <Handle type="target" position={Position.Left} isConnectable={false} />
      <div className="node-head">
        <span className="node-icon">
          <Robot size={13} />
        </span>
        {/* Its name read in full; where it runs gives way first. */}
        <span className="node-names" title={`${name} · ${where}`}>
          <span className="node-title">{name}</span>
          <span className="node-where"> · {where}</span>
        </span>
        <StopAndMessage agentId={id.replace(/^agent:/, '')} name={name} />
        <OpenWindow id={id} name={name} />
      </div>
      <div className="node-body">
        {/* Its state's colour, as everywhere; its dot blinks while it is at work. Waiting for your answer, what it asks is
            under the pointer. */}
        <StateLine data={data} said={said} />
        {/* Cut short on a narrow card: whole under the pointer. */}
        {counted && (
          <div className="node-meta mono" title={counted}>
            {counted}
          </div>
        )}
      </div>
      <Handle type="source" position={Position.Right} isConnectable={false} />
      <Ends />
    </div>
  )
}
