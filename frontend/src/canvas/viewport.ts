/**
 * Where the canvas looks: what its view becomes when the stage it is drawn on changes.
 *
 * A panel that opens beside the stage (the inspector, the chat) or a window that lies over
 * it (an agent's) is no reason to draw the turn smaller: the zoom stays, and the view only
 * moves, so that what is selected is still to be seen. Everything here is a pure function
 * of rectangles; the canvas measures them and moves.
 */
import { getViewportForBounds } from '@xyflow/react'
import { EDGE, FIT_MAX_ZOOM, LEAST_ZOOM, READ_ZOOM } from './layout'

/** A view of the canvas: a point of the turn at (x, y) is drawn at (x * zoom + view.x, y * zoom + view.y). */
export interface View {
  x: number
  y: number
  zoom: number
}

export interface Size {
  width: number
  height: number
}

/** A rectangle: of the turn (a node, all its nodes) or of the stage (something lying over it). */
export interface Rect extends Size {
  x: number
  y: number
}

/**
 * As far out as the canvas goes by itself, and as close as it goes. A fit takes in the whole turn, so a turn of
 * many nodes is drawn as small as that needs; one of a few nodes is drawn a little closer
 * than life-size, not lost in an empty stage - and never closer than this.
 */
export const MIN_ZOOM = 0.3
export const MAX_ZOOM = 1.6
export { READ_ZOOM }
/** As far out as the user goes, and Fit to all of a long request. */
export const ALL_ZOOM = 0.04
/** The room a fit leaves around the turn, as a share of it (React Flow's own). */
const FIT_PADDING = 0.1

/** The view React Flow's `fitView` gives a turn on a stage of this size. */
export function fitted(bounds: Rect, stage: Size, least = MIN_ZOOM): View {
  return getViewportForBounds(bounds, stage.width, stage.height, least, FIT_MAX_ZOOM, FIT_PADDING)
}

/** All of the turn in a part of the stage, however small that draws it. */
export function allIn(bounds: Rect, part: Rect): View {
  return centredOn(bounds, part, fitted(bounds, part, ALL_ZOOM).zoom)
}

/**
 * Where a long request is looked at while the user has not moved the view: its newest end - `end`, what is at work or the
 * last answer - in the part at the zoom given, with as much before it as fits: its foot where the work goes `down`, else
 * its right. Smaller, while it can be read (`LEAST_ZOOM`), where that brings all of it in, or all its width. Null where
 * all of it fits at that zoom.
 */
export function newestEnd(bounds: Rect, part: Rect, at: number, end: Rect | null, down: boolean): View | null {
  if (fitted(bounds, part).zoom >= at) return null
  const wide = (part.width - 2 * EDGE) / bounds.width
  const whole = Math.min(wide, (part.height - 2 * EDGE) / bounds.height)
  const zoom = down && wide >= LEAST_ZOOM ? Math.min(at, whole >= LEAST_ZOOM ? whole : wide) : at
  const last = end ?? bounds
  /** The view along one of its ways: all in the middle where it fits; else at `last` - its `foot`, or its middle. */
  const along = (at: 'x' | 'y', size: 'width' | 'height', foot: boolean) => {
    const [from, to] = [part[at] + EDGE, part[at] + part[size] - EDGE]
    const [first, far] = [from - bounds[at] * zoom, to - (bounds[at] + bounds[size]) * zoom]
    if (far >= first) return (first + far) / 2
    const wanted = foot
      ? // (Back only as far as brings `last` in; of one longer than the part, its end.)
        Math.min(Math.max(far, from - last[at] * zoom), to - (last[at] + last[size]) * zoom)
      : (from + to) / 2 - (last[at] + last[size] / 2) * zoom
    return Math.max(far, Math.min(first, wanted))
  }
  return { x: along('x', 'width', !down), y: along('y', 'height', down), zoom }
}

/** The view that has the middle of a rectangle of the turn in the middle of a part of the stage, at a zoom. */
function middleIn(rect: Rect, part: Rect, zoom: number): View {
  return {
    x: part.x + part.width / 2 - (rect.x + rect.width / 2) * zoom,
    y: part.y + part.height / 2 - (rect.y + rect.height / 2) * zoom,
    zoom,
  }
}

/** The view that has the middle of the turn in the middle of the stage - or of a part of it - at the zoom given. */
export function centredOn(bounds: Rect, stage: Size | Rect, zoom: number): View {
  return middleIn(bounds, { x: 0, y: 0, ...stage }, zoom)
}

const overlap = (a: Rect, b: Rect) =>
  a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height

/**
 * The largest part of the stage nothing lies over: the stage, cut beside, above or below
 * whatever lies over it, each piece cut again by what still lies over that piece (slice 38e:
 * two windows in opposite corners leave the part between them, not a strip beside both).
 */
export function freePart(stage: Size, covers: Rect[]): Rect {
  return freeParts(stage, covers)[0]
}

