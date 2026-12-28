import { useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { GitChange } from '../api/types'
import { DiffView } from '../changes/DiffView'
import { SIDE_BY_SIDE } from '../changes/split'
import { useWidth } from '../views/TwoPane'
import { GIT_SAYS } from '../views/changeGroups'

type Read = { of: string } & ({ diff: string } | { failed: string })

/** The most files of a commit listed. */
const MOST_FILES = 200

/**
 * One file's lines, of a side of it - what is ticked, what is not - or of a commit (`of`, as the server is asked), read
 * again as `stamp` changes. Side by side where that was chosen and there is room for two columns.
 */
export function FileDiff({
  projectId,
  path,
  of,
  stamp,
  split = false,
}: {
  projectId: string
  path: string
  of: string
  stamp?: string
  split?: boolean
}) {
  const box = useWidth()
  const [read, setRead] = useState<Read | null>(null)
  const key = `path=${encodeURIComponent(path)}&${of}`
  useEffect(() => {
    let gone = false
    api.get<{ diff: string }>(`/projects/${projectId}/changes/diff?${key}`).then(
      found => !gone && setRead({ of: key, diff: found.diff }),
      error => !gone && setRead({ of: key, failed: errorText(error) }),
    )
    return () => {
      gone = true
    }
  }, [projectId, key, stamp])
  // (a file chosen while another's lines are on their way: nothing of the other's shown under its name)
  const mine = read?.of === key ? read : null
  return (
    <div ref={box.measure} className="scm-lines">
      {mine && 'failed' in mine && <p className="scm-note">{mine.failed}</p>}
      {mine && 'diff' in mine && (
        <DiffView diff={mine.diff} path={path} split={split && (box.width ?? Infinity) >= SIDE_BY_SIDE} />
      )}
    </div>
  )
}

/** What a commit changed - a merge, what it brought -: its files, the first one's lines open. It never changes: read once. */
export function CommitFiles({ projectId, sha }: { projectId: string; sha: string }) {
  const [files, setFiles] = useState<GitChange[] | string | null>(null)
  useEffect(() => {
    let gone = false
    api.get<GitChange[] | null>(`/projects/${projectId}/changes?ref=${sha}`).then(
      found =>
        !gone &&
        setFiles(found ?? 'git could not compare this commit: a part of it may not be in this copy of the project.'),
      error => !gone && setFiles(errorText(error)),
    )
    return () => {
      gone = true
    }
  }, [projectId, sha])
  if (files === null) return null
  if (typeof files === 'string') return <p className="scm-note">{files}</p>
  if (files.length === 0)
    return <p className="scm-note">No file to show: it changed none, or only links and submodules.</p>
  return (
    <div className="scm-commit-files" data-ask="" data-ask-commit={sha.slice(0, 7)}>
      {files.slice(0, MOST_FILES).map((file, n) => (
        <CommitFile key={file.path} projectId={projectId} sha={sha} file={file} first={n === 0} />
      ))}
      {files.length > MOST_FILES && (
        <p className="muted">and {files.length - MOST_FILES} more files, not listed here</p>
      )}
    </div>
  )
}

function CommitFile({
  projectId,
  sha,
  file,
  first,
}: {
  projectId: string
  sha: string
  file: GitChange
  first: boolean
}) {
  const [open, setOpen] = useState(first)
  return (
    <details
      className="merge-file"
      aria-label={file.path}
      open={open}
      onToggle={event => setOpen(event.currentTarget.open)}
    >
      <summary className="mono">
        <span>{file.path}</span>
        <span className="muted">{file.status === '?' ? 'new' : GIT_SAYS[file.status]}</span>
      </summary>
      {/* (Selected lines can be asked about - slice 80 -, as of this commit: the file may not stand so any more.) */}
      {open && (
        <div data-ask={file.path} data-ask-was={file.was} data-ask-commit={sha.slice(0, 7)}>
          <FileDiff projectId={projectId} path={file.path} of={`ref=${sha}`} />
        </div>
      )}
    </details>
  )
}
