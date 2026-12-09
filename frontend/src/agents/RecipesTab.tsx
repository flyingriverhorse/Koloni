import {
  Background,
  BackgroundVariant,
  BaseEdge,
  type ConnectionLineComponentProps,
  type Edge,
  EdgeLabelRenderer,
  getBezierPath,
  type EdgeProps,
  Handle,
  MarkerType,
  type Node,
  type NodeProps,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  useStore,
  useUpdateNodeInternals,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useEffect, useRef, useState } from 'react'
import { errorText } from '../api/client'
import type {
  Provider,
  ReadyAdded,
  Recipe,
  RecipeDraft,
  RecipeGraph,
  RecipeStep,
  Recipes,
  Role,
  RoleModel,
  Team,
} from '../api/types'
import type { LoadModels } from '../models/ModelNameInput'
import { useSettings } from '../state/settings'
import {
  agentsLine,
  CHECKS,
  type End,
  END_NAMES,
  GROUP_HEAD,
  MARKS,
  START,
  type CandidatesWho,
  type Place,
  type Who,
  addEnd,
  addGroup,
  addStep,
  attachedOf,
  before,
  branches,
  changeEnd,
  checksLine,
  boardBounds,
  boardPlaces,
  drawnLoops,
  checkedEnds,
  combId,
  combStep,
  detach,
  changeStep,
  connect,
  disconnect,
  emptyGraph,
  gets,
  goesOn,
  groupWhy,
  kindOf,
  lastParts,
  loopBack,
  loopCurve,
  loopOf,
  joined,
  loopTargets,
  nameOf,
  place,
  remove,
  renameGroup,
  setLoop,
  stepRoles,
  summary,
  takesDrop,
  targets,
  tidy,
  waitFor,
} from './recipeGraph'
import { AttachedPanel, AttachTools } from './AttachedPanel'
import { cannotOf } from './chart'
import { attachedWords } from './combGeometry'
import { type CombData, RecipeComb } from './RecipeComb'
import { ChecksPanel } from './RecipeChecksPanel'
import { MoreReadyRecipes } from './MoreReadyRecipes'
import { RecipeHead } from './RecipeHead'
import { Cannot } from './roleParts'
import { byPart, notYet, refusedOf } from './recipeRefused'

/** What reads, saves and drafts a recipe (the store's methods, by their names). Each throws ApiError. */
export interface RecipeActions {
  /** KOLONİ's recipes, the ready ones first, and with a folder its own `.koloni/recipes/`. */
  recipes: (projectId: string | null) => Promise<Recipes>
  /** A recipe changed where it is kept; a new one (null) in KOLONİ, or in the folder of `projectId`. */
  saveRecipe: (
    recipe: Recipe | null,
    body: { name: string; graph: RecipeGraph },
    projectId: string | null,
  ) => Promise<Recipe>
  /** Each deletes or adds a recipe and reads the teams again: their default recipes change. */
  deleteRecipe: (recipe: Recipe) => Promise<void>
  /** The ready recipes of these names (none: each one not here) added, drawn as today. */
  bringBackRecipes: (names?: string[]) => Promise<ReadyAdded>
  /** The Lead's model asked once to draw a sentence as a recipe: nothing is saved. */
  draftRecipe: (text: string) => Promise<RecipeDraft>
}
export type { ReadyAdded }

/** The recipe the board holds: a copy of one saved (`from`), or a new one not saved yet (`from` null). */
interface Draft {
  name: string
  graph: RecipeGraph
  from: Recipe | null
}

const recipeKey = (recipe: Recipe) => (recipe.project_id ? `folder:${recipe.file}` : recipe.id)
const opened = (recipe: Recipe): Draft => ({ name: recipe.name, graph: recipe.graph, from: recipe })

const whoValue = (who: Who) =>
  'experts' in who
    ? `experts:${who.experts}`
    : 'lead' in who
      ? 'lead'
      : 'role' in who
        ? `role:${who.role}`
        : 'candidates' in who
          ? `role:${who.candidates}`
          : `team:${who.team}`
const whoOf = (value: string): Who =>
  value === 'lead'
    ? { lead: true }
    : value.startsWith('experts:')
      ? { experts: value.slice(8) as Extract<Who, { experts: unknown }>['experts'] }
      : value.startsWith('role:')
        ? { role: value.slice(5) }
        : { team: value.slice(5) }
const stagesOf = (team: Team | undefined) =>
  team?.stages.map(stage => stage.name).join(', then ') ?? 'no such team here'
/** A step's chip and the line under its name: who does it (with Candidates or Evolve on it, its role: what is attached says the rest). */
const whoLine = (who: Who, teams: Team[]): [string, string] =>
  'experts' in who
    ? [
        'experts',
        who.experts === 'stale'
          ? 'the team’s experts whose guide is old: they learn'
          : who.experts === 'learned'
            ? 'the team’s experts that have learned, at once'
            : 'the team’s experts, at once',
      ]
    : 'lead' in who
      ? ['Orchestrator picks', 'the Orchestrator picks who']
      : 'role' in who
        ? ['role', who.most ? `${who.role}, up to ${who.most}` : who.role]
        : 'candidates' in who
          ? ['role', who.candidates]
          : ['team stages', `${who.team} → ${stagesOf(teams.find(team => team.name === who.team))}`]

interface NodeData extends Record<string, unknown> {
  /** "checks": the recipe's locked Checks step (S5c), after its last step(s). */
  kind: 'start' | 'step' | 'group' | 'end' | 'checks'
  title: string
  chip?: string
  sub?: string
  problem?: string
  /** What keeps it from running, or stands in its agents' way where they run now (B-89): shown as ⚠ on it (B-108). */
  warn?: string
  /** A step of a group: its arrows only join its group's steps into branches (K-tarif-kol); its group's go in and out. */
  inGroup: boolean
  chosen: boolean
  /** A comb's knob is being dragged and this step can take it. */
  drop?: boolean
  onPick: () => void
}

/** A part's classes: its kind, chosen, what the server said, what stands in its way, and a knob's drop it can take. */
const nodeClass = (data: NodeData) =>
  [
    'recipe-node',
    `recipe-${data.kind}`,
    data.chosen && 'recipe-node-chosen',
    data.problem && 'recipe-node-problem',
    data.warn && 'recipe-node-warned',
    data.drop && 'recipe-node-drop',
  ]
    .filter(Boolean)
    .join(' ')

