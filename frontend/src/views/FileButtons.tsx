import { ArrowSquareOut, FolderOpen } from '@phosphor-icons/react'
import { type KeyboardEvent, type MouseEvent, useState } from 'react'
import { api, errorText } from '../api/client'
import { fileName, opensAsDocument } from './views'

/**
 * Show in folder - your file manager, the file selected - and, for a document, Open with your system's own program:
 * for a file of the project. `labelled`: with their words beside the icons (under a file that is not text). `tabIndex`:
 * -1 in a tree row that is not the one the arrows are on.
 */
export function FileButtons({
  projectId,
  path,
  labelled = false,
  tabIndex,
}: {
  projectId: string
  path: string
  labelled?: boolean
  tabIndex?: number
}) {
  const [said, setSaid] = useState<string | null>(null)
  const name = fileName(path)
  const ask = (what: 'reveal' | 'open-file') => (event: MouseEvent) => {
    // (in a tree row: the row is not chosen by it)
    event.stopPropagation()
    setSaid(null)
    api.post(`/projects/${projectId}/${what}`, { path }).catch(error => setSaid(errorText(error)))
  }
  // (Enter or Space on it is its own, not the tree's; Esc and the arrows still reach the window and the tree)
  const own = (event: KeyboardEvent) => (event.key === 'Enter' || event.key === ' ') && event.stopPropagation()
  const look = labelled ? 'view-run' : 'icon-btn'
  return (
    <span className="file-buttons">
      <button
        type="button"
        className={look}
        aria-label={`Show ${name} in its folder`}
        title="Show in folder: your file manager, with the file selected"
        tabIndex={tabIndex}
        onClick={ask('reveal')}
        onKeyDown={own}
      >
        <FolderOpen size={14} aria-hidden />
        {labelled && ' Show in folder'}
      </button>
      {opensAsDocument(path) && (
        <button
          type="button"
          className={look}
          aria-label={`Open ${name} with its program`}
          title="Open with your system's own program for this kind of document"
          tabIndex={tabIndex}
          onClick={ask('open-file')}
          onKeyDown={own}
        >
          <ArrowSquareOut size={14} aria-hidden />
          {labelled && ' Open'}
        </button>
      )}
      {said && (
        <span role="alert" className="file-buttons-said" title={said}>
          {said}
        </span>
      )}
    </span>
  )
}
