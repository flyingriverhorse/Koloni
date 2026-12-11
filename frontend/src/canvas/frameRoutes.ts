import { type Drawn, footOf, legsBut } from './checksWays'
import type { GraphEdge, GraphNode } from './deriveGraph'
import { arced, frameLine, laneLegs, wallsOf } from './layout'

type Rect = { x: number; y: number; width: number; height: number }
type Point = { x: number; y: number }
type Way = { source: string; target: string; points: Point[]; turned?: boolean }

const legsOf = (points: Point[]): Drawn['legs'] =>
  points.slice(1).map((q, k) => ({ x1: points[k].x, y1: points[k].y, x2: q.x, y2: q.y }))

/**
 * A frame's own lines - from its door, or between two of its nodes, not on an arc - that go round its cards (`frameLine`),
 * by edge id; the rest React Flow draws from their handles. One after the other, each kept off the lines drawn before it of
 * other ends (the owner's, 11 Dec: an Evolve's lines ran down one channel on top of each other): it may cross them, and
 * share a leg only with a line out of the same card - a fork - or into the same one - a join. The short ones first, so that
 * those React Flow draws straight stay so and the long ones go beside them. Returns the ways, and every frame's legs drawn
 * (for the lines into its Checks, `checksInWays`).
 */
export function frameRoutes(
  edges: GraphEdge[],
  byId: Map<string, GraphNode>,
  rect: (id: string) => Rect,
  cards: GraphNode[],
  placed: (id: string) => boolean,
): { ways: Record<string, Way>; drawn: Map<string, Drawn[]> } {
  const ways: Record<string, Way> = {}
  const drawn = new Map<string, Drawn[]>()
  // (A frame's door is a point on its left edge, not the frame's middle.)
  const centre = (id: string) =>
    byId.get(id)?.kind === 'team'
      ? [rect(id).x, rect(id).y + 38]
      : [rect(id).x + rect(id).width / 2, rect(id).y + rect(id).height / 2]
  const far = (e: GraphEdge) => {
    const [[a, b], [c, d]] = [centre(e.source), centre(e.target)]
    return Math.abs(a - c) + Math.abs(b - d)
  }
  const ours = edges.filter(e => {
    const frame = byId.get(e.target)?.team
    const door = byId.get(e.source)?.kind === 'team'
    return frame && !e.cross && !arced(e) && (door || byId.get(e.source)?.team === frame) && placed(e.source)
  })
  for (const e of [...ours].sort((a, b) => far(a) - far(b))) {
    const frame = byId.get(e.target)!.team!
    const door = byId.get(e.source)?.kind === 'team'
    const before = drawn.get(frame) ?? []
    // (A line into its Checks is drawn again after, by `checksInWays`, off these: its legs here are not drawn - none kept.)
    const checks = byId.get(e.target)?.kind === 'checks'
    const taken = checks ? [] : legsBut(before, e.source, e.target)
    const boxes = [
      ...cards.filter(n => n.team === frame).map(n => rect(n.id)),
      ...wallsOf(rect(frame), footOf(byId.get(frame))),
    ]
    const { source, target, points, turned } = frameLine(e, rect, door, boxes, taken)
    if (points) ways[e.id] = { source, target, points, turned }
    const legs = points ? legsOf(points) : laneLegs(rect(source), rect(target), door)
    if (!checks) drawn.set(frame, [...before, { source: e.source, target: e.target, legs }])
  }
  return { ways, drawn }
}
