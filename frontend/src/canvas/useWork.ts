import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ConvState } from '../state/applyEvent'
import type { GraphEdge, GraphNode } from './deriveGraph'
import { NOWHERE, type Point, besideWork } from './drawn'
import { type Layout, NODE_H, NODE_W } from './layout'
import { REST_MS, useCorner, type useDrawn } from './useDrawn'
import type { Rect, Size } from './viewport'
import { anchorOf, inWay, isMovable, letGo, madeWay, putOnMap, saidOf } from './work'

/** A box of the work being moved: where it is now, as React Flow counts it; `rests`: it was let go of. */
interface Moved {
  id: string
  at: Point
  rests: boolean
}

interface Props {
  drawings: ReturnType<typeof useDrawn>
  /** The turn as it is drawn, what of it the map lays out (work.ts `onMap`), and that layout. */
  nodes: GraphNode[]
  base: { nodes: GraphNode[]; edges: GraphEdge[] }
  auto: Layout
  sizes: Record<string, Size>
  state: ConvState | null
  /** Where the drawings' area begins while no work is drawn. */
  origin: Point
}

/** The user's hands on the boxes of the work: moved, each stays where it was put, or is in the group it was dropped on. */
export function useWork({ drawings, nodes, base, auto, sizes, state, origin }: Props) {
  const { records, boxes, spot, groupOver, keep } = drawings
  const [moved, setMoved] = useState<Moved | null>(null)
  const sizeBy = useCallback(
    (id: string): Size => auto.sizes[id] ?? sizes[id] ?? { width: NODE_W, height: NODE_H },
    [auto, sizes],
  )
  const kept = useMemo(() => putOnMap(base, auto, records, sizeBy), [base, auto, records, sizeBy])
  // (Under the work nothing the user put on the map is counted: the groups do not stir as a box is taken out of one.)
  const counted = drawings.takesAll
    ? base.nodes.filter(node => !isMovable(node, state?.agents ?? []) || !saidOf(node, records)?.at)
    : base.nodes
  const way = madeWay(base.nodes, auto, records, kept)
  const beside = useCorner(besideWork(counted, way, sizes, drawings.takesAll), drawings.writing)
  const corner = beside === NOWHERE ? origin : beside
  // (For what is kept, not for what is being dragged: nothing jumps under the user's hand.)
  drawings.makeWay(
    useMemo(
      () => inWay(base, auto, kept, { boxes, corner, sizeOf: sizeBy }),
      [base, auto, kept, boxes, corner, sizeBy],
    ),
  )
  const inGroup = (id: string) => boxes.some(box => box.id === id)
  /** Where a box that stands in a group is on the canvas, and how big; of any other nothing. */
  const rectOf = (id: string): Rect | undefined => {
    const rect = spot(id, corner)
    return rect && moved?.id === id ? { ...rect, ...moved.at } : rect
  }

  const putDown = async (now: Moved) => {
    const node = nodes.find(one => one.id === now.id)
    const stood = spot(now.id, corner) ?? kept[now.id] ?? auto.positions[now.id]
    if (node && stood) {
      const own = saidOf(node, records)
      const size = spot(now.id, corner) ?? sizeBy(now.id)
      const over = { width: size.width, height: size.height, ...now.at }
      const group = isMovable(node, state?.agents ?? []) ? groupOver(over, corner) : undefined
      const put = letGo(node, now.at, { own, stood, group, anchor: anchorOf(base.nodes, auto) })
      if (put) await keep(own?.id ?? node.id, put, [node.id])
    }
    setMoved(was => (was === now ? null : was))
  }
  useEffect(() => {
    if (!moved?.rests) return
    const rest = window.setTimeout(() => void putDown(moved), REST_MS)
    return () => window.clearTimeout(rest)
    // (As things stood when it came to rest, as in useDrawn.ts.)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [moved])

  const puts = { ...kept }
  if (moved && !inGroup(moved.id)) puts[moved.id] = moved.at
  // (In a group, and the map keeps its place: its lines lead to where it is.)
  for (const { id } of boxes) {
    const rect = auto.positions[id] && rectOf(id)
    if (rect) puts[id] = { x: rect.x, y: rect.y }
  }

  return {
    /** The corner of the drawings' area. */
    corner,
    /** Where the boxes the map lays out stand that are not where it has them. */
    puts,
    rectOf,
    move: (id: string, at: Point, dragging?: boolean) => {
      // (Another taken hold of before the one let go of was kept.)
      if (moved && moved.id !== id) void putDown(moved)
      // (Let go of, it stands on a whole pixel, as it is kept: it does not stir as the record comes.)
      setMoved({ id, at: dragging ? at : { x: Math.round(at.x), y: Math.round(at.y) }, rests: !dragging })
    },
    /** How big one in a group is made; a step is as big as its words. */
    sizeOf: ({ id, kind }: GraphNode): Size | undefined => {
      const rect = kind === 'step' ? undefined : spot(id, corner)
      return rect && { width: rect.width, height: rect.height }
    },
    isMarked: (node: GraphNode) => !!saidOf(node, records)?.mark,
  }
}