/** What no arrow leaves: an end. (The Checks step's way out to the end(s) is the board's own, never dragged from.) */
const LAST = new Set<NodeData['kind']>(['end'])
/** A group that goes on once its first branch is done says so on its way out - into the Checks step too, where it ends the recipe. */
const firstDone = (graph: RecipeGraph, from: string) =>
  graph.groups.some(group => group.id === from && group.wait === 'first')
const FIRST_DONE = { label: 'first done', labelStyle: { fill: 'var(--text)', fontSize: 'var(--text-meta)' } }

/** A step's or group's sides: a loop back leaves and comes in on the right; a comb's knob is dropped on a step's left. */
function SideHandles({ step }: { step: boolean }) {
  return (
    <>
      {step && (
        <Handle
          type="target"
          position={Position.Left}
          id="attach-in"
          className="recipe-attach-handle"
          isConnectableStart={false}
        />
      )}
      <Handle
        type="target"
        position={Position.Right}
        id="loop-in"
        className="recipe-loop-handle"
        isConnectableStart={false}
      />
      <Handle type="source" position={Position.Right} id="loop-out" className="recipe-loop-handle" />
    </>
  )
}

/** A part of the drawing: its name, who does it, and what the server said keeps it from running. One button to choose it. */
function RecipeNode({ id, data, width, height }: NodeProps<Node<NodeData>>) {
  const { kind, inGroup } = data
  // Its handles read again as it goes in or out of a group, or a group widens with a branch: given as measured, its size alone
  // would not have them read (B-85).
  const handlesChanged = useUpdateNodeInternals()
  useEffect(() => handlesChanged(id), [handlesChanged, id, inGroup, width, height])
  return (
    <div className={nodeClass(data)}>
      {/* An arrow is drawn from where it leaves only (B-85: one drawn from the right side's target went the wrong way); the
          loop's source over its target there, to be taken. */}
      {kind !== 'start' && <Handle type="target" position={Position.Top} id="in" isConnectableStart={false} />}
      {!LAST.has(kind) && (
        <Handle type="source" position={Position.Bottom} id="out" isConnectable={kind !== 'checks'} />
      )}
      {/* B-374: where its branches fork, under its name, and join, at its way out; the board's own, never dragged from. */}
      {kind === 'group' && (
        <>
          <Handle
            type="source"
            position={Position.Bottom}
            id="fork"
            className="recipe-branch-handle"
            isConnectable={false}
            style={{ top: GROUP_HEAD, bottom: 'auto' }}
          />
          <Handle
            type="target"
            position={Position.Top}
            id="join"
            className="recipe-branch-handle"
            isConnectable={false}
            style={{ top: 'auto', bottom: 0 }}
          />
        </>
      )}
      {(kind === 'step' || kind === 'group') && <SideHandles step={kind === 'step'} />}
      <button type="button" className="recipe-node-open" aria-pressed={data.chosen} onClick={data.onPick}>
        <span className="recipe-node-name">
          {data.title}
          {data.chip && <span className="recipe-chip">{data.chip}</span>}
        </span>
        {data.sub && <span className="recipe-node-sub">{data.sub}</span>}
      </button>
      {data.warn && (
        <span className="recipe-node-warn" role="img" aria-label={data.warn} title={data.warn}>
          ⚠
        </span>
      )}
    </div>
  )
}

/** A loop back, dashed red: out of the right side of the part it leaves, its arrow on the right side of the one it goes back to. */
function LoopEdge({ sourceX, sourceY, targetX, targetY, markerEnd, label }: EdgeProps) {
  const { path, labelX, labelY } = loopCurve(sourceX, sourceY, targetX, targetY)
  return (
    <>
      <BaseEdge path={path} markerEnd={markerEnd} />
      <EdgeLabelRenderer>
        <span
          className="recipe-loop-label"
          style={{ transform: `translate(${labelX}px, ${labelY}px) translateY(-50%)` }}
        >
          {label}
        </span>
      </EdgeLabelRenderer>
    </>
  )
}

/** The line drawn while a handle is dragged: from a comb's knob dashed as its stem, else as React Flow draws it. */
function DragLine({ fromX, fromY, toX, toY, fromPosition, toPosition, fromHandle }: ConnectionLineComponentProps) {
  if (fromHandle.id === 'attach-out')
    return <path className="recipe-stem recipe-drag-line" fill="none" d={`M${fromX},${fromY} L${toX},${toY}`} />
  const [path] = getBezierPath({
    sourceX: fromX,
    sourceY: fromY,
    sourcePosition: fromPosition,
    targetX: toX,
    targetY: toY,
    targetPosition: toPosition,
  })
  return <path className="react-flow__connection-path" fill="none" d={path} />
}

const NODE_TYPES = { recipe: RecipeNode, comb: RecipeComb }
const EDGE_TYPES = { loop: LoopEdge }
const PAD = 16
// (Under React Flow's 0.5: ten steps one under another fit a board tidied up, B-108.)
const MIN_ZOOM = 0.25

interface BoardProps {
  draft: Draft
  roles: Role[]
  teams: Team[]
  models?: Record<string, RoleModel>
  chosen: string | null
  /** The step whose Candidates or Evolve is chosen. */
  comb: string | null
  problems: Record<string, string[]>
  readOnly: boolean
  onChoose: (id: string | null) => void
  onChange: (graph: RecipeGraph) => void
}

/** Each step's Candidates or Evolve as a part of its own, left of its step (a group's step's inside its group, as the step). */
function combNodes(
  graph: RecipeGraph,
  places: Record<string, Place>,
  roles: Role[],
  props: BoardProps,
): Node<CombData>[] {
  return graph.steps.flatMap(step => {
    const tried = attachedOf(graph, step.id)
    const at = places[combId(step.id)]
    if (!tried || !at || (step.group && !places[step.group])) return []
    const data: CombData = {
      ...tried,
      step: step.name,
      chosen: props.comb === step.id,
      warn: !roles.some(role => role.name === tried.role),
      readOnly: props.readOnly,
      onPick: () => props.onChoose(combId(step.id)),
      onTakeOff: () => {
        props.onChange(detach(graph, step.id))
        props.onChoose(step.id)
      },
    }
    return [
      {
        id: combId(step.id),
        type: 'comb',
        ...(step.group && { parentId: step.group, extent: 'parent' as const }),
        position: at,
        width: at.w,
        height: at.h,
        measured: { width: at.w, height: at.h },
        draggable: false,
        selectable: false,
        // (Over its step, which comes after it for Tab: the knob sits half on the step's left edge.)
        zIndex: 1,
        data,
      },
    ]
  })
}

