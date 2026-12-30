import { BaseEdge, type Edge, EdgeLabelRenderer, type EdgeProps, Position, getSmoothStepPath } from '@xyflow/react'
import { useContext, useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react'
import { FoundMark } from '../agents/FoundMark'
import type { FoundLook } from '../agents/foundWords'
import { outerSpot, type Pt, pointsOf } from './chipPlaces'
import { ARC_HOOK, bendOf, cornersOf, type Way } from './layout'
import { NodeActions } from './toggleGroup'

/** What the canvas hands a line it draws itself (K-canvas-dili). */
export type LineData = {
  /** Talk on it: how many messages, and the last thing said. */
  messages?: number
  last?: string
  /** Its pair's colour (`talkColours`), and who the two are: "Coder ↔ Tester". */
  colour?: string
  who?: string
  /** Findings handed back: how many, and to whom. */
  findings?: number
  to?: string
  /** ...and done with: what is said on it in place of how many. */
  past?: string
  /** ...or on their way: how far their mending is; and the mark of it, either way. */
  said?: string
  look?: FoundLook
  whys?: string
  /** A line drawn from the end it goes to: its arrow at its start. */
  turned?: boolean
  /** Another agent or line is picked: its label and doors fade with it. */
  faded?: boolean
  /** Past a row of agents, going down: its way round them, as the layout found it. */
  way?: Way
  /** To or from one of a group in rows: its corners, one end on the side of a box, as the layout found them. */
  points?: Pt[]
  /** ...of a map of steps: no dot where it meets a box, and what it says in the middle of its longest leg. */
  map?: boolean
  /** ...findings of which others went from the same box elsewhere: what it says stands by the end it goes to. */
  forks?: boolean
  /** K-shared-bagli: where a line to a card runs, as the layout found it. */
  line?: { x1: number; y1: number; x2: number; y2: number }
}
type Line = Edge<LineData>

/** A count's name: who talked - both ends - and how much, the last words after it ("Coder and Reviewer talked: 2 messages"). */
function talkName(data: LineData): string {
  const [one, other] = data.who?.split(' ↔ ') ?? []
  const count = `${data.messages} message${data.messages === 1 ? '' : 's'}`
  return `${one && other ? `${one} and ${other} talked: ` : ''}${count}${data.last ? `, the last: ${data.last}` : ''}`
}

const alone = () => () => {}

/**
 * Where a count sits: on the canvas's board (`chipPlaces`) with every other count of it, moved off another where its line
 * has room - its line put on as it is drawn, taken off when gone -; with no board, where it would sit (`at`). Its size is
 * what it measures once drawn (`guess` before that; a transform does not change it): placing it does not change its size,
 * so it is measured again only where its words change.
 */
function useChipAt<T extends HTMLElement>(id: string, points: Pt[] | undefined, at: Pt, guess: number) {
  const { chips } = useContext(NodeActions)
  const ref = useRef<T>(null)
  const [size, setSize] = useState({ width: guess, height: 24 })
  useLayoutEffect(() => {
    const [width, height] = [ref.current?.offsetWidth ?? 0, ref.current?.offsetHeight ?? 0]
    if (width && (width !== size.width || height !== size.height)) setSize({ width, height })
  })
  const line = points ? JSON.stringify({ id, points, at, ...size }) : ''
  useLayoutEffect(() => {
    if (chips && line) chips.put(JSON.parse(line))
  }, [chips, line])
  useEffect(() => () => chips?.drop(id), [chips, id])
  return { at: useSyncExternalStore(chips?.subscribe ?? alone, () => chips?.at(id)) ?? at, ref }
}

/**
 * Its talk, as said on it: how many messages (the last words on hover) - on an arc, with room, in words; a click shows who
 * said what, and only its lines. It sits on its own line (`points`), none over another; hovered or focused, it marks its
 * line and its two cards.
 */
function TalkLabel({
  id,
  data,
  x,
  y,
  points,
  words = false,
}: {
  id: string
  data: LineData
  x: number
  y: number
  points?: Pt[]
  words?: boolean
}) {
  const { showTalk, hoverTalk } = useContext(NodeActions)
  const { at, ref } = useChipAt<HTMLButtonElement>(id, points, { x, y }, (words ? 100 : 44) + (data.colour ? 12 : 0))
  const mark =
    (on: boolean, byPointer = false) =>
    () =>
      hoverTalk?.(on ? id : null, byPointer)
  return (
    <EdgeLabelRenderer>
      <button
        ref={ref}
        type="button"
        className={`edge-talk nodrag nopan${data.faded ? ' edge-faded' : ''}`}
        // (The words stay in the text colour: the pair's colour is on the border and the dot, never text to read.)
        style={{
          transform: `translate(-50%, -50%) translate(${at.x}px, ${at.y}px)`,
          ...(data.colour && { borderColor: data.colour }),
        }}
        title={[data.who, data.last && `the last: ${data.last}`].filter(Boolean).join(' · ') || undefined}
        aria-label={talkName(data)}
        onMouseEnter={mark(true, true)}
        onMouseLeave={mark(false)}
        onFocus={mark(true)}
        onBlur={mark(false)}
        onClick={event => {
          event.stopPropagation() // (not a click on the empty canvas)
          showTalk?.(id)
        }}
      >
        {data.colour && <span className="edge-talk-dot" style={{ background: data.colour }} aria-hidden="true" />}💬{' '}
        {data.messages}
        {words && ` message${data.messages === 1 ? '' : 's'}`}
      </button>
    </EdgeLabelRenderer>
  )
}

/** A line the canvas draws square: two cards one over the other joined round their right, or a line with talk on it. */
export function LaneEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  markerEnd,
  style,
  data,
  animated,
}: EdgeProps<Line>) {
  const [path, x, y] = lanePath({ sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition }, data)
  // (Its count on its own side where it goes round outside both its ends - not in the gap it starts and ends in.)
  const corners = pointsOf(path)
  const spot = (sourcePosition === Position.Bottom && targetPosition === Position.Bottom
    ? flip(outerSpot(corners.map(flip)))
    : outerSpot(corners)) ?? { x, y }
  const side = data?.map ? undefined : sideIn(data?.points)
  return (
    <>
      {/* (At work, on a trunk with others: not through its dashes.) */}
      {animated && (side || data?.findings !== undefined) && (
        // (Whole: React Flow dashes every path of a line at work.)
        <path d={path} fill="none" stroke="var(--bg)" strokeWidth={4} style={{ strokeDasharray: 'none' }} />
      )}
      <BaseEdge id={id} path={path} {...arrowOf(markerEnd, data)} style={style} />
      {side && !data?.messages && <circle cx={side.x} cy={side.y} r={3} fill={style?.stroke} />}
      {data?.messages && <TalkLabel id={id} data={data} x={spot.x} y={spot.y} points={corners} />}
      {data?.findings !== undefined && (
        <FindingsLabel id={id} data={data} x={x} y={y} points={corners} from={sourcePosition} to={targetPosition} />
      )}
    </>
  )
}

