import {
  AppWindow,
  CaretDown,
  CaretRight,
  ChatsCircle,
  Clock,
  FileText,
  Lightbulb,
  ListChecks,
  MagnifyingGlass,
  Moon,
  Robot,
  Scales,
  User,
} from '@phosphor-icons/react'
import { Handle, type Node, type NodeProps, Position } from '@xyflow/react'
import { type CSSProperties, type ReactNode, useContext, useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import { AGENT_STATUS, WAITS } from '../agents/agentStatus'
import { Facts } from '../agents/LiveFacts'
import { liveFactList } from '../agents/liveLine'
import { useNow } from '../agents/useNow'
import { SignChip } from '../agents/signs'
import { ranOn } from '../shell/modelName'
import { StatusLabel } from '../shell/StatusLabel'
import { AwayReport } from '../backlog/Away'
import { doneSaid } from '../backlog/awayText'
import { useApp } from '../state/store'
import { StopAndMessage } from './agentStop'
import {
  type AgentData,
  type AttachmentData,
  type AwayData,
  type AwayJobData,
  type DiscussionData,
  type GroupData,
  type PlanData,
  type PoData,
  poSaid,
  poTokens,
  SCOUT_DOES,
  type ReadyData,
  type RequestData,
  type RoundData,
  type TeamData,
  statusWords,
} from './deriveGraph'
import { runClock } from '../chat/checked'
import { DOT_WORDS, type Loop, type LoopCard, saysRounds } from './checksLoop'
import { type ChecksData, toolOf } from './checksNode'
import type { JudgeData } from './judgeNode'
import type { LookData } from './lookNode'
import { NodeActions, ToggleGroup } from './toggleGroup'

type Tone = 'idle' | 'running' | 'approval'

/**
 * Where lines leave and come in at a node's top and foot: in a team's frame between two of a column, a findings arc, and
 * a line across to another frame (K-canvas-dili), an approved plan down to its Lead. And at its right side, a line from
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

/** The Scout asked once the turn ended (the user's, 7 Nov): what came of it, what it spent, the way to the To-do list. A click opens why each one dropped was dropped. */
export function PoNode({ data, selected }: NodeProps<Node<PoData & Record<string, unknown>>>) {
  const { openTodo } = useContext(NodeActions)
  return (
    // (Its line comes straight down into its top.)
    <Card
      icon={<Lightbulb size={13} />}
      title="Scout"
      tip={SCOUT_DOES}
      label={data.model_id ?? 'model not known'}
      selected={selected}
      unused="both"
    >
      <div className="node-line" style={data.heard ? undefined : { color: 'var(--warn)' }}>
        {poSaid(data)}
      </div>
      <div className="node-meta mono">
        {poTokens(data)}{' '}
        <button
          type="button"
          className="link-btn nodrag"
          onClick={event => {
            event.stopPropagation() // (the To-do page, not the panel)
            openTodo?.()
          }}
        >
          To-do →
        </button>
      </div>
    </Card>
  )
}

/**
 * The Judge asked at a pick of a step's candidates (0.1.12): its model, each one it read with its scores, how many readings
 * and KOLONİ's line where they did not count. What a model or an agent wrote is plain text here, cut (`judgeData`).
 */
export function JudgeNode({ data, selected }: NodeProps<Node<JudgeData>>) {
  return (
    // (Its lines come in from the candidates over it - straight down into its top, or round a card between into its left
    // side, as a frame's lines are routed; none leaves it.)
    <Card
      icon={<Scales size={13} />}
      title="Judge"
      label={data.model ?? 'model not known'}
      selected={selected}
      unused="both"
    >
      {data.scores && (
        <div className="node-line" title={data.scores}>
          {data.scores}
        </div>
      )}
      <div className="node-meta mono" title={data.said}>
        {data.said}
      </div>
    </Card>
  )
}

/** The Orchestrator's one line of what KOLONİ checked at its turn's end (plan decision 12); nothing before it. */
function CheckedStrip({ line }: { line?: string | null }) {
  if (!line) return null
  return <div className={`node-strip${line.startsWith('✗') ? ' node-strip-bad' : ''}`}>{line}</div>
}

const MARK: Record<string, string> = { passed: '✓', failed: '✗', running: '●' }

/**
 * KOLONİ's Checks after the Orchestrator's work (plan decision 12): the test run at work now with how long it has run - no
 * time made up before it starts -, then each line of what came of it; a whole suite running in the background (S6) with
 * its clock from its own start. Its ⋯ menu (plan decision 17) stops a running check and opens its log - the Orchestrator's
 * window, whose record holds the runs.
 */
export function ChecksNode({ data, selected }: NodeProps<Node<ChecksData>>) {
  const now = useNow(1000)
  const running = data.running
  if (data.loop) return <ChecksBox data={data} loop={data.loop} selected={selected} now={now} />
  return (
    <div className={`node node-checks${selected ? ' node-selected' : ''}`}>
      <Handle type="target" position={Position.Left} isConnectable={false} className={hiddenIf(data.unused, 'in')} />
      <div className="node-head">
        <span className="node-icon">
          <ListChecks size={13} />
        </span>
        <span className="node-title">Checks</span>
        <span className="node-label mono">{data.recipe ? 'KOLONİ · end of the recipe' : 'KOLONİ'}</span>
        <ChecksMenu runId={data.runId} leadId={data.leadId} stoppable={data.stoppable} />
      </div>
      <div className="node-body">
        {running && (
          <div className="node-line node-checks-running">
            ● {[toolOf(running.command), ...liveFactList(now, running.since, null, null)].join(' · ')}
          </div>
        )}
        {data.lines.map((line, index) => (
          <div key={index} className="node-line" data-state={line.state}>
            {MARK[line.state] ?? '–'} {line.text}
            {line.since && ` · ${runClock(line.since, now)} …`}
          </div>
        ))}
      </div>
      <Handle type="source" position={Position.Right} isConnectable={false} className={hiddenIf(data.unused, 'out')} />
      <Ends />
    </div>
  )
}

/**
 * The Checks node with the agents its checks opened (tuval-kontrol-dongusu D, the approved sketch): right of the Orchestrator's
 * work, its title a tag on its frame's top edge; each role once - its latest agent, as big as an agent's card -, the looks in a
 * column ⇄ the fixes; where work was sent back, a dashed loop with the earlier ones as shadows behind each (×N), the rounds by
 * its title and a dot each at its foot, under its test runs. A click opens the inspector's panel of its rounds (F).
 */
function ChecksBox({ data, loop, selected, now }: { data: ChecksData; loop: Loop; selected: boolean; now: number }) {
  const running = data.running
  const tests = loop.tests.map(line => ({
    state: line.state,
    text: `${MARK[line.state] ?? '–'} ${line.text}${line.since ? ` · ${runClock(line.since, now)} …` : ''}`,
  }))
  if (running)
    tests.unshift({
      state: 'running',
      text: `● ${[toolOf(running.command), ...liveFactList(now, running.since, null, null)].join(' · ')}`,
    })
  return (
    <div
      className={['node-checks', 'node-checks-box', loop.loop && 'node-checks-loop', selected && 'node-checks-selected']
        .filter(Boolean)
        .join(' ')}
    >
      <Handle type="target" position={Position.Left} isConnectable={false} className={hiddenIf(data.unused, 'in')} />
      {/* Its panel: a click - by mouse, or Enter / Space on it - is the node's own click (the canvas picks it, as a click on the
          box); its keys go no further (the canvas's own key handling would pick it a second time). */}
      <button
        type="button"
        className="checks-tag nodrag"
        title={saysRounds(loop) ? loop.status : undefined}
        aria-label={`Checks · KOLONİ${saysRounds(loop) ? `: ${loop.status}` : ''} - open its panel`}
        onKeyDown={event => event.stopPropagation()}
      >
        <span className="checks-tag-title">Checks · KOLONİ</span>
        {/* (Sent back, or at work - "● looking…" with its one amber dot - it says its rounds.) */}
        {saysRounds(loop) && (
          <span className="checks-status" data-tone={loop.tone}>
            {loop.status}
          </span>
        )}
      </button>
      <div className="checks-box-menu">
        <ChecksMenu runId={data.runId} leadId={data.leadId} stoppable={data.stoppable} />
      </div>
      <div className="checks-cards">
        <div className="checks-col">
          {loop.looks.map(card => (
            <ChecksCard key={card.agentId} card={card} stacked={loop.loop} />
          ))}
        </div>
        {loop.fixes.length > 0 && (
          <>
            <span className="checks-way" aria-hidden="true">
              ⇄
            </span>
            <div className="checks-col">
              {loop.fixes.map(card => (
                <ChecksCard key={card.agentId} card={card} stacked={loop.loop} />
              ))}
            </div>
          </>
        )}
      </div>
      <div className="checks-foot">
        <span className="checks-tests" title={tests.map(one => one.text).join('\n')}>
          {tests.map((one, n) => (
            <span key={n} data-state={one.state}>
              {n > 0 && ' · '}
              {one.text}
            </span>
          ))}
        </span>
        {saysRounds(loop) && (
          <span
            className="checks-dots"
            role="img"
            aria-label={`${loop.dots.length} rounds: ${loop.dots.map(dot => DOT_WORDS[dot]).join(', ')}`}
          >
            {loop.dots.map((dot, n) => (
              <i key={n} data-dot={dot} title={DOT_WORDS[dot]} />
            ))}
          </span>
        )}
      </div>
      <Handle type="source" position={Position.Right} isConnectable={false} className={hiddenIf(data.unused, 'out')} />
      <Ends />
    </div>
  )
}

/** What a button of the box does on its own - the click or key not passed on to the canvas's node (no second pick, no drag). */
const own = (act: () => void) => ({
  onClick: (event: { stopPropagation: () => void }) => {
    event.stopPropagation()
    act()
  },
  onDoubleClick: (event: { stopPropagation: () => void }) => event.stopPropagation(),
  onKeyDown: (event: { stopPropagation: () => void }) => event.stopPropagation(),
})

/**
 * The Reviewer's look before a pick at one candidate (0.1.12): what came of it in KOLONİ's words, and who looked - each a
 * button to its window, as a reviewer in the Checks box (`ChecksCard`). Names are plain text, cut (`lookData`); never its
 * findings.
 */
export function LookNode({ data, selected }: NodeProps<Node<LookData>>) {
  return (
    // (Its line comes in from its candidate over it; none leaves it.)
    <Card icon={<MagnifyingGlass size={13} />} title="Review before the pick" selected={selected} unused="both">
      {/* (Its candidate's name here, not in the head: there the card's width cut it - "which candidate" is the point.) */}
      <div className="node-line" title={`${data.name} - ${data.seen ?? data.said}`}>
        {data.name} - {data.said}
      </div>
      <div className="node-meta">
        {data.by.map(one => (
          <button
            key={one.id}
            type="button"
            className="link-btn nodrag"
            aria-label={`Open ${one.name}'s window`}
            {...own(() => useApp.getState().openAgentWindow(one.id))}
          >
            {one.name}
          </button>
        ))}
      </div>
    </Card>
  )
}

/**
 * A role in the box: its latest agent's name and what it said, as an agent's card; ×N and two shadows behind it where there were
 * more. A button: its agent's window, as the agent's node had it ("Open … window") - the Tests card, the box's panel.
 */
function ChecksCard({ card, stacked }: { card: LoopCard; stacked: boolean }) {
  const more = stacked && card.count > 1
  const tests = card.agentId.startsWith('tests:')
  const said = tests
    ? `${card.name}: ${card.said} - open the checks' panel`
    : `Open ${card.name}'s window: ${card.said}`
  // (The Tests card's click is the box's own - its panel -; an agent's, its window alone.)
  const act = tests
    ? { onKeyDown: (event: { stopPropagation: () => void }) => event.stopPropagation() }
    : own(() => useApp.getState().openAgentWindow(card.agentId))
  return (
    <button
      type="button"
      className={`checks-card-at nodrag${more ? ' checks-stack' : ''}`}
      aria-label={said}
      title={said}
      {...act}
    >
      {more && <span className="checks-badge">×{card.count}</span>}
      <span className="checks-card" data-tone={card.tone}>
        <b>{card.name}</b>
        <small>{card.said}</small>
      </span>
    </button>
  )
}

/** The Checks node's ⋯: Stop this check while one runs (`POST /runs/{id}/check/stop`, at every level: what ran stays), and Open its log. */
function ChecksMenu({ runId, leadId, stoppable }: { runId: string; leadId: string; stoppable: boolean }) {
  const [open, setOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // (Already off for this chat: nothing to turn off here - the level menu turns it back on.)
  const chatOn = useApp(s => Boolean(s.conv) && s.conv?.conversation.after_change !== 'off')
  const item = (label: string, act: () => void) => (
    <button
      type="button"
      role="menuitem"
      onClick={event => {
        event.stopPropagation()
        setOpen(false)
        act()
      }}
    >
      {label}
    </button>
  )
  return (
    <span
      className="node-menu nodrag"
      onDoubleClick={event => event.stopPropagation()}
      onKeyDown={event => event.key === 'Escape' && setOpen(false)}
    >
      <button
        type="button"
        className="node-open"
        aria-label="Checks: more"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={event => {
          event.stopPropagation()
          setOpen(!open)
        }}
      >
        ⋯
      </button>
      {open && (
        <div role="menu" aria-label="Checks: more" className="node-menu-panel">
          {stoppable &&
            item(
              'Stop this check',
              () =>
                void api.post(`/runs/${runId}/check/stop`).then(
                  () => setError(null),
                  err => setError(errorText(err)),
                ),
            )}
          {/* S10: the same switch as the level menu's Check after a change, for the open chat. */}
          {chatOn &&
            item(
              'Off for this chat',
              () =>
                void useApp
                  .getState()
                  .setAfterChange('off')
                  .then(
                    () => setError(null),
                    err => setError(errorText(err)),
                  ),
            )}
          {item('Open its log', () => useApp.getState().openAgentWindow(leadId.replace(/^agent:/, '')))}
        </div>
      )}
      {error && (
        <span role="alert" className="node-menu-error">
          {error}
        </span>
      )}
    </span>
  )
}

type AgentProps = NodeProps<Node<AgentData & Record<string, unknown>>>

/** A finished agent of a step's newest round, the step having had rounds before (the user's, 4 Nov): one line. */
export function AgentNode(props: AgentProps) {
  return props.data.chip ? <AgentChip {...props} /> : <AgentCard {...props} />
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

/** Its name and how it ended; a click picks it, two open its window - as on its card (the node's own clicks). */
function AgentChip({ id, data, selected }: AgentProps) {
  const name = data.name || data.role
  const chip = data.chip!
  return (
    <div
      className={`node node-chip${selected ? ' node-selected' : ''}${data.colour ? ' group-team' : ''}`}
      style={data.colour ? ({ '--team': data.colour } as CSSProperties) : undefined}
    >
      <Handle type="target" position={Position.Left} isConnectable={false} />
      <button
        type="button"
        className="node-chip-button"
        aria-label={[`${name}: ${chip.said}`, data.picked].filter(Boolean).join(' · ')}
        title={data.findings?.detail ?? data.activity}
      >
        <span className="node-chip-name">{name}</span>
        <span style={{ color: chip.colour }}>{chip.said}</span>
        {data.picked && <span className="muted">{data.picked}</span>}
      </button>
      <OpenWindow id={id} name={name} />
      <Handle type="source" position={Position.Right} isConnectable={false} />
      <Ends />
    </div>
  )
}

/**
 * A step's earlier round (the user's, 4 Nov): one line - "▸ Round 2 · 4 reviewed · 2 blocking" - that opens its agents'
 * cards under it, in place, and folds them again.
 */
export function RoundNode({ id, data }: NodeProps<Node<RoundData & Record<string, unknown>>>) {
  const toggle = useContext(ToggleGroup)
  // (An Evolve's newest round: its line over its cards, which fold nothing - no button; the owner's, 11 Dec.)
  if (data.newest)
    return (
      <div className="node-round">
        <div className="node-round-button node-round-newest">
          <span className="node-chip-name">{data.said}</span>
          {data.result && <span style={{ color: data.colour }}>{data.result}</span>}
        </div>
        <Ends />
      </div>
    )
  return (
    <div className="node-round">
      <Handle type="target" position={Position.Left} isConnectable={false} />
      <button
        type="button"
        className="node-round-button nodrag"
        aria-expanded={data.open}
        aria-label={[data.said, data.attention && WAITS, data.result].filter(Boolean).join(' · ')}
        onClick={event => {
          event.stopPropagation() // opening a round is not picking anything
          toggle(id)
        }}
        onDoubleClick={event => event.stopPropagation()}
      >
        <span className="node-chip-name">
          <span aria-hidden="true">{data.open ? '▾' : '▸'}</span> {data.said}
        </span>
        {/* (Something in it waits for the user: it stays open, and says so - as a closed box does.) */}
        {(data.result || data.attention) && (
          <span style={{ color: data.attention ? 'var(--warn)' : data.colour }}>
            {[data.attention && WAITS, data.result].filter(Boolean).join(' · ')}
          </span>
        )}
      </button>
      <Handle type="source" position={Position.Right} isConnectable={false} />
      <Ends />
    </div>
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
function StateLine({ id, data, said }: { id: string; data: AgentData; said: string }) {
  const sign = data.sign && <SignChip agentId={id.replace(/^agent:/, '')} sign={data.sign} stopped={data.signStopped} />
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
  const counted = [data.picked, data.summary, data.spent].filter(Boolean).join(' · ')
  return (
    <div
      className={`node node-agent node-${tone}${selected ? ' node-selected' : ''}${data.colour ? ' group-team' : ''}`}
      style={data.colour ? ({ '--team': data.colour } as CSSProperties) : undefined}
    >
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
        <StateLine id={id} data={data} said={said} />
        {/* Cut short on a narrow card ("picked by KOLONİ, on the Judg…"): whole under the pointer. */}
        {counted && (
          <div className="node-meta mono" title={counted}>
            {counted}
          </div>
        )}
        <CheckedStrip line={data.checked} />
      </div>
      <Handle type="source" position={Position.Right} isConnectable={false} />
      <Ends />
    </div>
  )
}

const BRANCH_MARK = { done: ' ✓', now: ' …', next: '', stopped: ' (stopped)' } as const

/** How a step came out, at the end of its line: its tick or skip, its round, who checked it and what was left out of it. */
const stepEnd = (step: TeamData['steps'][number]) => (
  <>
    {step.state === 'done' && ' ✓'}
    {/* (Its condition not met - no problem was found before it - is no rule broken.) */}
    {step.state === 'skipped' && (step.unmet ? ` · skipped: ${step.unmet}` : ' · skipped')}
    {step.round > 0 && ` · round ${step.round + 1}`}
    {step.own_check && ' · checked by its own writer'}
    {/* B-173: not a silent ✓ - what the user's choice left out of it. */}
    {step.left_out.length > 0 && ` · left out by your choice: ${step.left_out.join(', ')}`}
  </>
)

/** A frame's dot for its line to Ready for you: hidden where none leaves by it (a frame of roles, one whose Checks carry it). */
const outDot = (data: TeamData) => (data.byRoles || data.noOut ? 'team-out found-handle' : 'team-out')

/**
 * A chat team's recipe in the turn (slice 84b-2): a frame in its colour, drawn behind its agents' boxes. Its header
 * says the team, the recipe and its steps (done ticked, the one now filled), what its agents reported they used, and
 * holds its Stop and fold; at its recipe's end, or folded, a line says what it did or where it stands.
 */
export function TeamNode({ id, data }: NodeProps<Node<TeamData & Record<string, unknown>>>) {
  const toggle = useContext(ToggleGroup)
  const { stopTeam, finishTeam } = useContext(NodeActions)
  const [error, setError] = useState<string | null>(null)
  const [sent, setSent] = useState(false)
  const atWork = data.stands === 'running'
  // One word at a time: Stop and Finish now wait for the server's answer.
  const send = (word?: (teamId: string) => Promise<void>) => {
    setSent(true)
    void Promise.resolve(word?.(data.teamId))
      .catch(err => setError(errorText(err)))
      .finally(() => setSent(false))
  }
  /** The user's words to a team at work: Stop, and for a recipe's team Finish now. */
  const words = () => (
    <>
      {atWork && !data.byRoles && (
        <button
          type="button"
          className="btn btn-small team-stop nodrag"
          aria-label={`Stop ${data.team}`}
          disabled={sent}
          onClick={() => send(stopTeam)}
        >
          Stop
        </button>
      )}
      {/* (A recipe's team: its steps are drawn. Finish now takes its work to Ready for you as it stands.) */}
      {atWork && !data.byRoles && data.steps.length > 0 && (
        <button
          type="button"
          className="btn btn-small team-stop nodrag"
          aria-label={`Finish ${data.team} now`}
          disabled={sent}
          onClick={() => send(finishTeam)}
        >
          Finish now
        </button>
      )}
    </>
  )
  return (
    <div
      className={`team-frame team-${data.stands}${data.open ? '' : ' team-shut'}`}
      style={{ '--team': data.colour } as CSSProperties}
    >
      <div className="team-head">
        <div className="team-title">
          {data.finished && <span className="team-tick">✓</span>}
          <b className="team-name">{data.team}</b>
          <span className="team-recipe">{data.recipe}</span>
          <span className="team-tokens mono muted">{data.tokens}</span>
          {words()}
          <button
            type="button"
            className="link-btn team-fold nodrag"
            aria-expanded={data.open}
            aria-label={`${data.open ? 'Fold' : 'Open'} ${data.team}`}
            onClick={() => toggle(id)}
          >
            {data.open ? 'fold' : 'open'}
          </button>
        </div>
        <ol className="team-steps" aria-label={`${data.recipe}: its steps`}>
          {data.steps.map(step => (
            <li
              key={step.id}
              className={`team-step team-step-${step.unmet ? 'unmet' : step.state}`}
              title={step.unmet ? `${step.name} · skipped: ${step.unmet}` : step.name}
              aria-current={step.state === 'now' ? 'step' : undefined}
            >
              {step.name}
              {/* K-tarif-kol: a group's branches, each its steps in order - "Checks: Build it ✓ → Test it … · Docs ✓". */}
              {step.branches &&
                `: ${step.branches.map(line => line.map(one => one.name + BRANCH_MARK[one.state]).join(' → ')).join(' · ')}`}
              {data.many?.[step.id]?.map(many => ` · ${many}`)}
              {/* K-evrim: a step of candidates, its best score - whose, as the server says it ("71 by the Judge"). */}
              {step.best != null && ` · best ${step.best_said ?? step.best}`}
              {/* K-evrim-model: this round's, each with its model - "Coder 2 (gpt-luna): 85 · Coder (sonnet): 61". */}
              {step.scores && ` · ${step.scores}`}
              {step.missed != null && ` · target ${step.missed} not reached`}
              {stepEnd(step)}
            </li>
          ))}
        </ol>
      </div>
      {/* Its steps at once (a group of its recipe's), round their agents: a dashed box. */}
      {data.open &&
        data.boxes?.map(box => (
          <div key={`${box.left},${box.top}`} className="team-at-once" style={box}>
            all at once
          </div>
        ))}
      {(!data.open || data.finished || !atWork || data.why) && <div className="team-foot">{data.summary}</div>}
      {error && (
        <p role="alert" className="alert team-foot">
          {error}
        </p>
      )}
      {/* (Its line to Ready for you: low, under its card - canvas.css. A frame of roles has none, nor one whose Checks carry
          it: its dot hidden, kept for a member's line and a line moved onto it, folded.) */}
      <Handle type="source" position={Position.Right} isConnectable={false} className={outDot(data)} />
      {/* Findings handed out of it, from under it (only the line shows). After team-out: a line that names no dot leaves
          by the first. */}
      <Handle type="source" id="found-out" position={Position.Bottom} isConnectable={false} className="found-handle" />
      {/* Its door, by its header: the Lead's line comes in there, and the work line inside starts there. */}
      <Handle type="target" id="door-in" position={Position.Left} isConnectable={false} className="team-door" />
      <Handle type="source" id="door-out" position={Position.Left} isConnectable={false} className="team-door" />
    </div>
  )
}

/** Where Ready for you stands: the question it asks, the recipe's copy kept, whether it needs you, and its word for it. */
function readyStands(data: ReadyData) {
  const asked = data.questionId
  // B-67: its turn ended before Take in - the recipe's copy is kept, Take in or Discard is still yours.
  const kept = asked === null ? data.kept : null
  // (B-142: a Take in's clash waits in the list too - not "Nothing waits to be taken in.")
  const needs = asked !== null || kept !== null || data.rows.some(row => row.kept) || data.waiting.mine > 0
  return { asked, kept, needs, label: needs ? 'NEEDS YOU' : data.taken ? 'IN' : data.waits ? 'WAITS' : 'DONE' }
}

/** What Ready for you says of the work: kept, waited for, at its end, in the project or not all of it. */
function readySaid(data: ReadyData, kept: string | null, needs: boolean): string {
  // B-84: what is in the project is said team by team - one taken in before is not "nothing".
  const inSoFar = data.inProject.length
    ? `In the project: ${data.inProject.join(', ')}.`
    : 'Nothing is in the project yet.'
  return kept
    ? `The work ended before Take in${data.left ? ` (${data.left})` : ''}: the work is kept in the recipe’s copy, not in the project.`
    : data.waits
      ? `Waits for ${data.waits}.`
      : needs
        ? `${data.notStarted.length ? `${data.notStarted.join(', ')} did not start.` : 'Every team is at its end.'} ${inSoFar}`
        : data.taken
          ? 'In the project ✓'
          : data.left
            ? `Not all of it is in the project: ${data.left}`
            : data.notStarted.length
              ? `${data.notStarted.join(', ')} did not start.`
              : 'Nothing waits to be taken in.'
}

/**
 * Where the turn's teams meet (slice 84b-2): dashed while it waits, saying for whom; "NEEDS YOU" once every team is at
 * its end, with each team's line and the checks its agents reported (never one nobody reported); "In the project ✓"
 * after Take in. What waits for you is answered in one place, the chat's Ready for you (K-bekleyenler): here, its count,
 * what it holds in one line, and the way there.
 */
export function ReadyNode({ data, selected }: NodeProps<Node<ReadyData & Record<string, unknown>>>) {
  const { openList } = useContext(NodeActions)
  const { asked, kept, needs, label } = readyStands(data)
  const said = readySaid(data, kept, needs)
  return (
    <div
      className={`node ready-node ${needs ? 'ready-needs' : data.taken ? 'ready-in' : 'ready-waits'}${selected ? ' node-selected' : ''}`}
    >
      <Handle type="target" position={Position.Left} isConnectable={false} className="ready-door" />
      <div className="node-head">
        <span className="node-icon">
          <ListChecks size={13} />
        </span>
        <span className="node-title">Ready for you</span>
        {data.waiting.count > 0 && <span className="tag tag-warn">{data.waiting.count}</span>}
        {data.waiting.decided > 0 && <span className="mono muted">{data.waiting.decided} decided</span>}
        <span className="node-label mono">{label}</span>
      </div>
      <div className="node-body">
        <div className="node-said">{said}</div>
        {data.rows.map(row => (
          <div key={row.team} className="ready-row" style={{ '--team': row.colour } as CSSProperties}>
            <b>{row.team}</b> · {row.recipe} {row.done && <span className="ready-ok">✓</span>}
            <div className="muted">{row.line}</div>
          </div>
        ))}
        {(asked || kept) && data.alsoTakes && <div className="muted">{data.alsoTakes}</div>}
        {asked && (
          <div className="ready-checks">
            {data.checks.length > 0 ? (
              data.checks.map(check => (
                <span key={check.text} className={`ready-check${check.passed ? '' : ' ready-check-left'}`}>
                  {check.text}
                </span>
              ))
            ) : (
              <span className="ready-check ready-check-none">no check reported by its agents</span>
            )}
          </div>
        )}
        {data.waiting.count + data.waiting.decided > 0 && (
          <div className="ready-list">
            <div>{data.waiting.summary}</div>
            <button type="button" className="link-btn nodrag" onClick={() => openList?.()}>
              Open the list →
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

const JOB_WORD = {
  planned: '',
  next: 'NEXT',
  working: 'WORKING',
  waits: 'WAITS',
  done: 'DONE',
  failed: 'NOT DONE',
  stopped: 'STOPPED',
} as const
const openChat = (cid: string) => void useApp.getState().openConversation(cid)

/** A job of a night while you were away (slice 106), closed: its chat holds its agents, opened from here. */
export function AwayJobNode({ data, selected }: NodeProps<Node<AwayJobData & Record<string, unknown>>>) {
  const { job } = data
  const tone = job.state === 'working' ? 'running' : job.state === 'waits' ? 'approval' : 'idle'
  const chat = job.conversation_id
  return (
    <Card icon={<Moon size={13} />} title={job.title} label={JOB_WORD[job.state]} tone={tone} selected={selected}>
      <div className="node-said">
        {[job.team, job.state === 'done' ? doneSaid(job) : job.why].filter(Boolean).join(' · ')}
      </div>
      {chat && (
        <button type="button" className="link-btn nodrag" onClick={() => openChat(chat)}>
          ▸ open its chat
        </button>
      )}
    </Card>
  )
}

/** The morning's report of a night while you were away (slice 106): its own node, never written into the chat. */
export function AwayNode({ data, selected }: NodeProps<Node<AwayData & Record<string, unknown>>>) {
  const { away } = data
  // On screen: KOLONİ opened from now on does not go to it again (the morning's jump, App).
  const unseen = away.status === 'ended' && !away.seen_at ? away.id : null
  useEffect(() => {
    if (unseen) void api.post('/away/' + unseen + '/seen').catch(() => {})
  }, [unseen])
  const needs = (away.counts.waits ?? 0) > 0 || away.jobs.some(job => job.state === 'done' && job.kept.length > 0)
  return (
    <div className={`node away-node${selected ? ' node-selected' : ''}`}>
      <Handle type="target" position={Position.Left} isConnectable={false} />
      <div className="node-head">
        <span className="node-icon">
          <Moon size={13} />
        </span>
        <span className="node-title">{away.status === 'running' ? "While you're away" : 'While you were away'}</span>
        <span className="node-label mono">{away.status === 'running' ? 'WORKING' : needs ? 'NEEDS YOU' : 'DONE'}</span>
      </div>
      <div className="node-body nodrag nowheel">
        <AwayReport away={away} onOpen={openChat} />
      </div>
    </div>
  )
}