/** The drawing on a board of its own (not the live canvas): parts where the user dragged them, else laid out by themselves, arrows down, loops back in red. */
function Board(props: BoardProps) {
  const { draft, roles, teams, models, chosen, problems, readOnly, onChoose, onChange } = props
  const { graph } = draft
  const flow = useReactFlow()
  // S5c, k-sira-016: the Checks step between the last step(s) and the end(s) - drawn by the board, never dragged.
  const places = boardPlaces(graph)
  // (A group comes before its steps: React Flow draws a child inside a parent it already has.)
  const order = [
    START,
    ...graph.steps.filter(step => !step.group).map(step => step.id),
    ...graph.groups.map(group => group.id),
    ...graph.ends.map(end => end.id),
    CHECKS,
  ]
  // (The combs left of their steps are in view too.)
  const { key, left, right, top, bottom } = boardBounds(graph, places)
  const loopsOut = drawnLoops(graph)
  // The comb whose knob is being dragged: the steps that can take it are outlined.
  const [dragging, setDragging] = useState<string | null>(null)
  const width = useStore(state => state.width)
  const height = useStore(state => state.height)
  // (Its own fit, not React Flow's: that one leaves out a loop's words right of the parts, cut off by a group's wide branches.)
  const zoom = Math.max(MIN_ZOOM, Math.min(1, (width - 2 * PAD) / (right - left), (height - 2 * PAD) / (bottom - top)))
  // The parts, the arrows that lay them out and the board's size: the view is set again only as one of them changes - never
  // under a part being dragged, nor for the size alone once a part was (a refused save's alert above the board, gone at the
  // next Save, re-centred a drawing dragged aside).
  // shortcut: after a drag a board made smaller (the window) does not fit the drawing again till a part is added or Tidy up;
  // refit on a size that cuts parts off if that is missed.
  const shape = `${key} ${graph.arrows.map(arrow => `${arrow.from}>${arrow.to}`).join(' ')} ${graph.loops.length}`
  const size = `${width}x${height}`
  const placed = useRef<[string, string] | null>(null)
  const dragged = useRef(false)
  useEffect(() => {
    // All of it in view (B-85): at the canvas's size of words, in the middle and from the top, where it fits; else smaller.
    // shortcut: a drawing too big at the board's least zoom (MIN_ZOOM) is cut; pan it (the wheel), or a fit button if that is ever wanted.
    if (!width || !height) return
    const [was, wasSize] = placed.current ?? []
    if (was === shape && (wasSize === size || dragged.current)) return
    if (was !== shape) dragged.current = false
    placed.current = [shape, size]
    void flow.setViewport({ x: (width - (left + right) * zoom) / 2, y: PAD - top * zoom, zoom })
  }, [zoom, left, right, top, width, height, flow, shape, size])
  // A connection let go: an arrow, a loop back, or a comb moved by its knob - then still chosen, on its new step.
  const join = (from: string, to: string, handle: string | null) => {
    const next = joined(graph, from, to, handle)
    if (next === graph) return
    onChange(next)
    if (handle === 'attach-out') onChoose(combId(to))
  }
  const data = (id: string): NodeData => {
    if (id === CHECKS)
      return {
        kind: 'checks',
        title: 'Checks 🔒',
        sub: `always before the end · ${checksLine(graph.checks)}`,
        inGroup: false,
        chosen: chosen === CHECKS,
        onPick: () => onChoose(CHECKS),
      }
    const kind = kindOf(graph, id) ?? 'step'
    const step = graph.steps.find(one => one.id === id)
    const [chip, sub] = step ? whoLine(step.who, teams) : [undefined, undefined]
    return {
      kind,
      title: nameOf(graph, id),
      chip,
      sub: step
        ? `${sub}${step.ask_me ? ' · ask me to approve it' : ''}${step.when ? ' · only if the step before found a problem' : ''}`
        : sub,
      problem: problems[id]?.join(' · '),
      warn:
        [...(step ? stepCannot(step.who, teams, roles, models) : []), ...(problems[id] ?? [])].join(' · ') || undefined,
      inGroup: !!step?.group,
      chosen: chosen === id,
      drop: !!dragging && takesDrop(graph, dragging, id),
      onPick: () => onChoose(id),
    }
  }
  // Each dragged where the user wants it (the start stays where the board puts it): a group with its steps, a group's step inside it.
  // (Given as measured too: a node made anew each render without it has its handles read again, and its arrows are not drawn
  // meanwhile - after a save, at times, never again till the recipe was reopened, B-85.)
  const sized = (id: string) => ({
    position: places[id],
    width: places[id].w,
    height: places[id].h,
    measured: { width: places[id].w, height: places[id].h },
  })
  const nodes: Node[] = [
    ...order.map(id => ({ id, ...sized(id) })),
    ...graph.steps
      .filter(step => step.group && places[step.group])
      .map(step => ({ id: step.id, parentId: step.group as string, extent: 'parent' as const, ...sized(step.id) })),
  ].map(node => ({
    ...node,
    type: 'recipe',
    data: data(node.id),
    draggable: !readOnly && node.id !== START && node.id !== CHECKS,
    selectable: false,
  }))
  // Each comb right before its step: Tab reaches it, then its step (a group's still after the group, its parent).
  const combs = combNodes(graph, places, roles, props)
  const drawn = nodes.flatMap(node => [...combs.filter(one => one.id === combId(node.id)), node])
  const ends = new Set(graph.ends.map(end => end.id))
  const edges: Edge[] = [
    // (By place in the list: two arrows alike, which the server refuses, are still two edges.)
    // (An arrow into an end is drawn through the Checks step: last step → Checks → end.)
    ...graph.arrows.flatMap((arrow, at) =>
      ends.has(arrow.to)
        ? []
        : [
            {
              id: `a${at}`,
              source: arrow.from,
              target: arrow.to,
              sourceHandle: 'out',
              targetHandle: 'in',
              markerEnd: { type: MarkerType.ArrowClosed },
              // (A group that goes on once its first branch is done says so on its way out.)
              ...(firstDone(graph, arrow.from) && FIRST_DONE),
            },
          ],
    ),
    // B-374: a group's branches fork from under its name and join at its way out, so they read as running side by side.
    ...graph.groups.flatMap(group =>
      branches(graph, group.id).flatMap(line => [
        {
          id: `fork-${line[0]}`,
          source: group.id,
          target: line[0],
          sourceHandle: 'fork',
          targetHandle: 'in',
          markerEnd: { type: MarkerType.ArrowClosed },
        },
        {
          id: `join-${line[line.length - 1]}`,
          source: line[line.length - 1],
          target: group.id,
          sourceHandle: 'out',
          targetHandle: 'join',
          markerEnd: { type: MarkerType.ArrowClosed },
        },
      ]),
    ),
    // S5c: the Checks step joined to the recipe's last step(s) - it follows as a step is added after them.
    ...lastParts(graph).map(from => ({
      id: `checks-${from}`,
      source: from,
      target: CHECKS,
      sourceHandle: 'out',
      targetHandle: 'in',
      className: 'recipe-checks-edge',
      markerEnd: { type: MarkerType.ArrowClosed },
      ...(firstDone(graph, from) && FIRST_DONE),
    })),
    ...checkedEnds(graph).map(end => ({
      id: `checks>${end}`,
      source: CHECKS,
      target: end,
      sourceHandle: 'out',
      targetHandle: 'in',
      className: 'recipe-checks-edge',
      markerEnd: { type: MarkerType.ArrowClosed },
    })),
    ...loopsOut.map((loop, at) => ({
      id: `l${at}`,
      source: loop.from,
      target: loop.to,
      sourceHandle: 'loop-out',
      targetHandle: 'loop-in',
      type: 'loop',
      className: 'recipe-loop',
      // (Over the group it leaves from: not hidden by the group's steps.)
      zIndex: 5,
      label: loop.rounds ? `back, at most ${loop.rounds} round${loop.rounds === 1 ? '' : 's'}` : 'back, no round limit',
      markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--warn)' },
    })),
  ]
  return (
    <ReactFlow
      nodes={drawn}
      edges={edges}
      nodeTypes={NODE_TYPES}
      edgeTypes={EDGE_TYPES}
      panOnScroll
      minZoom={MIN_ZOOM}
      nodesConnectable={!readOnly}
      nodesFocusable={false}
      edgesFocusable={false}
      deleteKeyCode={null}
      // A part dragged: where it is now, kept in the drawing (saved with it), in whole pixels.
      onNodesChange={changes => {
        const moved = changes.reduce(
          (now, one) =>
            one.type === 'position' && one.position
              ? place(now, one.id, { x: Math.round(one.position.x), y: Math.round(one.position.y) })
              : now,
          graph,
        )
        if (moved === graph) return
        dragged.current = true
        onChange(moved)
      }}
      // A handle dragged to another part: an arrow, or from the right side a loop back.
      onConnect={({ source, target, sourceHandle }) => join(source, target, sourceHandle)}
      // A knob's drop only on a step that takes what is attached; other connections as before.
      isValidConnection={one =>
        one.sourceHandle === 'attach-out'
          ? one.targetHandle === 'attach-in' && takesDrop(graph, one.source, one.target)
          : true
      }
      connectionLineComponent={DragLine}
      // Let go anywhere on a part, not only on its handle: the arrow goes to that part (B-85: a drag missed the handle and drew nothing).
      onConnectStart={(_, start) => setDragging(start.handleId === 'attach-out' ? start.nodeId : null)}
      onConnectEnd={(event, state) => {
        setDragging(null)
        if (state.isValid || !state.fromNode || state.fromHandle?.type !== 'source') return
        const at = 'changedTouches' in event ? event.changedTouches[0] : event
        const to = document
          .elementFromPoint(at.clientX, at.clientY)
          ?.closest('.react-flow__node')
          ?.getAttribute('data-id')
        if (to && to !== state.fromNode.id) join(state.fromNode.id, to, state.fromHandle.id ?? null)
      }}
      // (A node React Flow sees no click on takes no pointer at all: its button would be under the pane.)
      onNodeClick={(_, node) => onChoose(node.id)}
      onEdgeClick={(_, edge) => onChoose(edge.source)}
      onPaneClick={() => onChoose(null)}
      proOptions={{ hideAttribution: true }}
    >
      <Background variant={BackgroundVariant.Dots} gap={16} color="var(--canvas-dot)" />
    </ReactFlow>
  )
}