/** Where a line of a group in rows meets a box's side. */
const sideIn = (points?: Pt[]) =>
  points?.find((p, i, all) => (all[i + 1] ?? all[i - 1]).y === p.y && (i === 0 || i === all.length - 1))

const flip = <T extends Pt | null>(p: T) => (p && { x: p.y, y: p.x }) as T

/** A square line through these corners, each rounded. */
const through = (points: Pt[]): string =>
  points
    .map((p, i) => {
      const [from, to] = [points[i - 1], points[i + 1]]
      if (!from || !to) return `${from ? 'L' : 'M'}${p.x} ${p.y}`
      const near = (q: Pt) => {
        const far = Math.hypot(q.x - p.x, q.y - p.y)
        const r = Math.min(8, far / 2) / (far || 1)
        return `${p.x + (q.x - p.x) * r} ${p.y + (q.y - p.y) * r}`
      }
      return `L${near(from)}Q${p.x} ${p.y} ${near(to)}`
    })
    .join('')

type Ends = Pick<EdgeProps<Line>, 'sourceX' | 'sourceY' | 'targetX' | 'targetY' | 'sourcePosition' | 'targetPosition'>

/** How far from the middle of its box a line says how many findings it carries. */
const FOUND_BY = 48

/** A line's path past a row, and its label: how many findings on its leg out to the column, talk's count in the column. */
function roundPath(
  { sourceX, sourceY, targetX, targetY }: Ends,
  way: Way,
  findings: boolean,
): [string, number, number] {
  const source = { x: sourceX, y: sourceY }
  const turns = cornersOf({ x: sourceX + (way.beside ?? 0), y: sourceY }, { x: targetX, y: targetY }, way)
  const [, out, side, over] = turns
  const corners = way.beside ? [source, ...turns] : turns
  // (By the box that found them: further on those of others beside it run along.)
  const by = Math.max(-FOUND_BY, Math.min(FOUND_BY, (side.x - out.x) / 2))
  return findings && out.x !== side.x
    ? [through(corners), out.x + by, out.y]
    : [through(corners), side.x, (side.y + over.y) / 2]
}

