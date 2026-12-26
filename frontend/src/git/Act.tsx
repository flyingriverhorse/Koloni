import type { ReactNode } from 'react'

/**
 * A button of Source control. One that cannot be pressed now (`why`) is quiet and says why in its title - and while a
 * request is on its way (`working`) it does nothing. It keeps the focus either way: a button switched off outright
 * would lose it to nowhere.
 */
export function Act({
  why,
  working = false,
  title,
  className = 'btn btn-small',
  label,
  described,
  from,
  onClick,
  children,
}: {
  why?: string | null
  working?: boolean
  title?: string
  className?: string
  /** Its name for a screen reader, where its words alone do not say which file or branch it is of. */
  label?: string
  /** The id of what is said of it beside it. */
  described?: string
  /** What it opened the full page from (`leavePage`). */
  from?: string
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button
      type="button"
      className={className}
      title={why ?? title}
      aria-label={label}
      aria-describedby={described}
      aria-disabled={why || working ? true : undefined}
      data-off={why ? '' : undefined}
      data-from={from}
      onClick={() => !why && !working && onClick()}
    >
      {children}
    </button>
  )
}