interface PanelProps {
  graph: RecipeGraph
  id: string
  roles: Role[]
  teams: Team[]
  problems: string[]
  readOnly: boolean
  onChange: (graph: RecipeGraph) => void
  onChoose: (id: string | null) => void
  models?: Record<string, RoleModel>
}

/** What stands in the way of a step's agents where their roles run now (B-89): a role's, a team's stages'. */
function stepCannot(who: Who, teams: Team[], roles: Role[], models?: Record<string, RoleModel>): string[] {
  return stepRoles(who, teams, roles).flatMap(name => cannotOf(models?.[name], 'step').map(line => `${name}: ${line}`))
}

type OneRole = Extract<Who, { role: string }>

/** What a part is, under its name in the panel. */
const partSaid = (
  kind: ReturnType<typeof kindOf>,
  at: number,
  graph: RecipeGraph,
  group: RecipeGraph['groups'][number] | undefined,
) =>
  kind === 'step'
    ? `Step ${at + 1} of ${graph.steps.length}`
    : group?.wait === 'first'
      ? 'Steps at the same time; it goes on once one branch is done - the others are stopped; what they already changed stays in the work. A branch that fails is out while another can still be done; if all fail, the last one’s “If it fails” holds'
      : kind === 'group'
        ? 'Steps at the same time, all done before it goes on'
        : kind === 'start'
          ? 'Where the recipe begins: the message you send'
          : 'Where the recipe ends'

