import { titleOf } from '../agents/agentStatus'
import { X } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { GitChange } from '../api/types'
import { when } from '../canvas/turns'
import { DiffView } from '../changes/DiffView'
import { useApp } from '../state/store'
import { SIDE_WORDS, closeDiff, movedKey, diffName, useScm } from './scm'

type Read = { of: string } & ({ diff: string } | { failed: string })

/** The most files of a commit listed. */
const MOST_FILES = 200

/**
 * The bar's diff in the Workspace (0.1.11, as an editor opens it from Source Control): one file's, of one side - what is
 * staged of it, or what is not yet - under its path, the side, the branch and the last agent on record of it; or a
 * commit's, file by file. A file's is read again with each of the bar's reads, and on what moves its git - a turn's
 * end, a change applied or undone, a take in, a branch switch -, the bar open or not; the bar closes it where its file
 * has nothing left on that side.
 */
export function ScmDiff({ projectId }: { projectId: string }) {
  const diff = useScm(s => s.diff)
  const stamp = useScm(s => s.asked)
  const moved = useApp(s => movedKey(s.conv?.conversation.project_id === projectId ? s.conv : null))
  const switches = useApp(s => s.gitSwitches)
  const branch = useApp(s => s.gitBranch)
  // The Workspace closed under it (its ✕, Esc, its button): the diff is closed with it, the focus back on its row.
  useEffect(
    () => () => {
      if (!useApp.getState().filesOpen) closeDiff()
    },
    [],
  )
  if (!diff) return null
  const commit = diff.side === 'commit'
  const said = commit
    ? [diff.subject]
    : [SIDE_WORDS[diff.side], branch, diff.by && `${titleOf(diff.by.agent)} · ${when(diff.by.at)}`]
  return (
    <>
      <div className="view-where">
        <p className="mono" title={diff.path}>
          <b>{diffName(diff)}</b>
          <span className="muted"> · {said.filter(Boolean).join(' · ')}</span>
        </p>
        <button
          type="button"
          className="icon-btn"
          aria-label="Close the diff"
          title="Close the diff"
          onClick={() => closeDiff(true)}
        >
          <X size={14} />
        </button>
      </div>
      {/* (Selected code here can be asked about, by its path and lines: slice 80; a commit's with the commit, as it is
          not the file as it stands now.) */}
      <div
        className="changes-body"
        data-ask={commit ? '' : diff.path}
        data-ask-commit={commit ? diffName(diff) : undefined}
      >
        {commit ? (
          <CommitFiles key={diff.path} projectId={projectId} sha={diff.path} />
        ) : (
          <FileDiff
            projectId={projectId}
            path={diff.path}
            of={`side=${diff.side}`}
            stamp={`${stamp} ${switches} ${moved}`}
          />
        )}
      </div>
    </>
  )
}

/** One file's diff, of a side of it or of a commit (`of`, as the server is asked), read again as `stamp` changes. */
function FileDiff({ projectId, path, of, stamp }: { projectId: string; path: string; of: string; stamp?: string }) {
  const [read, setRead] = useState<Read | null>(null)
  const key = `path=${encodeURIComponent(path)}&${of}`
  useEffect(() => {
    // (closed since it was drawn - the project changed under it, `SourceControl`: never read under another project)
    if (!useScm.getState().diff) return
    let gone = false
    api.get<{ diff: string }>(`/projects/${projectId}/changes/diff?${key}`).then(
      found => !gone && setRead({ of: key, diff: found.diff }),
      error => !gone && setRead({ of: key, failed: errorText(error) }),
    )
    return () => {
      gone = true
    }
  }, [projectId, key, stamp])
  // (a file clicked while another's diff is on its way: nothing of the other's shown under its name)
  if (read?.of !== key) return null
  return 'failed' in read ? (
    <p className="view-empty muted">{read.failed}</p>
  ) : (
    <DiffView diff={read.diff} path={path} />
  )
}

/** What a commit changed - a merge, what it brought -: its files, the first one's diff open. It never changes: read once. */
function CommitFiles({ projectId, sha }: { projectId: string; sha: string }) {
  const [files, setFiles] = useState<GitChange[] | string | null>(null)
  useEffect(() => {
    if (!useScm.getState().diff) return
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
  if (typeof files === 'string') return <p className="view-empty muted">{files}</p>
  if (files.length === 0)
    return <p className="view-empty muted">No file to show: it changed none, or only secrets, links and submodules.</p>
  return (
    <div className="scm-commit-files">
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
        <span className="muted">{WORDS[file.status]}</span>
      </summary>
      {open && (
        <div data-ask={file.path} data-ask-commit={sha.slice(0, 7)}>
          <FileDiff projectId={projectId} path={file.path} of={`ref=${sha}`} />
        </div>
      )}
    </details>
  )
}

const WORDS: Record<GitChange['status'], string> = {
  M: 'modified',
  A: 'added',
  D: 'deleted',
  R: 'renamed',
  '?': 'new',
}
