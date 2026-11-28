import type { ReactNode, Ref } from 'react'

interface Props {
  /** The folder button (slice 86a): the open chat's main folder. */
  folder: ReactNode
  /** The project's git, beside it (slice 70). */
  git?: ReactNode
  title: string
  /** Where commands run: said beside the folder where that is Docker. */
  location?: 'host' | 'docker'
  /** A place after the title for the canvas's turn list: given only while the canvas is shown. */
  turns?: Ref<HTMLSpanElement>
  children?: ReactNode
}

export function TopBar({ folder, git, title, location, turns, children }: Props) {
  return (
    <header className="topbar">
      <div className="topbar-title">
        {folder}
        {/* Where commands run, said only where it is not this machine (0.1.11): docker, always. */}
        {location === 'docker' && <span className="tag">docker</span>}
        {git}
        <span className="muted">/</span>
        <strong title={title}>{title}</strong>
        {turns && <span ref={turns} className="topbar-turns" />}
      </div>
      <div className="topbar-right">{children}</div>
    </header>
  )
}
