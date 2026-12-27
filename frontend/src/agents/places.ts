import { type RefObject, useLayoutEffect, useState } from 'react'

export const CELL_HIGH = 176
export const CELL_SLOPE = 41
const WIDE = 186
const GAP = 3
/** Before its width is known (and in a test, which draws nothing). */
const UNKNOWN = 744

/** Where a frame's cells stand, by how wide the frame is: rows of them set into each other, two to a row where it is
 *  narrow, and one under the other where two would not hold a role's name. */
export function places(count: number, width: number) {
  const across = width < 350 ? 1 : Math.max(2, Math.floor(width / WIDE))
  const wide = across === 1 ? Math.min(width, 240) : width / across
  // (One under the other nothing is set into the row before it.)
  const step = across === 1 ? CELL_HIGH + GAP : CELL_HIGH - CELL_SLOPE + GAP
  const cells: { left: number; top: number }[] = []
  for (let row = 0; cells.length < count; row++) {
    const odd = across > 1 && row % 2 === 1
    const from = across === 1 ? (width - wide) / 2 : odd ? wide / 2 : 0
    for (let at = 0; at < (odd ? across - 1 : across) && cells.length < count; at++)
      cells.push({ left: from + at * wide, top: row * step })
  }
  return { cells, wide: wide - GAP, high: count ? cells[count - 1].top + CELL_HIGH : 0 }
}

/** How wide a box is drawn, kept as it changes: the frame's own width, not the window's. */
export function useWidth(box: RefObject<HTMLElement | null>): number {
  const [width, setWidth] = useState(0)
  useLayoutEffect(() => {
    const el = box.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const read = () => setWidth(el.clientWidth)
    read()
    const watch = new ResizeObserver(read)
    watch.observe(el)
    return () => watch.disconnect()
  }, [box])
  return width || UNKNOWN
}
