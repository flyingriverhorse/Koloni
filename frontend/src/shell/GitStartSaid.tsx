import { X } from '@phosphor-icons/react'
import { useApp } from '../state/store'

/**
 * 0.1.14: what KOLONİ said as a folder was opened as a project - "KOLONİ made this folder a git repository and committed
 * 12 files as its first commit (…); left untracked: …", or why it made none - over the page the user opened it from,
 * until closed. The Project page › Tests and git keeps saying it.
 */
export function GitStartSaid() {
  const said = useApp(s => s.gitSaid)
  if (!said) return null
  return (
    <div role="status" aria-label="The folder’s git" className="banner">
      <span className="banner-text">{said.said}</span>
      <button
        type="button"
        className="icon-btn"
        aria-label="Close what KOLONİ said of the folder’s git"
        onClick={() => useApp.setState({ gitSaid: null })}
      >
        <X size={14} />
      </button>
    </div>
  )
}