/** A line of a group in rows, and its label: on the trunk, in the gap over the row its box stands in. */
function trunkPath(points: Pt[], map?: boolean): [string, number, number] {
  if (map) return mapPath(points)
  const turn = points[points.length - 2]
  return [through(points), turn.x, turn.y - 46]
}

/** A line of a map of steps, and its label: in the middle of its longest leg. */
function mapPath(points: Pt[]): [string, number, number] {
  const legs = points.slice(1).map((to, i) => ({ from: points[i], to }))
  const long = ({ from, to }: (typeof legs)[number]) => Math.hypot(to.x - from.x, to.y - from.y)
  const { from, to } = legs.reduce((most, leg) => (long(leg) > long(most) ? leg : most))
  return [through(points), (from.x + to.x) / 2, (from.y + to.y) / 2]
}

/** Findings back to an earlier step, and how many: on the part no other to that step runs on, before the lane outside the
 *  boxes - or, right beside it, where it comes to that. Of two that begin as one (`forks`), where each leaves that lane. */
function backPath(points: Pt[], forks?: boolean): [string, number, number] {
  const out = points[0].y === points[1].y ? 'x' : 'y'
  // (Right of both its ends, or left of them.)
  const ends = [points[0][out], points[points.length - 1][out]]
  const past = (at: number) => Math.max(at - Math.max(...ends), Math.min(...ends) - at)
  const lane = points.map(p => p[out]).reduce((most, at) => (past(at) > past(most) ? at : most))
  const at = forks ? points.findLastIndex(p => p[out] === lane) : points.findIndex(p => p[out] === lane)
  if (forks || at < 2) return [through(points), points[at].x, points[at].y]
  // (On its longest level part: over an upright one the words lie on the box beside it.)
  const [from, to] = points
    .slice(1, at + 1)
    .map((p, i) => [points[i], p])
    .reduce((most, leg) => (Math.abs(leg[1].x - leg[0].x) > Math.abs(most[1].x - most[0].x) ? leg : most))
  return [through(points), (from.x + to.x) / 2, (from.y + to.y) / 2]
}

/**
 * A lane's path, and where React Flow would label it. Out of one card's right and into another's right side - two one over
 * the other joined round their right (`lineOf`) -, with talk on it: a bracket ARC_HOOK out, its count clear of both
 * cards in the middle of its leg. Going down the same, turned: out of the foot and back into it, or into a top. Past a
 * row (`way`): round it.
 */
export function lanePath(ends: Ends, data?: LineData): [string, number, number] {
  const { sourceX, sourceY, targetX, targetY, sourcePosition: from, targetPosition } = ends
  const across = from === Position.Right && targetPosition === Position.Left
  const upDown = [from, targetPosition].sort().join() === `${Position.Bottom},${Position.Top}`
  const bracket = from === targetPosition && !!data?.messages
  if (data?.findings !== undefined) return foundPath(ends, data)
  if (data?.points) return trunkPath(data.points, data.map)
  if (data?.way) return roundPath(ends, data.way, false)
  const down = from === Position.Bottom && targetPosition === Position.Top && sourceX !== targetX
  const [path, x, y] = getSmoothStepPath({
    sourceX,
    sourceY,
    sourcePosition: from,
    targetX,
    targetY,
    targetPosition,
    borderRadius: 8,
    ...(across && bendOf(sourceX, targetX)),
    // (React Flow's 20 px stubs, longer than half the gap between two one over the other, stepped back behind both: the
    // bend half way.)
    ...(down && { centerY: bendOf(sourceY, targetY).centerX }),
    ...(upDown && { offset: Math.min(20, Math.abs(targetY - sourceY) / 2) }),
    ...(bracket && { offset: ARC_HOOK }),
  })
  return [path, x, y]
}

