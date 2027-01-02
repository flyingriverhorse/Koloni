import type { CanvasThing, DrawnBox } from '../api/types'
import { across, arrange, isArrow, isOfWork } from './drawn'
import type { Rect, Size } from './viewport'

/** What "Do this" hands over of a drawing (0.2.6): which things, and where each stands. Their words are on the server's
 *  record (app/canvas_sent.py), which reads the arrows between them too. */
export interface Sketch {
  boxes: DrawnBox[]
  arrows: number
  /** With none picked: how many of the Orchestrator's stay out. */
  left: number
}

/** The things in `picked`, a group with all it holds - or, with none, all the user drew themselves -, as they stand with
 *  every group open. `work`: the boxes of the work that were put among them. */
export function sketchOf(
  things: CanvasThing[],
  picked: ReadonlySet<string> | null,
  sizeOf: (thing: CanvasThing) => Size,
  work: Rect[],
): Sketch {
  const open = things.map(one => (one.fold ? { ...one, fold: false } : one))
  const wanted = (one: CanvasThing) => (picked ? picked.has(one.id) || picked.has(one.in ?? '') : one.by === 'user')
  const drawn = open.filter(one => !isArrow(one) && !isOfWork(one))
  const chosen = drawn.filter(wanted)
  const left = picked ? 0 : drawn.length - chosen.length
  if (chosen.length === 0) return { boxes: [], arrows: 0, left }
  const places = arrange(open, sizeOf, work)
  const ids = new Set(chosen.map(one => one.id))
  return {
    boxes: chosen.flatMap(({ id }) => {
      const at = across(open, places, id)
      return at ? [{ id, at: [at.x, at.y], size: [at.width, at.height] }] : []
    }),
    arrows: things.filter(one => isArrow(one) && ids.has(one.from!) && ids.has(one.to!)).length,
    left,
  }
}

const counted = (n: number, one: string, more: string) => `${n} ${n === 1 ? one : more}`

/** What of the Orchestrator's stays out, and the way to take it along; false: nothing. */
export const leftOut = ({ left }: Sketch) =>
  left > 0 &&
  `${counted(left, 'box', 'boxes')} of the Orchestrator’s ${left === 1 ? 'stays' : 'stay'} out. To send those too, pick them together with yours.`

/** "4 boxes, 2 arrows": what goes, as the message in the chat says it. */
export const saysOf = ({ boxes, arrows }: Sketch) =>
  [counted(boxes.length, 'box', 'boxes'), ...(arrows ? [counted(arrows, 'arrow', 'arrows')] : [])].join(', ')