/** Every part of the stage nothing lies over, as `freePart` cuts it: the largest first. */
function freeParts(stage: Size, covers: Rect[]): Rect[] {
  const pieces = (part: Rect): Rect[] => {
    const cover = covers.find(c => overlap(part, c))
    if (!cover) return [part]
    const [left, right] = [Math.max(part.x, cover.x), Math.min(part.x + part.width, cover.x + cover.width)]
    const [top, bottom] = [Math.max(part.y, cover.y), Math.min(part.y + part.height, cover.y + cover.height)]
    return [
      { ...part, width: left - part.x },
      { ...part, x: right, width: part.x + part.width - right },
      { ...part, height: top - part.y },
      { ...part, y: bottom, height: part.y + part.height - bottom },
    ]
      .filter(piece => piece.width > 0 && piece.height > 0)
      .flatMap(pieces)
  }
  const free = pieces({ x: 0, y: 0, ...stage }).sort((a, b) => b.width * b.height - a.width * a.height)
  // (All of it covered: as if nothing were.)
  return free.length > 0 ? free : [{ x: 0, y: 0, ...stage }]
}

/**
 * The view after the stage changed under a selected node - a panel opened beside it, or a
 * window over it (`covers`, in the stage's own measure). The zoom is the one it had. A node
 * that is still wholly to be seen leaves the view where it is; one the stage no longer
 * shows, or that something lies over, is brought to the middle of what is free.
 */
export function keepInView(
  view: View,
  stage: Size,
  node: Rect,
  covers: Rect[] = [],
  free = freePart(stage, covers),
): View {
  return inSight(view, stage, node, covers) ? view : middleIn(node, free, view.zoom)
}

/** Whether one sees that a rectangle is there: the beginning of it, as a long text may be larger than the stage. */
export const headSeen = (view: View, stage: Size, { x, y, width, height }: Rect, covers: Rect[]) =>
  inSight(view, stage, { x, y, width: Math.min(width, 160), height: Math.min(height, 40) }, covers)

/** `zoom`, or as far out as a node larger than `part` needs to be seen whole. */
export const noBigger = (node: Rect, part: Rect, zoom: number) =>
  Math.min(
    zoom,
    Math.max(MIN_ZOOM, Math.min((part.width - 2 * EDGE) / node.width, (part.height - 2 * EDGE) / node.height)),
  )

/** Whether a rectangle of the turn is wholly to be seen: on the stage, with nothing over it. */
function inSight(view: View, stage: Size, rect: Rect, covers: Rect[]): boolean {
  const drawn = drawnAt(view, rect)
  const inside =
    drawn.x >= EDGE &&
    drawn.y >= EDGE &&
    drawn.x + drawn.width <= stage.width - EDGE &&
    drawn.y + drawn.height <= stage.height - EDGE
  return inside && !covers.some(cover => overlap(drawn, cover))
}

/**
 * The view with the box picked (`node`) and the boxes of its `row` clear of what lies over the stage, moved no more than
 * that needs - drawn smaller only where they do not fit, and no smaller than can be read (`READ_ZOOM`). Of a longer row
 * the box and as many beside it as there is room for, none cut at the left, where the chat is. And what it holds in view.
 */
export function keepRow(view: View, stage: Size, node: Rect, row: Rect[], covers: Rect[]): { view: View; held: Rect } {
  // (Only across: how far down a card beside them reaches is no matter.)
  const across = (boxes: Rect[]) => ({
    ...boxes.reduce((all, box) => around(all, box), node),
    y: node.y,
    height: node.height,
  })
  const whole = across(row)
  if (inSight(view, stage, whole, covers)) return { view, held: whole }
  const zoomIn = (part: Rect) =>
    Math.min(view.zoom, (part.width - 2 * EDGE) / whole.width, (part.height - 2 * EDGE) / node.height)
  const parts = freeParts(stage, covers)
  const free = parts.reduce((best, part) => (zoomIn(part) > zoomIn(best) ? part : best), parts[0])
  const zoom = Math.min(view.zoom, Math.max(READ_ZOOM, zoomIn(free)))
  // (Smaller about the box picked: it stays under the pointer.)
  const by = view.zoom - zoom
  const from = { x: view.x + (node.x + node.width / 2) * by, y: view.y + (node.y + node.height / 2) * by, zoom }
  const shift = (held: Rect) => Math.abs(into(from, held, free).x - from.x)
  const boxes = [node, ...row].sort((a, b) => a.x - b.x)
  const picked = boxes.indexOf(node)
  const runs = boxes.slice(0, picked + 1).flatMap((_, i) =>
    boxes.slice(picked).map((_, j) => {
      const run = boxes.slice(i, picked + j + 1)
      return { held: across(run), n: run.length }
    }),
  )
  const { held } = runs
    .filter(({ held }) => held.width * zoom <= free.width - 2 * EDGE + 0.01)
    .reduce((best, run) => ((run.n - best.n || shift(best.held) - shift(run.held)) > 0 ? run : best), {
      held: node,
      n: 1,
    })
  const near = into(from, held, free)
  const cut = boxes.some(box => box.x < held.x && drawnAt(near, box).x + box.width * zoom > free.x)
  return { view: cut ? { ...near, x: free.x + EDGE - held.x * zoom } : near, held }
}

