/** What was opened comes in sight, and the head of its panel: in a narrow window that is under everything beside it. */
export function openInView(id: string) {
  document.getElementById(id)?.scrollIntoView?.({ block: 'nearest' })
  document.querySelector('.tools-panel:not([hidden]) .open-panel-head')?.scrollIntoView?.({ block: 'nearest' })
}
