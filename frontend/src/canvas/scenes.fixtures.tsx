import { act, render, waitFor } from '@testing-library/react'
import { expect, vi } from 'vitest'
import type { ConvState } from '../state/applyEvent'
import { CanvasView } from './CanvasView'
import { deriveGraph } from './deriveGraph'
import { foldGraph, writeFolds } from './foldGraph'
import { FILE_H, layoutGraph, NODE_H, NODE_W } from './layout'

// A turn drawn as the canvas draws it: its boxes and every line's path, to say no line runs behind a card. (The owner's
// pictures of 9 Dec were of team frames: gone with teams, 0.2.1.)

type Box = { id: string; kind: string; x: number; y: number; width: number; height: number; parent?: string }
export type Drawn = {
  frames: Omit<Box, 'id' | 'kind'>[]
  nodes: Box[]
  edges: { id: string; source: string; target: string; d: string; cls: string }[]
}

/**
 * A turn as the real canvas draws it, in jsdom: every node as big as the layout makes it - its dots in the middle of its
 * sides - and every line's path as React Flow (or
 * edges.tsx) draws it between them, on a canvas so wide. (Call `cleanup`, `vi.unstubAllGlobals` and `vi.restoreAllMocks` after.)
 */
export async function drawScene(state: ConvState, folds: Record<string, boolean> = {}, wide = 1600): Promise<Drawn> {
  writeFolds(state.conversation.id, folds)
  const g = foldGraph(deriveGraph(state), folds)
  const { sizes } = layoutGraph(
    g.nodes,
    g.edges,
    localStorage.getItem('koloni-canvas-direction') === 'right' ? 'right' : 'down',
  )
  // (A card is as wide as the canvas's rows let it.)
  const widthOf = (id: string) => {
    const { width, height } = document.querySelector<HTMLElement>(`.react-flow__node[data-id="${id}"]`)?.style ?? {}
    return width && height ? { width: parseFloat(width), height: parseFloat(height) } : undefined
  }
  const files = new Set(g.nodes.filter(n => n.kind === 'attachment').map(n => n.id))
  const sizeOf = (id: string) => widthOf(id) ?? sizes[id] ?? { width: NODE_W, height: files.has(id) ? FILE_H : NODE_H }
  const watchers: { element: Element; told: ResizeObserverCallback }[] = []
  vi.stubGlobal(
    'ResizeObserver',
    class {
      told: ResizeObserverCallback
      constructor(told: ResizeObserverCallback) {
        this.told = told
      }
      observe(element: Element) {
        watchers.push({ element, told: this.told })
      }
      unobserve() {}
      disconnect() {}
    },
  )
  vi.stubGlobal(
    'DOMMatrixReadOnly',
    class {
      m22 = 1
    },
  )
  const original = Element.prototype.getBoundingClientRect
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(function (this: Element) {
    const node = this.closest('.react-flow__node')
    if (!node || !this.classList.contains('react-flow__handle')) return original.call(this)
    const [x, y] = dotOf(this, sizeOf(node.getAttribute('data-id') ?? ''))
    return { left: x, top: y, x, y, width: 0, height: 0, right: x, bottom: y, toJSON() {} } as DOMRect
  })
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(wide)
  render(<CanvasView state={state} onSelect={() => {}} selectedId={null} />)
  await waitFor(() => expect(document.querySelectorAll('.react-flow__node').length).toBeGreaterThan(1))
  for (const { element, told } of watchers) {
    const node = element.matches('.react-flow__node')
    const { width, height } = node ? sizeOf(element.getAttribute('data-id') ?? '') : { width: wide, height: 1000 }
    for (const [name, value] of [
      ['clientWidth', width],
      ['offsetWidth', width],
      ['clientHeight', height],
      ['offsetHeight', height],
    ] as const)
      Object.defineProperty(element, name, { configurable: true, get: () => value })
    act(() => told(node ? [{ target: element } as ResizeObserverEntry] : [], {} as ResizeObserver))
  }
  await waitFor(() => expect(document.querySelectorAll('.react-flow__edge path').length).toBeGreaterThan(0))
  const ends = new Map(g.edges.map(e => [e.id, e]))
  const nodes = Array.from(document.querySelectorAll<HTMLElement>('.react-flow__node')).map(el => {
    const [, x, y] = /translate\((-?[\d.]+)px, ?(-?[\d.]+)px\)/.exec(el.style.transform) ?? ['', '0', '0']
    const id = el.getAttribute('data-id') ?? ''
    const kind =
      Array.from(el.classList)
        .find(c => c.startsWith('react-flow__node-'))
        ?.slice(17) ?? ''
    return { id, kind, x: Number(x), y: Number(y), ...sizeOf(id), parent: g.nodes.find(n => n.id === id)?.parent }
  })
  const edges = Array.from(document.querySelectorAll('.react-flow__edge')).map(el => {
    const id = el.getAttribute('data-id') ?? ''
    return {
      id,
      source: ends.get(id)?.source ?? '',
      target: ends.get(id)?.target ?? '',
      d: el.querySelector('.react-flow__edge-path')?.getAttribute('d') ?? '',
      cls: el.getAttribute('class') ?? '',
    }
  })
  const frames = Array.from(document.querySelectorAll<HTMLElement>('.rows-frame')).map(({ style }) => {
    const [, x, y] = /translate\((-?[\d.]+)px, ?(-?[\d.]+)px\)/.exec(style.transform)!
    return { x: Number(x), y: Number(y), width: parseFloat(style.width), height: parseFloat(style.height) }
  })
  return { frames, nodes, edges }
}

