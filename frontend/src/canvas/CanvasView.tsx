import {
  ArrowDown,
  ArrowRight,
  ArrowsInSimple,
  ArrowsOutSimple,
  ChartBarHorizontal,
  CornersOut,
  Crosshair,
  Question,
} from '@phosphor-icons/react'
import {
  Background,
  BackgroundVariant,
  ControlButton,
  Controls,
  type Edge,
  MarkerType,
  Position,
  type Node,
  type NodeChange,
  ReactFlow,
  type ReactFlowInstance,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { type ReactNode, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { ConvState } from '../state/applyEvent'
import type { CrewData } from './bestWay'
import { ChipBoard } from './chipPlaces'
import { CrewNode } from './CrewNode'
import { EmptyBee } from './EmptyBee'
import { isDrawn } from './drawn'
import { DrawnChart } from './DrawnChart'
import { AddNote, DrawnBar, DrawnGroup, DrawnText } from './DrawnNodes'
import { underBar, useDrawn } from './useDrawn'
import { type GraphEdge, type GraphNode, deriveGraph, type GroupData } from './deriveGraph'
import { LaneEdge, LevelEdge, type LineData } from './edges'
import { type Folds, agentOf, foldAll, foldGraph, isGroup, nodeOf, readFolds, unfold, writeFolds } from './foldGraph'
import {
  DASH,
  type Direction,
  FILES_HEAD,
  NODE_H,
  NODE_W,
  abreast,
  ARC_HOOK,
  crosses,
  bestColumns,
  EDGE,
  farthest,
  FIT_MAX_ZOOM,
  isWait,
  keepInside,
  layoutGraph,
  nearest,
  withPut,
} from './layout'
import { AgentNode, AttachmentNode, DiscussionNode, FilesNode, PlanNode, RequestNode } from './nodes'
import { useOutputs } from './outputs'
import { stoodOn } from './planLayout'
import { type StepData, withPlanMaps } from './planMap'
import { isMap } from './planLayout'
import { onCanvas, onShow, useTour, viewMoved } from './tour'
import { useTaken } from './useTaken'
import { WorkTools } from './WorkTools'
import { useWork } from './useWork'
import { asPut, isLine, onMap } from './work'
import { GoalNode, StepNode } from './PlanNodes'
import { StepPanel } from './StepPanel'
import { SharedNode } from './SharedNode'
import { SAID, SAID_LINES, SaidBox } from './SaidBox'
import { saidSide } from './saidSide'
import { type Actions, NodeActions, ToggleGroup } from './toggleGroup'
import { talkColours } from '../agents/teamRun'
import { titleOf } from '../agents/agentStatus'
import { MOVED } from '../shell/move'
import { onPhone } from '../shell/phone'
import { usePanel } from '../shell/usePanel'
import { Legend } from './Legend'
import { TimelineStrip } from './TimelineStrip'
import { TurnList } from './TurnList'
import {
  ALL_ZOOM,
  MAX_ZOOM,
  MIN_ZOOM,
  READ_ZOOM,
  type Rect,
  type Size,
  type View,
  allIn,
  centredOn,
  headSeen,
  noBigger,
  fitNarrowed,
  freePart,
  HoverGate,
  keepInView,
  keepRow,
  keepWork,
  newestEnd,
} from './viewport'
import { answersOf, currentTurn, frontTurn, oneTurn, rowsInFront, turnOf, turnRows } from './turns'

// A line round its right between two cards one over the other, or with talk on it; an agent's line to its card (K-shared-bagli).
// (`round`: into a later row, with no arrow, as any line of the work.)
const edgeTypes = { lane: LaneEdge, round: LaneEdge, level: LevelEdge }

const nodeTypes = {
  step: StepNode,
  crew: CrewNode,
  goal: GoalNode,
  request: RequestNode,
  agent: AgentNode,
  discussion: DiscussionNode,
  plan: PlanNode,
  attachment: AttachmentNode,
  files: FilesNode,
  shared: SharedNode,
  drawnText: DrawnText,
  drawnChart: DrawnChart,
  drawnGroup: DrawnGroup,
}

interface Props {
  state: ConvState | null
  selectedId: string | null
  onSelect: (nodeId: string | null) => void
  onOpenNode?: (kind: string, refId: string) => void
  /** The turn the user picked to look at; null while the newest turn they started is drawn. */
  turnId?: string | null
  /** Pick a turn: from the turn list, or because something in another turn was selected. */
  onTurn?: (runId: string) => void
  /** Give a topic another name, from the turn list. Throws with the server's reason. */
  onRenameTopic?: (topicId: string, title: string) => Promise<void>
  /**
   * What lies open over the stage - an agent's window, by its agent - or null. It takes no
   * room from the canvas, so the canvas is told: a selected node is moved out from under it.
   */
  over?: string | null
  /** Where the button that opens the turn list is drawn: a place in the top bar; none, no list. */
  turnsIn?: HTMLElement | null
  /** What the empty canvas says while no chat is open. */
  noneOpen?: ReactNode
}

const TIMELINE_KEY = 'koloni-timeline-open'

function storedTimeline(): boolean {
  try {
    return localStorage.getItem(TIMELINE_KEY) === '1'
  } catch {
    return false
  }
}

const DIRECTION_KEY = 'koloni-canvas-direction'

function storedDirection(): Direction {
  try {
    return localStorage.getItem(DIRECTION_KEY) === 'right' ? 'right' : 'down'
  } catch {
    return 'down'
  }
}

/** Which way the work is drawn, kept in this browser, and its turn to the other. */
function useDirection() {
  const [direction, setDirection] = useState(storedDirection)
  const down = direction === 'down'
  const turn = () => {
    const next = down ? 'right' : 'down'
    setDirection(next)
    try {
      localStorage.setItem(DIRECTION_KEY, next)
    } catch {
      // it just is not kept
    }
  }
  return { direction, down, turn }
}

/** Among the canvas's buttons: which way the work goes, and a click to the other. */
function DirectionButton({ down, onTurn }: { down: boolean; onTurn: () => void }) {
  return (
    <ControlButton
      title={down ? 'The work goes down: draw it to the right' : 'The work goes to the right: draw it down'}
      aria-label={down ? 'Draw the work to the right' : 'Draw the work down'}
      onClick={onTurn}
    >
      {down ? <ArrowDown /> : <ArrowRight />}
    </ControlButton>
  )
}

type Sizes = Record<string, { width: number; height: number }>

/** How long the view takes to a fit. */
const fitTime = () => (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 0 : 200)
/** How close the view comes when it goes to a node selected from elsewhere. */
const CENTRE_ZOOM = 0.8

/**
 * What lies over the stage (`.stage`, which the canvas fills) without narrowing it: the chat,
 * which floats over its corner, and an agent's window -
 * where each really is (slice 38e) -, and in a narrow window the inspector.
 */
const OVER = '.chat, .agent-window, .inspector'
/** What the turn is drawn clear of: the chat and the canvas's buttons. */
const CHAT = '.chat, .react-flow__controls'

/** Half of a talk's count, which sits on its line, and a little room. */
const COUNT = 26
/** How long the canvas's width stands still before the rows are worked out for it. */
const STILL_MS = 250

/** As a node is drawn at work: an agent running or waiting on its own, a node whose calls run. */
function atWork(data: object): boolean {
  const { status, running } = data as { status?: unknown; running?: unknown }
  return status === 'running' || status === 'waiting' || running === true
}

/** The node of the last answer's Orchestrator, of a request of several answers or drawn as a map; null for any other. */
function lastOf(state: ConvState, runId: string, map: boolean): string | null {
  const run = state.runs.find(one => one.id === runId)
  const runs = run ? answersOf(state, run) : []
  if (runs.length < 2 && !map) return null
  const leads = runs.flatMap(one => state.agents.filter(a => a.run_id === one.id && a.depth === 0))
  return leads.length > 0 ? `agent:${leads[leads.length - 1].id}` : null
}

/** Where those lie, measured from the corner of the part of the stage the turn is drawn on. */
function lyingOver(flow: HTMLElement | null, over = OVER): Rect[] {
  if (!flow) return []
  const corner = flow.getBoundingClientRect()
  // (On a phone the chat has a tab of its own: it never lies over the canvas that is shown.)
  const chat = onPhone() ? flow.closest('.stage')?.querySelector('.chat') : null
  // (The inspector stands beside the stage, or over it.)
  return Array.from(flow.closest('.stage')?.parentElement?.querySelectorAll(over) ?? [])
    .filter(element => element !== chat)
    .map(element => {
      const box = element.getBoundingClientRect()
      return { x: box.left - corner.left, y: box.top - corner.top, width: box.width, height: box.height }
    })
    .filter(box => box.width > 0 && box.height > 0) // (a closed panel lies over nothing)
}

/** A line that goes round the rows (`ways`), foot to top: with an arrow where it says something, none on a line of the work. */
const roundLine = (e: GraphEdge, data: LineData): Partial<Edge> => ({
  type: e.talk || e.messages || e.findings !== undefined || isWait(e) ? 'lane' : 'round',
  sourceHandle: undefined,
  targetHandle: undefined,
  data,
})

/**
 * An approved plan's line straight down to the Lead under it, or a message's to its plan under it: a relation, not a
 * flow - no arrow, no tab stop, nothing read out.
 */
const planLine = (e: GraphEdge): Edge => ({
  id: e.id,
  source: e.source,
  target: e.target,
  type: 'straight',
  sourceHandle: 'plan-out',
  targetHandle: 'plan-in',
  focusable: false,
  selectable: false,
  domAttributes: { 'aria-hidden': true },
  style: { stroke: 'var(--border-strong)', strokeWidth: 1.5, strokeDasharray: DASH.plan },
})

/** A card stands by its agent, and is lit, not selected (K-shared-bagli); a step has a button of its own. */
const standing = (n: GraphNode) =>
  n.kind === 'shared'
    ? { draggable: false, selectable: false, focusable: false }
    : (isStep(n) || n.kind === 'crew') && { selectable: false, focusable: false }
const classOf = (faded: boolean, marked: boolean) =>
  `${faded ? 'canvas-faded' : ''}${marked ? ' work-marked' : ''}`.trim()
/** The place the user is taken to, by a ring round it. */
const ringed = (nodes: Node[], id: string | null) =>
  nodes.map(node => (node.id === id ? { ...node, className: `${node.className ?? ''} canvas-taken`.trim() } : node))
const isStep = (n: GraphNode | undefined) => n?.kind === 'step' || n?.kind === 'goal'

/** The graph with its steps as big as they were measured to be. */
function measured({ nodes, edges }: { nodes: GraphNode[]; edges: GraphEdge[] }, sizes: Sizes) {
  if (!nodes.some(isStep)) return { nodes, edges }
  return { nodes: nodes.map(n => (isStep(n) && sizes[n.id] ? { ...n, size: sizes[n.id] } : n)), edges }
}

/** A talk line's two ends, in one order: who talked with whom, whichever spoke first. */
const pairOf = (e: GraphEdge) => [e.source, e.target].sort((a, b) => a.localeCompare(b)).join('|')

/** Talk on a line: whether it is drawn as talk - one of edges.tsx's lines - and its pair's colour. */
const talkOf = (e: GraphEdge, drawn: Partial<Edge>, talkHues: Map<string, string>) => ({
  talking: !!e.talk && !!e.messages && !!drawn.type,
  talkHue: e.talk && e.messages ? talkHues.get(pairOf(e)) : undefined,
})

/**
 * A line's colour: a card's, findings', its talk pair's, at work or handed, a member's to its discussion
 * (talk with no messages: its own colour, not a sub-agent's grey - the user's, 21 Nov), or none of those.
 */
const edgeColour = (e: GraphEdge, talkHue: string | undefined, talking: boolean): string =>
  e.shared
    ? e.shared.colour
    : e.findings !== undefined
      ? e.past
        ? 'var(--border-strong)'
        : 'var(--accent)'
      : (talkHue ??
        (talking
          ? 'var(--tool-team)'
          : e.active || e.handed
            ? 'var(--accent)'
            : e.talk
              ? 'var(--member-line)'
              : 'var(--border-strong)'))

/** A line's classes: it waits, carries findings, hands a file on, and is lit or faded while something is; none, undefined. */
const edgeClass = (e: GraphEdge, lit: GraphEdge[] | null): string | undefined =>
  [
    e.waits && 'edge-waits',
    e.findings !== undefined && 'edge-findings',
    e.past && 'edge-past',
    e.handed && 'edge-handed',
    lit && (lit.includes(e) ? 'edge-lit' : 'edge-faded'),
  ]
    .filter(Boolean)
    .join(' ') || undefined

/** Which sides findings leave and come in at: those that face each other, or, with `others` between, one side of both. */
function foundEnds(s: Rect, t: Rect, others: Rect[], down: boolean): Pick<Edge, 'sourceHandle' | 'targetHandle'> {
  const [from, to] = [s, t].map(box => ({ x: box.x + box.width / 2, y: box.y + box.height / 2 }))
  if (crosses({ x1: from.x, y1: from.y, x2: to.x, y2: to.y }, others)) return { targetHandle: 'side-in' }
  return (down ? to.x < from.x : to.y < from.y)
    ? { sourceHandle: 'up-out', targetHandle: 'up-in' }
    : { sourceHandle: 'found-out', targetHandle: 'found-in' }
}

/** What a line React Flow draws says on it: its messages, counted. */
const edgeLabel = (e: GraphEdge): string | undefined =>
  e.messages ? `${e.messages} message${e.messages > 1 ? 's' : ''}` : undefined

/** How thick a line is: lit, at work or talk or to a card, waiting, or any other. */
const edgeWidth = (e: GraphEdge, lit: GraphEdge[] | null, talking: boolean): number =>
  lit?.includes(e) ? 3 : e.active || talking || e.shared || e.step ? 2 : e.waits || e.past ? 1 : 1.5

/** How a line is dashed, by what it is (`DASH`); undefined, a solid line. */
const edgeDash = (e: GraphEdge, talking: boolean): string | undefined =>
  e.step
    ? e.step === 'waits'
      ? DASH.step
      : undefined
    : e.shared
      ? e.shared.dotted
        ? DASH.shared
        : undefined
      : talking
        ? DASH.talkLine
        : e.handed
          ? DASH.handed
          : e.findings !== undefined
            ? DASH.findings
            : e.waits
              ? DASH.waits
              : e.talk
                ? DASH.talk
                : e.spawn
                  ? DASH.spawn
                  : undefined

/** What lights its lines and the nodes at their ends when picked. */
const FOCUSED: ReadonlySet<string> = new Set(['agent', 'discussion'])

/** What is in focus: the talk line whose words are shown, else the card lit, else the agent or discussion picked. */
function focusOf(
  byId: Map<string, GraphNode>,
  talkEdge: GraphEdge | undefined,
  lightId: string | null,
  shown: GraphNode | undefined,
  hovered?: GraphEdge,
): string | null {
  return (
    talkEdge?.id ??
    hovered?.id ??
    (lightId && byId.has(lightId) ? lightId : null) ??
    (shown && FOCUSED.has(shown.kind) ? shown.id : null)
  )
}

/** The lines lit by what is in focus, and the nodes - null while nothing is. */
function litOf({ edges }: { edges: GraphEdge[] }, focus: string | null) {
  const lit = focus ? edges.filter(e => e.id === focus || e.source === focus || e.target === focus) : null
  const litNodes = lit && new Set([focus!, ...lit.flatMap(e => [e.source, e.target])])
  return { lit, litNodes }
}

/**
 * Who said what on what is lit (W's box): to and from the agent picked, or on the talk line. Null while neither is.
 */
function saidOn(
  state: ConvState | null,
  talkEdge: GraphEdge | undefined,
  shown: GraphNode | undefined,
  endsOf: (id: string) => Set<string>,
) {
  if (!state || !(talkEdge || shown?.kind === 'agent')) return null
  const [a, b] = talkEdge ? [endsOf(talkEdge.source), endsOf(talkEdge.target)] : [endsOf(shown!.id), null]
  const meets = (one: string, other: string) => a.has(one) && (!b || b.has(other))
  return state.channelMessages
    .filter(m => SAID.has(m.kind) && (meets(m.from_agent_id, m.to_agent_id) || meets(m.to_agent_id, m.from_agent_id)))
    .slice(-SAID_LINES)
}

/**
 * The canvas draws one message's work at a time: the one picked - in Recent (in the top bar),
 * or in the chat, by a click or its ⋯ - and otherwise the newest that waits, is at work or did
 * work (slice 107). No other turn's nodes are drawn, so turns cannot lie on each other.
 *
 * Mount with `key` set to the conversation id so drags and viewport reset per conversation.
 */
export function CanvasView({
  state,
  selectedId,
  onSelect,
  onOpenNode,
  turnId = null,
  onTurn,
  onRenameTopic,
  over = null,
  turnsIn = null,
  noneOpen,
}: Props) {
  const conversationId = state?.conversation.id
  const rows = useMemo(() => (state ? turnRows(state) : []), [state])
  // (An answer a report woke is picked as the turn it is drawn in.)
  const current = currentTurn(rows, state && (turnId ? turnOf(state, turnId) : frontTurn(rowsInFront(state, rows))))
  // The topic of the message drawn: of the user's own, it is renamed from Recent.
  const topicId = state?.runs.find(run => run.id === current)?.topic_id
  const topic = state?.topics.find(one => one.id === topicId && one.trigger_id === null) ?? null
  // K-ortak-klasor: the shared folder - what of it an old chat's turn wrote is on the cards (K-shared-bagli).
  const outputs = useOutputs(state)
  const whole = useMemo(
    () => (state ? withPlanMaps(state, deriveGraph(state, outputs)) : { nodes: [], edges: [] }),
    [state, outputs],
  )
  const own = useMemo(() => oneTurn(whole, current), [whole, current])
  // Groups the user opened or closed by hand; the rest open and close by what they are doing.
  const [folds, setFolds] = useState<Folds>(() => (conversationId ? readFolds(conversationId) : {}))
  const { direction, down, turn } = useDirection()
  // What React Flow measured each node to be. The nodes are rebuilt from the records on
  // every render, and a node handed back without its size is hidden until measured again.
  const [sizes, setSizes] = useState<Sizes>({})
  // What the Orchestrator and the user drew, beside the work - or alone.
  const taken = useTour(onCanvas) // where the Orchestrator takes the user (tour.ts)
  const drawings = useDrawn(state, () => hold(), { nodes: own.nodes, sizes, down, picked: selectedId, taken })
  const { shown: parts, show: showDrawn, writes, records, boxes, asking } = drawings
  const alone = parts === 'drawings'
  // The turn as it is drawn.
  const folded = useMemo(
    () => (alone ? { nodes: [], edges: [] } : asPut(foldGraph(own, folds), records, boxes, asking)),
    [own, folds, alone, records, boxes, asking],
  )
  const graph = useMemo(() => measured(folded, sizes), [folded, sizes])
  // The request's steps are drawn as a map (planMap.ts).
  const map = isMap(graph.nodes)
  // What of it the map lays out: the rest stands in groups of the Canvas.
  const base = useMemo(() => onMap(graph, boxes), [graph, boxes])
  // Going down, how many agents stand side by side: what the canvas's width has room for (`recount`).
  const [columns, setColumns] = useState(5)
  const auto = useMemo(() => layoutGraph(base.nodes, base.edges, direction, columns), [base, direction, columns])
  // The talk line whose words are shown, by its edge's id: it and its two agents stay lit (K-canvas-dili) - while the
  // selection it was picked under stands: another, made here or elsewhere, ends it.
  const [talk, setTalk] = useState<{ line: string; under: string | null } | null>(null)
  const talkLine = talk?.under === selectedId ? talk.line : null
  // K-shared-bagli: a card picked: it, its agent and its line stay lit - as a talk line does.
  const [light, setLight] = useState<{ id: string; under: string | null } | null>(null)
  const lightId = light?.under === selectedId ? light.id : null
  // A talk line hovered or focused (its 💬, or the line): it and its two cards are marked, as a talk line picked; and where
  // each 💬 sits, none over another (`chipPlaces`).
  const [hover, setHover] = useState<string | null>(null)
  // (None from a line that a pan of the canvas's own moved under a still pointer: `HoverGate`.)
  const gate = useMemo(() => new HoverGate(), [])
  const chips = useMemo(() => new ChipBoard(), [])
  const selectedNow = useRef(selectedId)
  useEffect(() => {
    selectedNow.current = selectedId
  })
  // Only nodes the user or the Orchestrator put somewhere have a place of their own, kept with the chat; the rest follow the
  // layout - or the box they belong to (`withPut`) -, and make way for those.
  const work = useWork({ drawings, nodes: graph.nodes, base, auto, sizes, state })
  const { corner } = work
  // The layout as it is drawn: what belongs to a box that was dragged goes with it, live.
  const laid = withPut(base.nodes, base.edges, auto, work.puts)
  const flow = useRef<ReactFlowInstance | null>(null)
  const userMoved = useRef(false)
  const container = useRef<HTMLDivElement>(null)
  // A node selected from elsewhere that the view still has to go to; and what was
  // selected by a click on the canvas itself, which the view does not move for.
  const centre = useRef<string | null>(null)
  const clicked = useRef<string | null>(null)
  // The node the view was last sent to, until the user moves the view themselves.
  const sent = useRef<string | null>(null)

  // Of a request of several answers the last one's Orchestrator, by its node: with what is at work, its newest end; null
  // for a request of one, always drawn whole.
  const lastAnswer = useRef<string | null>(null)
  useEffect(() => {
    lastAnswer.current = state && current && !alone ? lastOf(state, current, map) : null
  })
  // The user asked for all of it (Fit View): new work does not take that view from them.
  const wantsAll = useRef(false)

  // The node that is selected, while it is a node of the turn drawn: the one to keep in view.
  const selectedNode = useRef<string | null>(null)
  // How wide the stage has been at its widest since the window last changed size: narrower
  // than that, a panel is open beside it - which is no reason to draw the turn smaller.
  const full = useRef(0)
  const windowResized = useRef(false)
  // The stage is hidden (no width: the project's settings are shown over it), and whether a
  // fit was wanted meanwhile - new work came - to be made when it is shown again.
  const hidden = useRef(false)
  const fitMissed = useRef(false)

  const stageSize = useCallback((): Size | null => {
    const el = container.current
    return el ? { width: el.clientWidth, height: el.clientHeight } : null
  }, [])
  /** Where a node of the turn is and how big, in the turn's own measure; null while it is not drawn or laid out. */
  const rectOf = useCallback((id: string | null): Rect | null => {
    const node = id ? flow.current?.getInternalNode(id) : undefined
    if (!node?.measured.width || !node.measured.height) return null
    return { ...node.internals.positionAbsolute, width: node.measured.width, height: node.measured.height }
  }, [])
  /** The part of the stage the turn is drawn in: all of it but what the chat covers. */
  const roomIn = useCallback((stage: Size): Rect => underBar(freePart(stage, lyingOver(container.current, CHAT))), [])
  /** The nodes at work, taken together: kept in view as the stage changes; null while none is. On a map its steps at work,
   *  not their Orchestrator - of those too far apart to be read together the middle one: between them none is in view. */
  const running = useCallback((): Rect | null => {
    const nodes = (flow.current?.getNodes() ?? []).filter(node => atWork(node.data) && node.measured?.width)
    if (!nodes.length) return null
    const steps = nodes.filter(node => node.type === 'step' || node.type === 'crew')
    const all = flow.current!.getNodesBounds(steps.length ? steps : nodes)
    const stage = stageSize()
    const apart = steps.length > 1 && stage && all.width * READ_ZOOM > roomIn(stage).width - 2 * EDGE
    return apart ? rectOf(steps[steps.length >> 1].id) : all
  }, [stageSize, roomIn, rectOf])
  const drawn = useRef(base)
  // A box is being dragged: nothing moves under it.
  const dragging = useRef(false)
  /** The rows of agents for the canvas's width - at its full one, whatever panel is open beside it, as a fit has it. Not
   *  while the user drags, nor once the view is theirs: nothing moves under what they look at. */
  const recount = useCallback(() => {
    const stage = stageSize()
    if (!stage?.width || userMoved.current || dragging.current) return
    const { width, height } = roomIn(stage)
    const room = { width: width + Math.max(full.current - stage.width, 0), height }
    const { nodes, edges } = drawn.current
    setColumns(now => (nodes.length > 0 ? bestColumns(nodes, edges, room, now) : now))
  }, [stageSize, roomIn])
  // (Before it is painted: the rows are right from the start, and as agents come.)
  useLayoutEffect(() => {
    drawn.current = base
    if (down) recount()
  }, [base, down, recount])
  // How far left of the boxes, and over them, the lines go that run past the rows: part of the turn as its boxes are.
  const lines = useRef({ x: 0, y: 0 })
  // How far a map's lines run right of its boxes, and under them; and, the work going right, findings round a column.
  const far = useRef({ x: 0, y: 0 })
  useEffect(() => {
    const past = graph.edges.filter(e => laid.ways[e.id])
    const left = past.map(e => laid.ways[e.id].x - (e.messages ? COUNT : EDGE))
    const near = nearest(graph.nodes, laid)
    lines.current = { x: Math.min(0, ...left, near.x), y: near.y }
    const found = graph.edges.filter(e => !down && e.findings !== undefined && laid.positions[e.source])
    const right = found.map(e => laid.positions[e.source].x + NODE_W + ARC_HOOK * 2)
    far.current = map ? farthest(graph.nodes, laid) : { x: Math.max(0, ...right), y: 0 }
  })
  /** Every node of the turn, and the lines beside its rows, taken together; null while there is none, or one is not laid out yet. */
  const turnBounds = useCallback((): Rect | null => {
    const nodes = flow.current?.getNodes() ?? []
    if (nodes.length === 0 || nodes.some(node => !node.measured?.width)) return null
    const bounds = flow.current?.getNodesBounds(nodes)
    if (!bounds) return null
    const [x, y] = [Math.min(bounds.x, lines.current.x), Math.min(bounds.y, lines.current.y)]
    const width = Math.max(bounds.x + bounds.width, far.current.x) - x
    return { x, y, width, height: Math.max(bounds.y + bounds.height, far.current.y) - y }
  }, [])

  /** A view for the box picked: with those beside it as the work goes down (`keepRow`) - in a view of the user's own the
   *  box alone -, and with what is at `work`. */
  const kept = useCallback(
    (view: View, stage: Size, work: Rect | null): View => {
      const covers = lyingOver(container.current)
      const node = rectOf(selectedNode.current)
      const inBox = flow.current?.getNode(selectedNode.current ?? '')?.parentId
      if (!node || !down || inBox || (userMoved.current && !sent.current))
        return keepWork(view, stage, node, work, covers)
      const row = (flow.current?.getNodes() ?? [])
        .filter(one => !one.parentId && !isDrawn(one.id) && one.id !== selectedNode.current)
        .flatMap(one => rectOf(one.id) ?? [])
        .filter(one => one.y < node.y + node.height && node.y < one.y + one.height)
      const at = keepRow(view, stage, node, row, lyingOver(container.current, `${OVER}, .react-flow__controls`))
      return keepWork(at.view, stage, at.held, work, covers)
    },
    [rectOf, down],
  )

  /** Where a request of several answers that does not fit at a size that can be read is looked at - at `least`, where
   *  that is larger; null where it fits, or is of one answer. */
  const longView = useCallback(
    (bounds: Rect, stage: Size, least = READ_ZOOM): View | null => {
      const instance = flow.current
      if (!instance || !lastAnswer.current) return null
      const zoom = Math.max(least, READ_ZOOM)
      const part = roomIn(stage)
      if (wantsAll.current) return allIn(bounds, part)
      const end = newestEnd(bounds, part, zoom, running() ?? rectOf(lastAnswer.current), down)
      // (A node picked is being read: new work at the end does not take it away.)
      const node = rectOf(selectedNode.current)
      if (!end || !node) return end
      const view = instance.getViewport()
      // (Never as small as Fit View leaves it.)
      return keepInView({ ...view, zoom: Math.max(view.zoom, zoom) }, stage, node, lyingOver(container.current))
    },
    [roomIn, running, rectOf, down],
  )

  // Till when the view is on its way to a fit: read on the way, it is neither kept nor moved from (84b2 - the follow of the
  // nodes at work read a zoom half way and kept it). A settle asked for meanwhile
  // is made once it is there (`later`).
  const fitting = useRef(0)
  const later = useRef(0)
  useLayoutEffect(() => {
    return () => {
      window.clearTimeout(later.current)
      const instance = flow.current
      flow.current = null
      // Stop any animated fit before React Flow detaches its viewport and the animation retains the old canvas.
      if (instance) void instance.setViewport(instance.getViewport())
    }
  }, [])
  /**
   * Take the whole turn into view, beside the chat. On the stage at its full width with the
   * chat out of the way that is React Flow's own fit; on one a panel has narrowed the turn is
   * drawn no smaller than it would be there.
   */
  const fit = useCallback(() => {
    const instance = flow.current
    if (!instance) return
    const stage = stageSize()
    if (!stage) return
    if (!stage.width) return void (fitMissed.current = true)
    const room = roomIn(stage)
    const duration = fitTime()
    if (
      !lastAnswer.current &&
      stage.width >= full.current &&
      room.width === stage.width &&
      room.height === stage.height
    ) {
      fitting.current = performance.now() + duration
      return void instance.fitView({ duration, minZoom: MIN_ZOOM, maxZoom: FIT_MAX_ZOOM })
    }
    let tries = 0
    const narrowed = () => {
      if (flow.current !== instance) return
      const [around, bounds] = [stageSize(), turnBounds()]
      if (!around?.width) return
      // Not laid out yet: it was drawn a moment ago.
      if (!bounds) return void (tries++ < 30 && requestAnimationFrame(narrowed))
      const part = roomIn(around)
      const view = lastAnswer.current
        ? (longView(bounds, around) ?? allIn(bounds, part))
        : // (As wide as that part would be on the stage at its full width.)
          fitNarrowed(bounds, part, part.width + full.current - around.width, rectOf(selectedNode.current) ?? running())
      fitting.current = performance.now() + duration
      void instance.setViewport(selectedNode.current ? kept(view, around, null) : view, { duration })
    }
    narrowed()
  }, [stageSize, turnBounds, rectOf, running, roomIn, longView, kept])
  /**
   * A panel opened or closed beside the stage, the chat grew or shrank over it, or a window
   * opened over it: with none selected, and the view not the user's own, the turn is kept
   * centred beside the chat - a long request at its newest end; the selected node and, until the user moves the view,
   * the nodes at work of a request of one answer are kept in view, clear of what lies over the stage - the zoom stays
   * unless they do not fit, and then goes out only as far as that needs (keepWork).
   */
  const settle = useCallback(
    function settleNow(onlySelected = false) {
      const wait = fitting.current - performance.now()
      if (wait > 0) {
        window.clearTimeout(later.current)
        later.current = window.setTimeout(() => settleNow(onlySelected), wait)
        return
      }
      const [instance, stage] = [flow.current, stageSize()]
      if (!instance || !stage?.width) return
      const view = instance.getViewport()
      const node = rectOf(selectedNode.current)
      const bounds = node || onlySelected || userMoved.current ? null : turnBounds()
      const centred = bounds
        ? (longView(bounds, stage, view.zoom) ?? centredOn(bounds, roomIn(stage), view.zoom))
        : view
      // B-149: the nodes at work stay in view.
      const work = userMoved.current || lastAnswer.current ? null : running()
      const next = kept(centred, stage, work)
      // (Straight there: the smooth way draws back a little on its way, and the zoom is to stay.)
      if (next !== view) void instance.setViewport(next, { duration: fitTime(), interpolate: 'linear' })
    },
    [stageSize, turnBounds, rectOf, running, roomIn, longView, kept],
  )
  /** Put a node in the middle of the canvas beside the chat, those beside it in sight too; false while it is not laid out yet. */
  const goTo = useCallback(
    (id: string): boolean => {
      const [instance, node, stage] = [flow.current, rectOf(id), stageSize()]
      if (!instance || !node || !stage?.width) return false
      // (In the middle of what the chat leaves free.)
      const part = roomIn(stage)
      const view = centredOn(node, part, noBigger(node, part, Math.max(instance.getZoom(), CENTRE_ZOOM)))
      void instance.setViewport(selectedNode.current === id ? kept(view, stage, null) : view, { duration: fitTime() })
      return true
    },
    [rectOf, stageSize, roomIn, kept],
  )

  // "Follow running": the nodes at work are kept in view as they change - until the user moves the view themselves.
  const [follow, setFollow] = useState(true)
  const working = graph.nodes
    .filter(n => atWork(n.data))
    .map(n => n.id)
    .join(' ')
  useEffect(() => {
    if (!follow || !working) return
    // (They are drawn and measured a frame from now.)
    const frame = requestAnimationFrame(() => {
      const [instance, stage, work] = [flow.current, stageSize(), running()]
      if (!instance || !stage?.width || !work || performance.now() < fitting.current) return
      const [view, node, bounds] = [instance.getViewport(), rectOf(selectedNode.current), turnBounds()]
      // (Of a long request its newest end; with a node picked there, only that one.)
      const end = bounds && !node ? longView(bounds, stage, view.zoom) : null
      const next = end ?? kept(view, stage, node && lastAnswer.current ? null : work)
      if (next !== view) void instance.setViewport(next, { duration: fitTime() })
    })
    return () => cancelAnimationFrame(frame)
  }, [follow, working, stageSize, running, rectOf, turnBounds, longView, kept])
  const {
    open: legendOpen,
    setOpen: openLegend,
    close: closeLegend,
    button: legendButton,
    panel: legendPanel,
  } = usePanel()
  // The turn's timeline, a strip under the canvas (slice 44): closed until opened, then kept so.
  const [timelineOpen, setTimelineOpen] = useState(storedTimeline)
  const timelineButton = useRef<HTMLButtonElement>(null)
  const showTimeline = (open: boolean) => {
    setTimelineOpen(open)
    try {
      localStorage.setItem(TIMELINE_KEY, open ? '1' : '0')
    } catch {
      // it just is not kept
    }
  }

  /** The view is the user's own now: nothing moves it until they give it back. */
  const theirs = () => {
    viewMoved(state)
    userMoved.current = true
    sent.current = null
    setFollow(false)
  }

  /** A drawn thing picked or written in: the view stays where it is, and the agent picked is let go of. */
  const hold = () => {
    theirs()
    onSelect(null)
  }

  /** Turned: laid out anew - what was dragged is there again once it is turned back -, the view the canvas's own again. */
  const turnIt = () => {
    turn()
    userMoved.current = false
    wantsAll.current = false
    centre.current = null
    sent.current = null
    recount()
  }

  const beside = drawings.from(corner)
  const nodeCount = graph.nodes.length + beside.nodes.length
  // How far the turn reaches, as laid out: it grows with no node added too - a card growing.
  const reach = useMemo(() => {
    const inside = new Set(graph.nodes.filter(n => n.parent).map(n => n.id))
    return (
      Object.entries(auto.positions)
        .filter(([id]) => !inside.has(id))
        // (As measured where the layout does not size it.)
        .reduce((far, [id, at]) => {
          const size = auto.sizes[id] ?? sizes[id] ?? { width: NODE_W, height: NODE_H }
          return Math.max(far, down ? at.y + size.height : at.x + size.width)
        }, 0)
    )
  }, [graph.nodes, auto, sizes, down])
  useEffect(() => {
    // Keep new work in view until the user takes over the viewport.
    if (nodeCount > 0 && !userMoved.current && !centre.current) requestAnimationFrame(fit)
  }, [nodeCount, reach, direction, columns, fit, parts])

  useEffect(() => {
    // Another turn is drawn: it is fitted, wherever the view was left on the one before - not from under a note being written.
    if (writes.current) return
    userMoved.current = false
    wantsAll.current = false
    recount()
    if (current && !centre.current) requestAnimationFrame(fit)
  }, [current, fit, recount, writes])

  useEffect(() => {
    // The stage narrows when the inspector opens: the turn is not drawn smaller for that. It
    // is fitted anew only when the window itself changed size, or the stage is wider than it
    // has been.
    const el = container.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const onWindow = () => {
      windowResized.current = true
      // (Whoever watches the stage hears of it within this frame; after that it is a panel again.)
      requestAnimationFrame(() => requestAnimationFrame(() => (windowResized.current = false)))
    }
    let was: DOMRect | null = null
    /** The stage's corner moved (it reaches under the chat, or ends beside it; a line came over it): in a view of the user's own the boxes stay. */
    const holdPlace = () => {
      const now = el.getBoundingClientRect()
      const by = was && { x: was.left - now.left, y: was.top - now.top }
      was = now
      const view = flow.current?.getViewport()
      if (view && by && (by.x || by.y) && userMoved.current)
        void flow.current?.setViewport({ ...view, x: view.x + by.x, y: view.y + by.y })
    }
    let still = 0
    const widthSettled = () => {
      window.clearTimeout(still)
      still = window.setTimeout(recount, STILL_MS)
    }
    const observer = new ResizeObserver(() => {
      widthSettled()
      const stage = stageSize()
      if (!stage) return
      // Hidden: nothing is measured against a stage of no size; the view stays as it was.
      if (!stage.width) return void (hidden.current = true)
      if (hidden.current) {
        // Shown again: new work that came meanwhile is taken into view, unless the view is the user's own.
        hidden.current = false
        full.current = Math.max(full.current, stage.width)
        const missed = fitMissed.current
        fitMissed.current = false
        if (missed && !userMoved.current) fit()
        else settle()
        return
      }
      holdPlace()
      const anew = windowResized.current || stage.width > full.current
      full.current = windowResized.current ? stage.width : Math.max(full.current, stage.width)
      windowResized.current = false
      // A node the view was sent to stays in the middle of what is left of the stage.
      if (sent.current) goTo(sent.current)
      else if (!anew) settle()
      else if (!userMoved.current) fit()
    })
    observer.observe(el)
    // The chat over the stage, opened, closed or made taller; what it covers changed.
    const stage = el.closest('.stage')
    const chat = stage?.querySelector('.chat')
    if (chat) observer.observe(chat)
    // Moved, a window is no bigger: it says so itself (shell/move.ts), and what it covers changed.
    const onMoved = () => (sent.current ? goTo(sent.current) : settle())
    stage?.addEventListener(MOVED, onMoved)
    window.addEventListener('resize', onWindow)
    return () => {
      window.clearTimeout(still)
      observer.disconnect()
      stage?.removeEventListener(MOVED, onMoved)
      window.removeEventListener('resize', onWindow)
    }
  }, [fit, goTo, settle, stageSize, recount])

  useEffect(() => {
    // A window opened over the stage: a selected node under it is moved out from under it.
    if (!over) return
    // (It is on the page a frame from now.)
    const frame = requestAnimationFrame(() => settle(true))
    return () => cancelAnimationFrame(frame)
  }, [over, settle])

  useEffect(() => {
    // Nodes used to be expanded in place, and which ones was kept here: nothing reads it now.
    try {
      if (conversationId) localStorage.removeItem(`koloni-canvas-expanded:${conversationId}`)
    } catch {
      // storage is closed to the page
    }
  }, [conversationId])

  const remember = useCallback(
    (change: (folds: Folds) => Folds) =>
      setFolds(prev => {
        const next = change(prev)
        if (next !== prev && conversationId) writeFolds(conversationId, next)
        return next
      }),
    [conversationId],
  )

  // What is selected - here, in the chat, in the inspector or in an agent's window - is
  // drawn: the canvas goes to its turn, the closed boxes around it open, and the view goes
  // to it. Once per selection: the user can pick another turn, or close the box again,
  // without it springing back.
  // (A call, a command or a file is drawn as its agent: none is a node of its own - the user's, 5 Nov.)
  const shown = selectedId ? nodeOf(whole, agentOf(state, selectedId)) : undefined
  useEffect(() => {
    selectedNode.current = shown && shown.runId === current ? shown.id : null
  })
  /** A node drawn: its turn, and what it is folded in. */
  const bring = useCallback(
    (node: GraphNode) => {
      if (alone) showDrawn('both')
      if (node.runId !== current) onTurn?.(node.runId)
      remember(prev => unfold(oneTurn(whole, node.runId), prev, node.id))
    },
    [alone, showDrawn, whole, current, onTurn, remember],
  )
  const revealed = useRef<string | null>(null)
  useEffect(() => {
    if (!selectedId) {
      // Let go: the view the canvas moved for it goes back - not one of the user's own.
      if (revealed.current && (sent.current || !userMoved.current)) {
        sent.current = null
        userMoved.current = false
        requestAnimationFrame(fit)
      }
      revealed.current = null
    }
    // (Not a node yet, perhaps: its records may still be on their way.)
    if (!selectedId || !shown || revealed.current === selectedId) return
    revealed.current = selectedId
    bring(shown)
    if (clicked.current !== selectedId) centre.current = shown.id
    // (The view was sent to another: it is this one's now.)
    else if (sent.current) sent.current = shown.id
    clicked.current = null
  }, [selectedId, shown, bring, fit])

  // Where the Orchestrator takes the user, and whether what it drew is in their sight (useTaken.ts).
  const placeOf = (id: string | null) => drawings.standsAs(id) ?? nodeOf(whole, id ?? '')?.id ?? null
  useTaken(
    centre,
    id => {
      const node = nodeOf(whole, id)
      if (node) bring(node)
      else if (parts === 'work') showDrawn('both')
      return placeOf(id)
    },
    id => {
      const [stage, view, node] = [stageSize(), flow.current?.getViewport(), placeOf(id)]
      if (!node || !stage || performance.now() < fitting.current) return null
      if (!stage.width || parts === 'work' || !onShow(state)) return false
      const rect = rectOf(node)
      return rect && view ? headSeen(view, stage, rect, lyingOver(container.current)) : null
    },
  )

  useEffect(() => {
    // A box picked is kept in sight where the stage did not change for it: in a narrow window the inspector slides over it.
    if (!selectedId) return
    const slid = window.setTimeout(() => {
      if (sent.current || !userMoved.current) settle(true)
    }, STILL_MS)
    return () => window.clearTimeout(slid)
  }, [selectedId, settle])

  useEffect(() => {
    const id = centre.current
    // (One that is drawn waits for its size: the place it gets beside the others rests on it.)
    if (!id || !(isDrawn(id) ? drawings.hasSize(id) : graph.nodes.some(n => n.id === id))) return
    let tries = 0
    let frame = 0
    const go = () => {
      if (!goTo(id)) {
        // Not laid out yet: it was drawn a moment ago.
        if (tries++ < 30) frame = requestAnimationFrame(go)
        return
      }
      centre.current = null
      sent.current = id
      userMoved.current = true // the view is where it was sent; new work does not pull it away
      setFollow(false)
    }
    frame = requestAnimationFrame(go)
    return () => cancelAnimationFrame(frame)
  })

  const toggle = useCallback(
    (nodeId: string) => {
      const node = graph.nodes.find(n => n.id === nodeId)
      if (node && isGroup(node)) remember(prev => ({ ...prev, [nodeId]: !(node.data as GroupData).open }))
      // (An output card: unfolded, or folded again - K-belge-ciktilari.)
      else if (node?.kind === 'shared') remember(prev => ({ ...prev, [nodeId]: !prev[nodeId] }))
    },
    [graph.nodes, remember],
  )
  // The groups of the turn that is drawn, with something inside.
  const foldable = Object.keys(foldAll(own, true)).length > 0
  const pick = useCallback(
    (runId: string) => {
      userMoved.current = false
      wantsAll.current = false
      centre.current = null
      sent.current = null
      recount()
      if (alone) showDrawn('both')
      if (runId === current) fit()
      onTurn?.(runId)
    },
    [current, fit, onTurn, recount, alone, showDrawn],
  )
  const actions = useMemo<Actions>(
    () => ({
      showTalk: line => setTalk({ line, under: selectedNow.current }),
      hoverTalk: (line, byPointer) => {
        if (!byPointer || line === null || gate.open) setHover(line)
      },
      chips,
      light: id => setLight({ id, under: selectedNow.current }),
      openMemory: () => onOpenNode?.('memory', ''),
      openAgent: agentId => onOpenNode?.('agent', agentId),
    }),
    [onOpenNode, chips, gate],
  )
  const selectHere = useCallback(
    (id: string) => {
      clicked.current = id
      onSelect(id)
    },
    [onSelect],
  )

  // Where a node stands: where the layout, or the user, put it.
  const byId = new Map(graph.nodes.map(n => [n.id, n]))
  const rect = (id: string) => ({
    ...(laid.positions[id] ?? { x: 0, y: 0 }),
    ...(auto.sizes[id] ?? { width: NODE_W, height: NODE_H }),
    ...work.rectOf(id),
  })
  /**
   * How a line is drawn (`edges.tsx`); any other as React Flow draws it. B-133: talk is its bubble too (count, pair
   * colour, who, a click) - not "2 messages" -, and so is the Orchestrator's with a sub-agent it opened, on their spawn
   * line. The user's option A (21 Nov): two cards one over the other in a column - a member under its discussion or room,
   * an agent and the one whose file it waits for, two agents that talked (10 Dec, its 💬 in the middle of that side) - are
   * joined round their right (going down, their foot), on one line along that side, into the far one's side dot. K-shared-bagli: a line to its card, where the layout found it room - else none.
   * Going down, one that goes past a row goes round it (`ways`). Findings go straight from side to side of two next to each
   * other; going right, past others of the column, round its right too.
   * shortcut: going right, a member or a holder in another column keeps React Flow's curve, which can loop back; route it if that is seen.
   * shortcut: two places stacked in one column share one vertical at its right; give each place its own offset if they
   * are seen to tangle.
   */
  const lineOf = (e: GraphEdge): Partial<Edge> => {
    const [s, t] = [rect(e.source), rect(e.target)]
    const data: LineData = { messages: e.messages, last: e.last }
    if (e.shared)
      return laid.lines[e.id]
        ? { type: 'level', data: { line: laid.lines[e.id], colour: e.shared.colour } }
        : { hidden: true }
    if (laid.trunks[e.id]) {
      const forks = map && graph.edges.some(one => one !== e && one.findings !== undefined && one.source === e.source)
      return roundLine(e, { ...data, findings: e.findings, map, forks, points: laid.trunks[e.id] })
    }
    if (laid.ways[e.id]) return roundLine(e, { ...data, findings: e.findings, way: laid.ways[e.id] })
    if ((e.talk || isWait(e)) && abreast(s, t, down)) return { type: 'lane', targetHandle: 'side-in', data }
    if (e.findings !== undefined) {
      const others = graph.nodes.filter(n => laid.positions[n.id] && !n.parent && ![e.source, e.target].includes(n.id))
      const boxes = others.map(n => rect(n.id))
      return { type: 'lane', ...foundEnds(s, t, boxes, down), data: { ...data, findings: e.findings } }
    }
    if (e.messages) return { type: 'lane', data }
    // (Going down, square: a curve to one far beside runs flat along the tops of the others.)
    return down ? { type: 'round', data } : {}
  }
  // What is lit: the talk line whose words are shown, or the agent selected and its lines; the rest fades (W).
  // (A line of another turn's is not on this one.)
  const talkEdge = talkLine ? graph.edges.find(e => e.id === talkLine) : undefined
  const focus = focusOf(
    byId,
    talkEdge,
    lightId,
    shown,
    graph.edges.find(e => e.id === hover && e.messages),
  )
  const { lit, litNodes } = litOf(graph, focus)
  const faded = (id: string): boolean => {
    const node = byId.get(id)
    return !!litNodes && !litNodes.has(id) && !(node?.parent && !faded(node.parent))
  }
  // A box is as big as the layout made it; any other node is what was measured, or about a node's.
  const sizeOf = (id: string) => auto.sizes[id] ?? sizes[id] ?? { width: NODE_W, height: NODE_H }
  useLayoutEffect(() => chips.stand(stoodOn(graph.nodes, laid.positions, sizeOf)))
  const nodes: Node[] = graph.nodes.map(n => {
    const sized = auto.sizes[n.id] ?? work.sizeOf(n)
    const { x, y } = rect(n.id)
    const within = n.parent ? auto.sizes[n.parent] : undefined
    return {
      id: n.id,
      type: n.kind,
      // (React Flow measures its dots again where these change.)
      sourcePosition: down ? Position.Bottom : Position.Right,
      targetPosition: down ? Position.Top : Position.Left,
      // A box may have become smaller since a node inside it was dragged.
      position: within ? keepInside({ x, y }, sizeOf(n.id), within, FILES_HEAD) : { x, y },
      data: { ...n.data },
      // A box the layout sized is exactly that big; nothing waits to be measured.
      measured: sized ?? sizes[n.id],
      ...(sized && { width: sized.width, height: sized.height }),
      // A box is dragged by its header: the nodes inside it are dragged on their own.
      ...(isGroup(n) && { dragHandle: '.group-head' }),
      // Inside its box, and never dragged out of it.
      ...(n.parent && { parentId: n.parent, extent: 'parent' as const }),
      ...standing(n),
      // One call that is selected shows on the tool node that lists it.
      selected: n.id === (n.kind === 'step' ? selectedId : shown?.id),
      // An agent or a talk line picked: what is not its fades.
      className: classOf(faded(n.id), work.isMarked(n)),
    }
  })
  // The agent at a line's end.
  const endsOf = (id: string) => new Set([byId.get(id)?.agentId ?? ''])
  const said = saidOn(state, talkEdge, shown, endsOf)
  // (As its node calls it: the Lead the Orchestrator.)
  const nameOf = (agentId: string) => {
    const agent = state?.agents.find(a => a.id === agentId)
    return agent ? titleOf(agent.name || agent.role_name) : 'an agent'
  }
  // Who talked with whom: each pair of ends its own colour, on its line and its 💬 (the user, 27 Oct).
  const talkHues = talkColours([...new Set(graph.edges.filter(e => e.talk && e.messages).map(pairOf))])
  const whoOf = (id: string) => nameOf(byId.get(id)?.agentId ?? '')
  // Who talked on a line, its 💬 says - where both ends are someone.
  const whoOn = (e: GraphEdge) =>
    [e.source, e.target].every(id => byId.get(id)?.agentId) ? `${whoOf(e.source)} ↔ ${whoOf(e.target)}` : undefined
  const foundTo = (e: GraphEdge) => {
    const to = byId.get(e.target)
    if (to?.kind === 'crew' && e.ends) return nameOf(e.ends[1].replace(/^agent:/, ''))
    return to?.kind === 'step' ? `step ${(to.data as StepData).n}` : whoOf(e.target)
  }
  // (On a trunk many run on each other: those at work, and lit, over the rest.)
  const onTop = (e: GraphEdge) =>
    laid.trunks[e.id] ? Number(!!lit?.includes(e)) * 2 + Number(e.active) - Number(!!e.past) : 0
  const edges: Edge[] = graph.edges
    .filter(e => !e.plan && isLine(e, boxes, shown?.id))
    .sort((a, b) => onTop(a) - onTop(b))
    .map(e => {
      const drawn = lineOf(e)
      const { talking, talkHue } = talkOf(e, drawn, talkHues)
      const colour = edgeColour(e, talkHue, talking)
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        className: edgeClass(e, lit),
        ...drawn,
        // (Its label, drawn apart from the line, fades with it.)
        ...(drawn.type && {
          // (Who the two are, wherever there is talk on it: its 💬 names them.)
          data: {
            ...drawn.data,
            faded: !!lit && !lit.includes(e),
            ...(talkHue && { colour: talkHue }),
            ...(e.messages && { who: whoOn(e) }),
            ...(e.findings !== undefined && { to: foundTo(e), past: e.past, said: e.said, look: e.look, whys: e.whys }),
          },
        }),
        animated: e.active,
        // (Drawn by its own line where it is one of edges.tsx's.)
        label: drawn.type ? undefined : edgeLabel(e),
        labelStyle: { fill: 'var(--muted)', fontSize: 'var(--text-kicker)' },
        // The canvas's own background (there is no --canvas: that drew the label on black).
        labelBgStyle: { fill: 'var(--bg)' },
        // Which way the work, the findings and the talk go.
        ...(drawn.type &&
          drawn.type !== 'level' &&
          drawn.type !== 'round' && {
            markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14, color: colour },
          }),
        style: {
          // Findings handed on from the agent that found them: a dashed line in the accent, as all that
          // is under way. A file handed to an
          // agent (slice 85b): dashed, in the accent. Talk on a line of its own: in the talk colour of the canvas's
          // legend, dotted.
          stroke: colour,
          strokeWidth: edgeWidth(e, lit, talking),
          ...(talking && { strokeLinecap: 'round' as const }),
          // A hand-off to a sub-agent reads differently from an agent's own output.
          // A member's line to its discussion: a finer, dotted line. An agent that waits for a file another
          // holds: a thin dashed line to that agent, for as long as it waits. To a card: an agent's dotted.
          strokeDasharray: edgeDash(e, talking),
        },
      }
    })
  edges.push(
    ...graph.edges
      .filter(e => e.plan)
      .map(e => ({ ...planLine(e), className: lit && !lit.includes(e) ? 'edge-faded' : undefined })),
  )

  function onNodesChange(changes: NodeChange[]) {
    for (const change of changes) {
      if (drawings.changed(change, corner)) continue
      if (change.type === 'position' && change.position) {
        work.move(change.id, change.position, change.dragging)
      } else if (change.type === 'dimensions' && change.dimensions) {
        const { id, dimensions } = change
        setSizes(prev => ({ ...prev, [id]: dimensions }))
      }
    }
  }

  /** The box of what was said - only where something was: picking an agent that said nothing fades the rest, and that is all. */
  const saidBox = () =>
    said &&
    said.length > 0 && (
      <SaidBox
        {...saidSide()}
        title={
          talkEdge
            ? `${whoOf(talkEdge.source)} ↔ ${whoOf(talkEdge.target)}`
            : `What ${whoOf(shown!.id)} said and was told`
        }
        said={said}
        nameOf={nameOf}
        // (Its pair's colour: the line's it was said on - the agents', or the talk line's picked.)
        colourOf={m =>
          talkHues.get(
            [`agent:${m.from_agent_id}`, `agent:${m.to_agent_id}`].sort((a, b) => a.localeCompare(b)).join('|'),
          ) ??
          (talkEdge && talkHues.get(pairOf(talkEdge))) ??
          'var(--accent)'
        }
        // (The talk line's far end, or those who talked with the agent picked, on the left; the other on the right.)
        right={m => (talkEdge ? !endsOf(talkEdge.source).has(m.from_agent_id) : m.from_agent_id === shown?.agentId)}
        // (As a click on the empty canvas: the talk and the pick put away.)
        onClose={() => {
          setTalk(null)
          onSelect(null)
        }}
      />
    )
  /** No node of the turn drawn: no chat open, no message yet - the bee, once the conversation is read -, or no work of it
   *  on record. */
  const emptyNote = () =>
    nodeCount === 0 && (
      <div className="canvas-empty muted">
        {(noneOpen || (state && rows.length === 0)) && <EmptyBee />}
        {noneOpen ||
          (rows.length === 0
            ? 'No message yet. Write one to start.'
            : alone
              ? 'Nothing is drawn here now.'
              : 'Nothing of this message’s work is on record yet.')}
      </div>
    )
  /** The turn's timeline, under the canvas, while it is open. */
  const timelineStrip = () =>
    timelineOpen &&
    state &&
    current && (
      <TimelineStrip
        // (Another turn, another strip: no cost or time of the one before is said for it.)
        key={current}
        state={state}
        runId={current}
        onOpen={agentId => onOpenNode?.('agent', agentId)}
        onClose={() => {
          showTimeline(false)
          timelineButton.current?.focus()
        }}
      />
    )

  return (
    <div className="canvas">
      {turnsIn &&
        createPortal(
          <TurnList rows={rows} current={current} onPick={pick} topic={topic} onRename={onRenameTopic} />,
          turnsIn,
        )}
      <div
        className="canvas-flow"
        data-direction={direction}
        data-map={map || undefined}
        ref={container}
        onPointerMove={event => gate.moved(event.clientX, event.clientY)}
        onKeyDownCapture={event => {
          if (drawings.key(event)) return
          // Esc puts away the words of a talk line first; in the box of what was said, it and the pick.
          if (event.key === 'Escape' && (talkLine || (event.target as Element).closest('.canvas-said'))) {
            event.stopPropagation()
            setTalk(null)
            if (!talkLine) onSelect(null)
            return
          }
          // Esc on a node while something is selected closes the inspector, the focus staying on
          // the node (38b). Taken here: React Flow's own Esc would take the focus off it a frame later.
          if (event.key !== 'Escape' || !selectedId || !(event.target as Element).closest('.react-flow__node')) return
          event.stopPropagation()
          if (selectedId.startsWith('step:')) document.getElementById(selectedId)?.focus({ preventScroll: true })
          onSelect(null)
        }}
      >
        <ToggleGroup.Provider value={toggle}>
          <NodeActions.Provider value={actions}>
            <ReactFlow
              nodes={ringed([...nodes, ...beside.nodes], placeOf(taken))}
              edges={[...edges, ...beside.edges]}
              nodeTypes={nodeTypes}
              edgeTypes={edgeTypes}
              onInit={instance => {
                // React Flow may deliver this after the canvas has already closed.
                if (!container.current) return
                flow.current = instance
                // The first fit is the canvas's own, not React Flow's: it leaves out what the chat covers.
                if (!userMoved.current && !centre.current) requestAnimationFrame(fit)
              }}
              onNodesChange={onNodesChange}
              onNodeDragStart={() => void (dragging.current = true)}
              onNodeDragStop={() => void (dragging.current = false)}
              onEdgeMouseEnter={(_, edge) => {
                if (edge.data?.messages && gate.open) setHover(edge.id)
              }}
              onEdgeMouseMove={(_, edge) => {
                if (edge.data?.messages && gate.open) setHover(edge.id)
              }}
              onEdgeMouseLeave={() => setHover(null)}
              onNodeClick={(_, node) => {
                const source = graph.nodes.find(n => n.id === node.id)
                // (A card lights the two: K-shared-bagli.)
                if (source?.kind === 'shared') return setLight({ id: node.id, under: selectedNow.current })
                if (source?.kind === 'goal' || source?.kind === 'crew') return
                setTalk(null)
                setLight(null)
                if (isDrawn(node.id)) return hold()
                if (source?.kind === 'step') {
                  if (selectedId === node.id) document.getElementById(node.id)?.focus({ preventScroll: true })
                  return onSelect(selectedId === node.id ? null : node.id)
                }
                // A closed box with something waiting for the user inside opens at one click.
                if (source && isGroup(source)) {
                  const { open, attention } = source.data as GroupData
                  if (!open && attention) toggle(source.id)
                }
                selectHere(node.id)
              }}
              onNodeDoubleClick={(_, node) => {
                const source = graph.nodes.find(n => n.id === node.id)
                if (source) onOpenNode?.(source.kind, source.refId)
              }}
              onPaneClick={() => {
                setTalk(null)
                setLight(null)
                onSelect(null)
              }}
              onMoveStart={event => {
                // The canvas moved itself: no hover from a line it moves under a still pointer.
                if (!event) return gate.panned()
                theirs()
              }}
              nodesConnectable={false}
              deleteKeyCode={null}
              minZoom={ALL_ZOOM}
              maxZoom={MAX_ZOOM}
              proOptions={{ hideAttribution: true }}
            >
              <Background variant={BackgroundVariant.Dots} gap={20} color="var(--canvas-dot)" />
              {/* The zoom buttons move the view as a pan does: the canvas no longer follows the agents at work. At the
                  bottom right (slice 66): the open chat, at the left, covered them at the top left. The turn is drawn clear
                  of them (CHAT). */}
              <Controls
                showInteractive={false}
                showFitView={false}
                position="bottom-right"
                onZoomIn={theirs}
                onZoomOut={theirs}
              >
                {/* The canvas's own fit, not React Flow's: it leaves out what the chat covers. */}
                <ControlButton
                  className="react-flow__controls-fitview"
                  title="Fit View"
                  aria-label="Fit View"
                  onClick={() => {
                    userMoved.current = false
                    wantsAll.current = true
                    centre.current = null
                    sent.current = null
                    recount()
                    fit()
                  }}
                >
                  <CornersOut />
                </ControlButton>
                <DirectionButton down={down} onTurn={turnIt} />
                <AddNote chat={state} onAdd={() => void (centre.current = drawings.add())} />
                <ControlButton
                  title="Follow running: keep the agents at work in view"
                  aria-label="Follow running"
                  aria-pressed={follow}
                  onClick={() => {
                    if (!follow) userMoved.current = false
                    setFollow(!follow)
                  }}
                >
                  <Crosshair />
                </ControlButton>
                {/* (React Flow's ControlButton takes no ref: the same button, drawn here.) */}
                <button
                  ref={legendButton}
                  type="button"
                  className="react-flow__controls-button"
                  title="What the colours, lines and signs mean"
                  aria-label="Canvas legend"
                  aria-expanded={legendOpen}
                  onClick={() => (legendOpen ? closeLegend() : openLegend(true))}
                >
                  <Question />
                </button>
                <button
                  ref={timelineButton}
                  type="button"
                  className="react-flow__controls-button"
                  title="Timeline: the agents of this message’s work in time"
                  aria-label="Timeline"
                  aria-expanded={timelineOpen}
                  aria-controls="timeline"
                  onClick={() => showTimeline(!timelineOpen)}
                >
                  <ChartBarHorizontal />
                </button>
                {foldable && (
                  <>
                    <ControlButton
                      title="Collapse all"
                      aria-label="Collapse all"
                      onClick={() => remember(prev => ({ ...prev, ...foldAll(own, false) }))}
                    >
                      <ArrowsInSimple />
                    </ControlButton>
                    <ControlButton
                      title="Expand all"
                      aria-label="Expand all"
                      onClick={() => remember(prev => ({ ...prev, ...foldAll(own, true) }))}
                    >
                      <ArrowsOutSimple />
                    </ControlButton>
                  </>
                )}
              </Controls>
              <DrawnBar
                drawn={drawings}
                onShow={shown => {
                  userMoved.current = false
                  sent.current = null
                  showDrawn(shown)
                }}
              />
              <WorkTools node={graph.nodes.find(n => n.id === shown?.id)} edges={own.edges} drawings={drawings} />
              {saidBox()}
            </ReactFlow>
          </NodeActions.Provider>
        </ToggleGroup.Provider>
        {emptyNote()}
      </div>
      <StepPanel
        key={selectedId}
        state={state}
        node={graph.nodes
          .flatMap(node => [node, ...(node.kind === 'crew' ? (node.data as CrewData).hidden : [])])
          .find(node => node.id === selectedId)}
        onSelect={onSelect}
        onMemory={() => onOpenNode?.('memory', '')}
      />
      {timelineStrip()}
      {legendOpen && (
        <div
          ref={legendPanel}
          tabIndex={-1}
          className="allow-list-panel canvas-legend"
          role="dialog"
          aria-label="Canvas legend"
        >
          <Legend />
        </div>
      )}
    </div>
  )
}