/** Whether a Who (as its select's value) names what is here. */
const knownWho = (who: string, roles: Role[], teams: Team[]) =>
  who === 'lead' ||
  who.startsWith('experts:') ||
  roles.some(role => `role:${role.name}` === who) ||
  teams.some(team => `team:${team.name}` === who)

/** A step's Who where it is one role's or candidates of a role. */
function whoShapes(step: RecipeStep | undefined) {
  const one = step && 'role' in step.who ? step.who : null
  const candidates = step && 'candidates' in step.who ? step.who : null
  return { one, candidates }
}

/** The chosen part: who does it, what it gets, when it is done, what happens when it fails, where it goes on and loops back. */
function PartPanel({ graph, id, roles, teams, problems, readOnly, onChange, onChoose, models }: PanelProps) {
  const kind = kindOf(graph, id)
  const step = graph.steps.find(one => one.id === id)
  const group = graph.groups.find(one => one.id === id)
  const end = graph.ends.find(one => one.id === id)
  const name = nameOf(graph, id)
  const change = (part: Partial<RecipeStep>) => onChange(changeStep(graph, id, part))
  const loop = loopOf(graph, id)
  const nexts = graph.arrows.filter(arrow => arrow.from === id).map(arrow => arrow.to)
  const at = graph.steps.indexOf(step as RecipeStep)
  // A Who that names what is not here is kept on show: the server says so as it is saved.
  const who = step ? whoValue(step.who) : 'lead'
  const known = knownWho(who, roles, teams)
  const { one, candidates } = whoShapes(step)
  const tried = attachedOf(graph, id)

  const roleOptions = roles.map(role => (
    <option key={role.id} value={`role:${role.name}`}>
      {role.name}
    </option>
  ))
  const unknown = !known && <option value={who}>{who.slice(who.indexOf(':') + 1)} (not here)</option>

  /** A step with Candidates or Evolve on it is one role's: another keeps how many, the models and a target as they are. */
  const attachedWhoRow = (on: CandidatesWho) => (
    <label className="recipe-row">
      <span className="muted">Who</span>
      <select
        className="input"
        value={who}
        onChange={e => change({ who: { ...on, candidates: e.target.value.slice(5) } })}
      >
        {unknown}
        {roleOptions}
      </select>
    </label>
  )

  /** Any other step's Who: the Orchestrator, the team's experts, a role, or a team's stages. */
  const whoRow = () => (
    <label className="recipe-row">
      <span className="muted">Who</span>
      <select className="input" value={who} onChange={e => change({ who: whoOf(e.target.value) })}>
        <option value="lead">The Orchestrator picks</option>
        <optgroup label="The team’s experts">
          <option value="experts:all">All of them, at once</option>
          <option value="experts:stale">Those whose guide is old (they learn)</option>
          <option value="experts:learned">Those that have learned (none: skipped)</option>
        </optgroup>
        {unknown}
        <optgroup label="A role">{roleOptions}</optgroup>
        <optgroup label="A team’s stages">
          {teams.map(team => (
            <option key={team.id} value={`team:${team.name}`}>
              {team.name}: {stagesOf(team)}
            </option>
          ))}
        </optgroup>
      </select>
    </label>
  )

  /**
   * K-rol-cogul: up to this many of its role, as many as the Lead splits the work into. (Named apart from a
   * loop's "At most" rounds, which this panel may show too.)
   */
  const mostRow = (one: OneRole) => (
    <label className="recipe-row">
      <span className="muted">At most</span>
      <select
        className="input"
        aria-label="At most of its role"
        value={one.most ?? 1}
        onChange={e => {
          const most = Number(e.target.value)
          change({ who: most > 1 ? { role: one.role, most } : { role: one.role } })
        }}
      >
        {[1, 2, 3, 4, 5].map(n => (
          <option key={n} value={n}>
            {n} agent{n === 1 ? '' : 's'}
          </option>
        ))}
      </select>
    </label>
  )

  /** When it is done: its agents say so, or no finding is left (a review). */
  const doneRow = (step: RecipeStep) => (
    <label className="recipe-row">
      <span className="muted">Done when</span>
      <select
        className="input"
        value={step.done_when}
        onChange={e => change({ done_when: e.target.value as RecipeStep['done_when'] })}
      >
        <option value="done">its agents say done</option>
        <option value="no_findings">no finding is left (a review)</option>
      </select>
    </label>
  )

  /** The group it runs at the same time in; with Candidates on it, one whose rules take it (an Evolve is in none). */
  const atOnceRow = (step: RecipeStep) => (
    <label className="recipe-row">
      <span className="muted">At once</span>
      <select
        className="input"
        aria-label="At the same time as"
        value={step.group ?? ''}
        onChange={e => change({ group: e.target.value || null })}
      >
        <option value="">no: on its own</option>
        {graph.groups.map(one => {
          const why = tried && one.id !== step.group ? groupWhy(graph, id, one.id) : null
          return (
            <option key={one.id} value={one.id} disabled={!!why}>
              in “{one.name}”{why ? ` (${why})` : ''}
            </option>
          )
        })}
      </select>
    </label>
  )

  /** A step's rows: who does it and how many, what it gets, when it is done, if it fails, and what it waits for. */
  const stepRows = (step: RecipeStep) => (
    <>
      {candidates ? attachedWhoRow(candidates) : whoRow()}
      {one && mostRow(one)}
      <Cannot said={stepCannot(step.who, teams, roles, models)} />
      <div className="recipe-row">
        <span className="muted">Gets</span>
        <span>{gets(graph, id)}</span>
      </div>
      {/* (Candidates are done when their agents say so: the server takes no other.) */}
      {!tried && doneRow(step)}
      <label className="recipe-row">
        <span className="muted">If it fails</span>
        <select
          className="input"
          value={step.if_fails}
          onChange={e => change({ if_fails: e.target.value as RecipeStep['if_fails'] })}
        >
          <option value="ask">ask me</option>
          <option value="stop">stop</option>
        </select>
      </label>
      <label className="choice recipe-row-wide">
        <input type="checkbox" checked={step.ask_me} onChange={e => change({ ask_me: e.target.checked })} />
        <span>Ask me to approve its work before it goes on</span>
      </label>
      <label className="choice recipe-row-wide">
        <input
          type="checkbox"
          checked={!!step.when}
          onChange={e => change({ when: e.target.checked ? 'problem' : null })}
        />
        <span>Only if the step before found a problem</span>
      </label>
      {tried?.kind !== 'evolve' && atOnceRow(step)}
      <div className="recipe-row">
        <span className="muted">Tiers</span>
        <span className="muted">as each role’s rule (the Orchestrator picks within it)</span>
      </div>
    </>
  )

  /** Where it goes on: its arrows, each to remove, and one to add. */
  const goesOnRow = () => (
    <div className="recipe-row">
      <span className="muted">Goes on to</span>
      <div className="recipe-nexts">
        {nexts.map(next => (
          <span key={next} className="recipe-next">
            {nameOf(graph, next)}
            <button
              type="button"
              className="link-btn"
              aria-label={`No arrow to ${nameOf(graph, next)}`}
              onClick={() => onChange(disconnect(graph, id, next))}
            >
              remove
            </button>
          </span>
        ))}
        <select
          className="input"
          aria-label="Add an arrow to"
          value=""
          onChange={e => e.target.value && onChange(connect(graph, id, e.target.value))}
        >
          <option value="">+ an arrow to…</option>
          {targets(graph, id).map(next => (
            <option key={next} value={next}>
              {nameOf(graph, next)}
            </option>
          ))}
        </select>
      </div>
    </div>
  )

  /** Where it loops back to, and at most how many rounds. */
  const loopRow = () => (
    <div className="recipe-row">
      <span className="muted">Loops back</span>
      <div className="recipe-nexts">
        <select
          className="input"
          aria-label="Loops back to"
          value={loop?.to ?? ''}
          onChange={e => onChange(setLoop(graph, id, e.target.value || null))}
        >
          <option value="">no loop</option>
          {/* Back to a part on the way here; one drawn otherwise (a model's draft) is kept on show, the server says why. */}
          {[...new Set([...loopTargets(graph, id), ...(loop ? [loop.to] : [])])].map(back => (
            <option key={back} value={back}>
              to {nameOf(graph, back)}, with the findings
            </option>
          ))}
        </select>
        {loop && (
          <select
            className="input"
            aria-label="At most"
            value={loop.rounds ?? ''}
            onChange={e => onChange(setLoop(graph, id, loop.to, e.target.value ? Number(e.target.value) : null))}
          >
            {!loop.rounds && <option value="">no round limit</option>}
            {[1, 2, 3, 4, 5].map(n => (
              <option key={n} value={n}>
                at most {n} round{n === 1 ? '' : 's'}
              </option>
            ))}
          </select>
        )}
      </div>
    </div>
  )

  /** Its rows, off on a ready recipe: its name, what a group waits for, a step's, how an end ends, where it goes on and loops back. */
  const rows = () => (
    <fieldset className="recipe-rows" disabled={readOnly}>
      {(step || group) && (
        <label className="recipe-row">
          <span className="muted">Name</span>
          <input
            className="input"
            value={name}
            maxLength={60}
            onChange={e =>
              onChange(step ? changeStep(graph, id, { name: e.target.value }) : renameGroup(graph, id, e.target.value))
            }
          />
        </label>
      )}
      {group && (
        // K-tarif-kol: its branches - its steps joined by arrows inside it - all, or the first one done.
        <label className="recipe-row">
          <span className="muted">Wait for</span>
          <select
            className="input"
            aria-label="Wait for"
            value={group.wait ?? 'all'}
            onChange={e => onChange(waitFor(graph, id, e.target.value as typeof group.wait))}
          >
            <option value="all">all branches</option>
            <option value="first">the first one done</option>
          </select>
        </label>
      )}
      {step && stepRows(step)}
      {end && (
        <label className="recipe-row">
          <span className="muted">Then</span>
          <select
            className="input"
            aria-label="How it ends"
            value={end.then}
            onChange={e => onChange(changeEnd(graph, id, e.target.value as End['then']))}
          >
            {Object.entries(END_NAMES).map(([then, words]) => (
              <option key={then} value={then}>
                {words}
              </option>
            ))}
          </select>
        </label>
      )}
      {goesOn(graph, id) && goesOnRow()}
      {(step || group) && tried?.kind !== 'evolve' && loopRow()}
    </fieldset>
  )

  return (
    <aside className="role-panel recipe-panel" aria-label={`Recipe part ${name}`}>
      <h3>{name}</h3>
      <div className="muted">{partSaid(kind, at, graph, group)}</div>
      {/* (Over its rows, which a ready recipe turns off: its Candidates or Evolve is still opened to be seen.) */}
      {tried && (
        <div className="recipe-row">
          <span className="muted">Attached</span>
          <button type="button" className="recipe-chip recipe-attached" onClick={() => onChoose(combId(id))}>
            <span aria-hidden="true">{MARKS[tried.kind]}</span> {attachedWords(tried).slice(0, 3).join(' · ')}
          </button>
        </div>
      )}
      {problems.length > 0 && (
        <ul role="alert" className="alert recipe-said">
          {problems.map(said => (
            <li key={said}>{said}</li>
          ))}
        </ul>
      )}
      {rows()}
      {kind !== 'start' && !readOnly && (
        <button
          type="button"
          className="btn btn-small btn-danger"
          onClick={() => {
            onChange(remove(graph, id))
            onChoose(null)
          }}
        >
          Remove {kind === 'group' ? 'the group and its steps' : 'it'}
        </button>
      )}
    </aside>
  )
}

