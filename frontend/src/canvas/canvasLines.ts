import type { Edge } from '@xyflow/react'
import type { GraphEdge } from './deriveGraph'
import type { LineData } from './edges'
import { crosses, DASH, isWait } from './layout'
import type { Rect } from './viewport'

/** How each line of the work is drawn: where it leaves and comes in, its colour, class, width and dashes. */

/** A line that goes round the rows (`ways`), foot to top: with an arrow where it says something, none on a line of the work. */
export const roundLine = (e: GraphEdge, data: LineData): Partial<Edge> => ({
  type: e.talk || e.messages || e.findings !== undefined || isWait(e) ? 'lane' : 'round',
  sourceHandle: undefined,
  targetHandle: undefined,
  data,
})

/**
 * An approved plan's line straight down to the Lead under it, or a message's to its plan under it: a relation, not a
 * flow - no arrow, no tab stop, nothing read out.
 */
export const planLine = (e: GraphEdge): Edge => ({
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

/** A talk line's two ends, in one order: who talked with whom, whichever spoke first. */
export const pairOf = (e: GraphEdge) => [e.source, e.target].sort((a, b) => a.localeCompare(b)).join('|')

/** Talk on a line: whether it is drawn as talk - one of edges.tsx's lines - and its pair's colour. */
export const talkOf = (e: GraphEdge, drawn: Partial<Edge>, talkHues: Map<string, string>) => ({
  talking: !!e.talk && !!e.messages && !!drawn.type,
  talkHue: e.talk && e.messages ? talkHues.get(pairOf(e)) : undefined,
})

/**
 * A line's colour: a card's, findings', its talk pair's, at work or handed, a member's to its discussion
 * (talk with no messages: its own colour, not a sub-agent's grey - the user's, 21 Nov), or none of those.
 */
export const edgeColour = (e: GraphEdge, talkHue: string | undefined, talking: boolean): string =>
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
export const edgeClass = (e: GraphEdge, lit: GraphEdge[] | null): string | undefined =>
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
export function foundEnds(
  s: Rect,
  t: Rect,
  others: Rect[],
  down: boolean,
): Pick<Edge, 'sourceHandle' | 'targetHandle'> {
  const [from, to] = [s, t].map(box => ({ x: box.x + box.width / 2, y: box.y + box.height / 2 }))
  if (crosses({ x1: from.x, y1: from.y, x2: to.x, y2: to.y }, others)) return { targetHandle: 'side-in' }
  return (down ? to.x < from.x : to.y < from.y)
    ? { sourceHandle: 'up-out', targetHandle: 'up-in' }
    : { sourceHandle: 'found-out', targetHandle: 'found-in' }
}

/** What a line React Flow draws says on it: its messages, counted. */
export const edgeLabel = (e: GraphEdge): string | undefined =>
  e.messages ? `${e.messages} message${e.messages > 1 ? 's' : ''}` : undefined

/** How thick a line is: lit, at work or talk or to a card, waiting, or any other. */
export const edgeWidth = (e: GraphEdge, lit: GraphEdge[] | null, talking: boolean): number =>
  lit?.includes(e) ? 3 : e.active || talking || e.shared || e.step ? 2 : e.waits || e.past ? 1 : 1.5

/** How a line is dashed, by what it is (`DASH`); undefined, a solid line. */
export const edgeDash = (e: GraphEdge, talking: boolean): string | undefined =>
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
