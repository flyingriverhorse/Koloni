import { useLayoutEffect, useRef, type KeyboardEvent, type MouseEvent, type ReactNode } from 'react'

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
  onKeyDown,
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
  onKeyDown?: (event: KeyboardEvent) => void
  onClick: (event: MouseEvent) => void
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
      onKeyDown={onKeyDown}
      onClick={event => !why && !working && onClick(event)}
    >
      {children}
    </button>
  )
}

/** How long after a button came to say something else a press on it is not taken for that. */
const SETTLES = 700

/**
 * A button that may send, or comes to say Push once it is done: a press meant for what it said before sends nothing.
 * A key held down and the second half of a double click never count; nor, where it reaches the remote (`sends`), does
 * a press just after its words changed.
 */
export function SendAct({
  words,
  sends = true,
  icon,
  onClick,
  ...act
}: Omit<Parameters<typeof Act>[0], 'children' | 'onKeyDown' | 'onClick'> & {
  words: string
  sends?: boolean
  icon?: ReactNode
  onClick: () => void
}) {
  const last = useRef({ words, since: -Infinity })
  useLayoutEffect(() => {
    if (last.current.words !== words) last.current = { words, since: performance.now() }
  }, [words])
  return (
    <Act
      {...act}
      onKeyDown={event => event.repeat && ['Enter', ' '].includes(event.key) && event.preventDefault()}
      onClick={event => event.detail < 2 && !(sends && performance.now() - last.current.since < SETTLES) && onClick()}
    >
      {icon}
      {words}
    </Act>
  )
}