interface Props {
  /** What a step may name: the roles (not the Lead's, not a team's lead's) and the teams. */
  roles: Role[]
  teams: Team[]
  /** The recipes as last read, or why they could not be. */
  list: Recipes | string | null
  /** The folder open now: a new recipe may be kept in its `.koloni/recipes/`. */
  projectId: string | null
  actions?: RecipeActions
  /** Read the recipes again, after one is saved or deleted. */
  reload: () => void
  /** Who uses what, by role name: what stands in a step's way is said on it. */
  models?: Record<string, RoleModel>
  /** The providers, and their models as suggested: a candidates step's "I pick each" (K-evrim-model). */
  providers?: Provider[]
  onModels?: LoadModels
}

/** Where the tools hang a new part: the chosen part, or the step whose Candidates or Evolve is chosen. */
const anchorOf = (part: string | null) => combStep(part) ?? part
/** A step whose one loop is its Evolve's rounds: no loop back is drawn from it. */
const evolves = (graph: RecipeGraph, id: string | null) => !!id && attachedOf(graph, id)?.kind === 'evolve'

/** Why "Make it a recipe" cannot ask: what the server says, or that the list is not read yet; null when it can. */
const whyOf = (list: Recipes | string | null) =>
  list && typeof list !== 'string' ? list.writer.why : 'The recipes are not read yet.'