/** Where a dot of a node is: the middle of its side. */
function dotOf(dot: Element, { width, height }: { width: number; height: number }): [number, number] {
  const side = dot.getAttribute('data-handlepos')
  if (side === 'left') return [0, height / 2]
  if (side === 'right') return [width, height / 2]
  return [width / 2, side === 'top' ? 0 : height]
}

/** Points along a path of M, L, Q and C (as React Flow and edges.tsx write them), a few pixels apart. */
export function along(d: string): [number, number][] {
  const parts = [...d.matchAll(/([MLQC])([^MLQC]*)/g)].map(m => ({
    op: m[1],
    n: [...m[2].matchAll(/-?[\d.]+(?:e-?\d+)?/g)].map(Number),
  }))
  const points: [number, number][] = []
  let at: [number, number] = [0, 0]
  for (const { op, n } of parts) {
    const ps: [number, number][] = []
    for (let i = 0; i < n.length; i += 2) ps.push([n[i], n[i + 1]])
    if (op === 'M') at = ps[0]
    else {
      const curve = [at, ...ps]
      const pointAt = (t: number): [number, number] => {
        let row = curve
        while (row.length > 1)
          row = row.slice(1).map((p, i) => [row[i][0] + (p[0] - row[i][0]) * t, row[i][1] + (p[1] - row[i][1]) * t])
        return row[0]
      }
      for (let k = 1; k <= 20; k++) points.push(pointAt(k / 20))
      at = ps[ps.length - 1]
    }
    points.push(at)
  }
  return points
}

/** The lines drawn behind a card - another, or one of its own ends past where it meets it: each line, and the card. */
export function underCards({ nodes, edges }: Pick<Drawn, 'nodes' | 'edges'>): string[] {
  const cards = nodes.filter(n => !n.parent)
  /** (Going down the line of your words sent into an answer comes out from behind their files, right under them.) */
  const itsOwn = (e: Drawn['edges'][number], card: Drawn['nodes'][number]) => {
    const words = nodes.find(n => n.id === e.source && n.kind === 'request')
    return card.x === words?.x && /^(attachment|files):/.test(card.id) && card.y > words.y
  }
  return edges.flatMap(e =>
    cards
      .filter(c => !itsOwn(e, c))
      .filter(c =>
        along(e.d).some(([x, y]) => x > c.x + 2 && x < c.x + c.width - 2 && y > c.y + 2 && y < c.y + c.height - 2),
      )
      .map(c => `${e.id} under ${c.id}`),
  )
}
