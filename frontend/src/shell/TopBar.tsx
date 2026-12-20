import type { ReactNode, Ref } from 'react'

interface Props {
  /** The folder button (slice 86a): the open chat's main folder. */
  folder: ReactNode
  /** The project's git, beside it (slice 70). */
  git?: ReactNode
  title: string
  /** A place after the title for the canvas's turn list: given only while the canvas is shown. */
  turns?: Ref<HTMLSpanElement>
  children?: ReactNode
}

export function TopBar({ folder, git, title, turns, children }: Props) {
  return (
    <header className="topbar">
      <div className="topbar-title">
        {folder}
        {git}
        <span className="muted">/</span>
        <strong title={title}>{title}</strong>
        {turns && <span ref={turns} className="topbar-turns" />}
      </div>
      <div className="topbar-right">{children}</div>
    </header>
  )
}