/** The note under "Or write it": whom it asks first, as the server names it ("Balanced: Local · qwen3"). */
const noteOf = (list: Recipes | string | null) => {
  const asks = list && typeof list !== 'string' ? list.writer.asks : null
  return `${asks ? `Asks ${asks}. It draws` : 'A model draws'} the recipe on the board; nothing is saved until you save it.`
}

/**
 * The Recipes tab (slice 84a): the recipes on the left, ready ones and yours, and "Or write it"; the chosen one drawn in the middle;
 * the chosen part of it on the right. Saved only when the server finds it can run; a ready one is copied to be changed.
 * shortcut: choosing another recipe drops what was changed and not saved, unasked; ask first if work is lost that way.
 */
export function RecipesTab({ roles, teams, list, projectId, actions, reload, models, providers, onModels }: Props) {
  const recipes = list && typeof list !== 'string' ? list.recipes : []
  const [picked, setChosen] = useState<string | null>(null)
  const [held, setDraft] = useState<Draft | null>(null)
  const [part, setPart] = useState<string | null>(null)
  const [inFolder, setInFolder] = useState(false)
  const [problems, setProblems] = useState<Record<string, string[]>>({})
  const [error, setError] = useState<string | null>(null)
  const [said, setSaid] = useState<string | null>(null)
  const [sentence, setSentence] = useState('')
  const [writing, setWriting] = useState(false)
  // The recipes deleted here, still listed until the list is read again.
  const [gone, setGone] = useState<string[]>([])
  // Each recipe opened on a board of its own, seen from its top.
  const [opens, setOpens] = useState(0)
  // The first recipe on the board until one is chosen.
  const first = recipes.find(recipe => !gone.includes(recipeKey(recipe)))
  const draft = held ?? (first ? opened(first) : null)
  const chosen = held ? picked : first ? recipeKey(first) : null

  /** `anew`: another recipe, seen from its top; the one saved stays where it is in view. */
  const open = (next: Draft, key: string | null, saying: string | null = null, anew = true) => {
    setDraft(next)
    setChosen(key)
    setPart(null)
    setProblems({})
    setError(null)
    setSaid(saying)
    if (anew) setOpens(n => n + 1)
  }
  const readOnly = !!draft?.from?.ready
  const usual = useSettings(s => s.settings?.evolve_rounds ?? 4)
  const anchor = anchorOf(part)
  const change = (graph: RecipeGraph) => {
    if (!draft) return
    setDraft({ ...draft, graph })
    // B-196: what the server said of the part being changed was of it before: it goes, and "It cannot run yet" with the last of them.
    if (anchor && problems[anchor]) {
      const left = Object.fromEntries(Object.entries(problems).filter(([at]) => at !== anchor))
      setProblems(left)
      if (Object.keys(left).length === 0) setError(said => (said?.startsWith('It cannot run yet') ? null : said))
    }
  }
  const add = (made: [RecipeGraph, string]) => {
    change(made[0])
    setPart(made[1])
  }
  const save = async () => {
    if (!draft || !actions) return
    setProblems({})
    setError(null)
    setSaid(null)
    try {
      const saved = await actions.saveRecipe(
        draft.from,
        { name: draft.name, graph: draft.graph },
        inFolder && projectId ? projectId : null,
      )
      reload()
      open(
        opened(saved),
        recipeKey(saved),
        saved.project_id && !draft.from ? 'Saved in .koloni/ in this folder (kept in git).' : 'Saved.',
        false,
      )
    } catch (err) {
      const { at, whole } = refusedOf(err, draft.graph)
      if (at.length) {
        setProblems(byPart(at))
        // (Its words in the part's panel, the others' on their ⚠: under a part they lay over its arrows, R57.)
        setPart(at[0].at as string)
        setError(whole.length ? whole.join('; ') : notYet(at.length))
      } else setError(whole.length ? whole.join('; ') : errorText(err))
    }
  }
  const write = async () => {
    if (!actions) return
    setWriting(true)
    setError(null)
    try {
      const drawn = await actions.draftRecipe(sentence.trim())
      open(
        { name: drawn.name, graph: drawn.graph, from: null },
        null,
        `Drawn by ${drawn.provider_name}${drawn.model_id ? ` (${drawn.model_id})` : ''}: change it as you like, then save it. Nothing is saved yet.`,
      )
    } catch (err) {
      setError(errorText(err))
    } finally {
      setWriting(false)
    }
  }
  const deleteIt = async (recipe: Recipe) => {
    if (!actions) return
    setError(null)
    try {
      await actions.deleteRecipe(recipe)
      reload()
      // (Never one deleted here: the list still holds them until it is read again.)
      const left = [...gone, recipeKey(recipe)]
      const next = recipes.find(one => !left.includes(recipeKey(one)))
      setGone(left)
      if (next) open(opened(next), recipeKey(next), `${recipe.name} deleted.`)
      else setDraft(null)
    } catch (err) {
      setError(errorText(err))
    }
  }
  const why = whyOf(list)
  // (With what is attached to a step chosen, its step is where the tools hang a new part.)
  const chosenPart = draft && anchor && kindOf(draft.graph, anchor) ? anchor : null
  const fromGraph = draft ? before(draft.graph, chosenPart ?? '') : []
  const combed = combStep(part)

  /** The recipes on the left, ready ones and yours, a new one, and "Or write it". */
  const listPane = () => (
    <div className="agents-list recipe-list" aria-label="Recipes">
      {typeof list === 'string' && (
        <p role="alert" className="alert">
          The recipes could not be read: {list}
        </p>
      )}
      {list &&
        typeof list !== 'string' &&
        list.broken.map(line => (
          <p key={line} role="alert" className="alert">
            {line}
          </p>
        ))}
      {recipes.map(recipe => (
        <button
          key={recipeKey(recipe)}
          type="button"
          className={`recipe-item${chosen === recipeKey(recipe) ? ' recipe-item-chosen' : ''}`}
          aria-pressed={chosen === recipeKey(recipe)}
          onClick={() => open(opened(recipe), recipeKey(recipe))}
        >
          <b>{recipe.name}</b>
          <span className="muted">
            {summary(recipe.graph)}
            {agentsLine(recipe)} · {recipe.ready ? 'ready' : recipe.project_id ? 'this folder’s' : 'yours'}
          </span>
        </button>
      ))}
      <MoreReadyRecipes
        key={opens}
        list={list}
        add={names => actions?.bringBackRecipes(names) ?? Promise.resolve({ added: [], skipped: {} })}
        reload={reload}
        disabled={!actions}
      />
      <button
        type="button"
        className="agents-add"
        onClick={() => open({ name: 'New recipe', graph: emptyGraph(), from: null }, null)}
      >
        + Draw a new recipe
      </button>
      <div className="recipe-write">
        <b>Or write it</b>
        <textarea
          className="input"
          aria-label="The recipe in words"
          rows={4}
          maxLength={2000}
          placeholder="First the spec writer, then the coder; a security and a UI review at the same time; at most two rounds of fixes; ask me before it goes in."
          value={sentence}
          onChange={e => setSentence(e.target.value)}
        />
        <button
          type="button"
          className="btn btn-small"
          disabled={!sentence.trim() || !!why || writing || !actions}
          onClick={() => void write()}
        >
          {writing ? 'Asking the model…' : 'Make it a recipe'}
        </button>
        <span className="muted recipe-note">{why ?? noteOf(list)}</span>
      </div>
    </div>
  )

  /** The chosen recipe: its head, what was refused, how it stands, the tools and the drawing. */
  const board = () =>
    draft && (
      <>
        <RecipeHead
          key={opens}
          name={draft.name}
          from={draft.from}
          teams={teams}
          projectId={projectId}
          inFolder={inFolder}
          onInFolder={setInFolder}
          onName={name => setDraft({ ...draft, name })}
          onDelete={recipe => void deleteIt(recipe)}
          onCopy={() =>
            open(
              { name: `${draft.name} copy`, graph: draft.graph, from: null },
              null,
              readOnly ? 'A copy of a ready recipe: yours to change.' : null,
            )
          }
          onSave={actions ? () => void save() : null}
        />
        {error && (
          <div role="alert" className="alert">
            {error}
          </div>
        )}
        <span role="status" className="muted provider-note recipe-status">
          {[said, readOnly && 'A ready recipe: copy it to change it.'].filter(Boolean).join(' ')}
        </span>
        {/* The tools hang a new part after the chosen one (inside a chosen group); over the board, never on a part. */}
        <div className="recipe-tools" role="toolbar" aria-label="Draw">
          <button
            type="button"
            className="recipe-tool"
            disabled={readOnly}
            onClick={() => add(addStep(draft.graph, chosenPart))}
          >
            + Step
          </button>
          <button
            type="button"
            className="recipe-tool"
            disabled={readOnly}
            onClick={() => add(addGroup(draft.graph, chosenPart))}
          >
            + All at once
          </button>
          <AttachTools
            graph={draft.graph}
            stepId={chosenPart}
            readOnly={readOnly}
            usual={usual}
            onChange={change}
            onChoose={setPart}
          />
          <button
            type="button"
            className="recipe-tool"
            title={
              evolves(draft.graph, chosenPart)
                ? 'An Evolve step goes round by itself: its Rounds'
                : 'From the chosen step back to the one before it, with its findings'
            }
            disabled={
              readOnly ||
              !chosenPart ||
              evolves(draft.graph, chosenPart) ||
              !fromGraph.some(id => kindOf(draft.graph, id) === 'step' || kindOf(draft.graph, id) === 'group')
            }
            onClick={() => chosenPart && change(loopBack(draft.graph, chosenPart))}
          >
            + Loop back
          </button>
          <button
            type="button"
            className="recipe-tool"
            disabled={readOnly}
            onClick={() => add(addEnd(draft.graph, chosenPart))}
          >
            + Ask me
          </button>
          <button
            type="button"
            className="recipe-tool"
            title="Every part back where the board puts it"
            disabled={readOnly}
            onClick={() => {
              change(tidy(draft.graph))
              setOpens(n => n + 1) // (seen afresh, from its top: the dragged parts held it elsewhere)
            }}
          >
            Tidy up
          </button>
        </div>
        <div className="recipe-flow">
          <ReactFlowProvider key={opens}>
            <Board
              draft={draft}
              roles={roles}
              teams={teams}
              models={models}
              chosen={part === CHECKS ? CHECKS : chosenPart}
              comb={combed}
              problems={problems}
              readOnly={readOnly}
              onChoose={setPart}
              onChange={change}
            />
          </ReactFlowProvider>
        </div>
      </>
    )

  /** On the right: the chosen part, or what choosing one shows. */
  const side = () =>
    draft && combed && attachedOf(draft.graph, combed) ? (
      <AttachedPanel
        graph={draft.graph}
        stepId={combed}
        problems={problems[combed] ?? []}
        readOnly={readOnly}
        usual={usual}
        onChange={change}
        onChoose={setPart}
        providers={providers}
        models={models}
        onModels={onModels}
      />
    ) : draft && part === CHECKS ? (
      <ChecksPanel graph={draft.graph} readOnly={readOnly} onChange={change} />
    ) : draft && chosenPart ? (
      <PartPanel
        graph={draft.graph}
        id={chosenPart}
        roles={roles}
        teams={teams}
        problems={problems[chosenPart] ?? []}
        readOnly={readOnly}
        onChange={change}
        onChoose={setPart}
        models={models}
      />
    ) : (
      <aside className="role-panel recipe-panel" aria-label="Recipe part">
        <p className="muted">Choose a part of the drawing to see who does it, what it gets and where it goes on.</p>
      </aside>
    )

  return (
    <>
      {listPane()}
      <div className="recipe-board">{board()}</div>
      {side()}
    </>
  )
}
