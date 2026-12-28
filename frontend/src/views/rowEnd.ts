export const focusShown = () =>
  requestAnimationFrame(() => document.querySelector<HTMLElement>('.work-row [aria-selected="true"]')?.focus())

/** The tab shown, in view: as it opens at the row's end, and as the row narrows. */
export function inView() {
  // (no value given back: newer browsers answer with a promise, which an effect would take for its clean-up)
  document.querySelector('.view-tabs [aria-selected="true"]')?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' })
}

/**
 * The row of tabs ends before Changes, at the right end of the canvas's row - or, a panel beside the stage, at the
 * stage's edge. (Both looked up each time: the page of Source control takes the canvas's row away, and back anew.)
 */
function tell() {
  const [row, stage, right] = ['.work-row', '.stage', '.canvas-row-right'].map(one =>
    document.querySelector<HTMLElement>(one),
  )
  if (!row || !stage || !right) return
  const over = stage.getBoundingClientRect().right - right.getBoundingClientRect().left
  row.style.setProperty('--row-end', `${Math.max(0, Math.round(over))}px`)
  inView()
}

/** On the stage, and on Changes (its `ref`): either one's size changed, the row's end is where it is now. */
export function endsRow(el: Element | null | undefined) {
  if (!el || typeof ResizeObserver === 'undefined') return
  const watch = new ResizeObserver(tell)
  watch.observe(el)
  return () => watch.disconnect()
}