/** Where a rectangle of the turn is drawn on the stage. */
const drawnAt = (view: View, rect: Rect): Rect => ({
  x: rect.x * view.zoom + view.x,
  y: rect.y * view.zoom + view.y,
  width: rect.width * view.zoom,
  height: rect.height * view.zoom,
})

/**
 * A fit on a stage - or a part of it - that a panel has made narrower than it was
 * (`fullWidth`): the turn is drawn no smaller than a fit at the full width would draw it.
 * Where that no longer takes in the whole turn, the turn is centred, and a selected node
 * is kept in view.
 */
export function fitNarrowed(bounds: Rect, part: Size | Rect, fullWidth: number, selected: Rect | null): View {
  // Worked out on the part alone; its corner on the stage (beside the chat) is added once, at the end.
  const stage = { width: part.width, height: part.height }
  const [dx, dy] = 'x' in part ? [part.x, part.y] : [0, 0]
  const at = (view: View) => ({ ...view, x: view.x + dx, y: view.y + dy })
  const here = fitted(bounds, stage)
  const least = fitted(bounds, { width: Math.max(fullWidth, stage.width), height: stage.height }).zoom
  if (here.zoom >= least) return at(here)
  const view = centredOn(bounds, stage, least)
  return at(selected ? keepInView(view, stage, selected) : view)
}

/**
 * The view after the stage changed (a panel opened or closed, the chat grew): the selected
 * node and the nodes at work (`work`, taken together) are kept in view, clear of what lies
 * over the stage - in the free part that holds them closest (B-149: beside a tall chat, the
 * strip above it, not the larger one beside it). Where they do not fit at the zoom the view
 * has, it zooms out just enough - never under the least zoom; at the least, the work is
 * wholly in view and the selected node beside it as far as there is room. Only where that
 * leaves nothing of the selected node is it kept first, at the zoom it had. A selected node
 * alone keeps the zoom, as ever.
 */
export function keepWork(view: View, stage: Size, selected: Rect | null, work: Rect | null, covers: Rect[] = []): View {
  if (!work) return selected ? keepInView(view, stage, selected, covers) : view
  const both = selected ? around(selected, work) : work
  const zoomIn = (part: Rect) =>
    Math.min(view.zoom, (part.width - 2 * EDGE) / both.width, (part.height - 2 * EDGE) / both.height)
  // (Of parts that hold them as close, the largest.)
  const free = freeParts(stage, covers).reduce((best, part) => (zoomIn(part) > zoomIn(best) ? part : best))
  const zoom = zoomIn(free)
  if (zoom === view.zoom) return keepInView(view, stage, both, covers, free)
  if (zoom >= MIN_ZOOM) return middleIn(both, free, zoom)
  const least = into(middleIn(both, free, MIN_ZOOM), work, free)
  return !selected || overlap(drawnAt(least, selected), free) ? least : keepInView(view, stage, selected, covers)
}

/** The view moved as little as puts a rectangle of the turn wholly in a part of the stage (its top left, where it is larger). */
function into(view: View, rect: Rect, part: Rect): View {
  const drawn = drawnAt(view, rect)
  const along = (at: number, size: number, from: number, span: number) =>
    Math.max(from + EDGE, Math.min(at, from + span - EDGE - size)) - at
  return {
    ...view,
    x: view.x + along(drawn.x, drawn.width, part.x, part.width),
    y: view.y + along(drawn.y, drawn.height, part.y, part.height),
  }
}

/** The rectangle that holds both. */
function around(a: Rect, b: Rect): Rect {
  const [x, y] = [Math.min(a.x, b.x), Math.min(a.y, b.y)]
  return {
    x,
    y,
    width: Math.max(a.x + a.width, b.x + b.width) - x,
    height: Math.max(a.y + a.height, b.y + b.height) - y,
  }
}

/**
 * Whether a hover of a line may start. A pan the canvas makes itself (a pick, a panel opened) moves its lines under a
 * still pointer, and the browser says the pointer entered a line that passed under it: that is no hover - lit for a
 * frame, it would take the place of the pick's lines. Only the pointer's own move, to another place, opens it again.
 */
export class HoverGate {
  private at: { x: number; y: number } | null = null
  private still: { x: number; y: number } | null = null

  /** The pointer moved, or the browser said so of a still one (the same place). */
  moved(x: number, y: number) {
    if (this.still && (x !== this.still.x || y !== this.still.y)) this.still = null
    this.at = { x, y }
  }

  /** The canvas pans itself, the pointer where it is (not known: any place). */
  panned() {
    this.still = this.at ?? { x: Number.NaN, y: Number.NaN }
  }

  get open(): boolean {
    return this.still === null
  }
}