/** Findings, where the layout found their way; else straight to the box beside; or, past others of a column, round its right:
 *  on one line with those of the others, how many by the box that found them. */
function foundPath(ends: Ends, { points, way, forks }: LineData): [string, number, number] {
  if (points) return backPath(points, forks)
  if (way) return roundPath(ends, way, true)
  const round = ends.sourcePosition === ends.targetPosition
  const [path, x, y] = getSmoothStepPath({ ...ends, borderRadius: 8, ...(round && { offset: ARC_HOOK }) })
  return round && ends.sourcePosition === Position.Right ? [path, ends.sourceX + ARC_HOOK, ends.sourceY] : [path, x, y]
}

/** Where a line's arrow goes: at its end, or - drawn from the end it goes to (`turned`) - at its start. */
const arrowOf = (marker: string | undefined, data: LineData | undefined) =>
  data?.turned ? { markerStart: marker } : { markerEnd: marker }

/** What the pointer shows, and the keyboard too (canvas.css). */
const pointedAt = (title?: string) => (title ? { title, tabIndex: 0, role: 'note' } : {})

/** How the findings a line carries stand, their mark before it: on it - beside it where it runs straight from one box to the next, so
 *  that it is seen (slice 84d). On a map, and on a way past a row, on its own line (`points`), over no other's. */
function FindingsLabel({
  id,
  data,
  x,
  y,
  points,
  from,
  to,
}: { id: string; data: LineData; points: Pt[]; from: Position; to: Position } & Pt) {
  const onIt = data.points || data.way
  const { at, ref } = useChipAt<HTMLDivElement>(id, onIt ? points : undefined, { x, y }, 74)
  const across = from === Position.Left || from === Position.Right
  const beside = across ? '-50%, calc(-100% - 6px)' : '6px, -50%'
  const by = onIt || from === to ? '-50%, -50%' : beside
  return (
    <EdgeLabelRenderer>
      <div
        ref={ref}
        className={`edge-arc nodrag nopan${data.past ? ' edge-arc-past' : ''}${data.faded ? ' edge-faded' : ''}`}
        {...pointedAt(data.whys)}
        style={{ transform: `translate(${by}) translate(${at.x}px, ${at.y}px)` }}
      >
        {data.look && <FoundMark look={data.look} size={12} />}
        {/* (A number and its word stay on one line.) */}
        {(data.past ?? data.said)?.replace(/(\d) /g, '$1\u00a0')}
      </div>
      {data.to && <span className="visually-hidden">back to {data.to}</span>}
    </EdgeLabelRenderer>
  )
}

/**
 * K-shared-bagli: an agent's line to its card - one short straight line from its box's edge, a dot at each end, in its
 * colour. Where it runs is the layout's.
 * (Filled, and small: hollow rings at both ends of so short a line read as a broken one - the user, 28 Oct.)
 */
export function LevelEdge({ id, style, data }: EdgeProps<Line>) {
  if (!data?.line) return null
  const { x1, y1, x2, y2 } = data.line
  const door = `edge-door${data.faded ? ' edge-faded' : ''}`
  const dot = { stroke: data.colour, fill: data.colour }
  return (
    <>
      <BaseEdge id={id} path={`M ${x1} ${y1} L ${x2} ${y2}`} style={style} />
      <circle className={door} style={dot} cx={x1} cy={y1} r={3} />
      <circle className={door} style={dot} cx={x2} cy={y2} r={3} />
    </>
  )
}
