/** The focus to `to`, in view with as little scrolling as it takes; a row's is on its button. */
export function focusOn(to: HTMLElement | null) {
  const at = to?.matches('li') ? to.querySelector<HTMLElement>('button') : to
  at?.focus({ preventScroll: true })
  at?.scrollIntoView?.({ block: 'nearest' })
}

/** The same, only where the focus was lost with what had it: never taken from where the user went meanwhile. */
export function refocus(to: HTMLElement | null) {
  if (!document.activeElement || document.activeElement === document.body) focusOn(to)
}
