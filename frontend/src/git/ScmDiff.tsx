import { titleOf } from '../agents/agentStatus'
import { X } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import { when } from '../canvas/turns'
import { DiffView } from '../changes/DiffView'
import { useApp } from '../state/store'
import { SIDE_WORDS, closeDiff, movedKey, useScm } from './scm'

type Read = { of: string } & ({ diff: string } | { failed: string })

/**
 * The bar's diff in the Workspace (0.1.11, as an editor opens it from Source Control): one file's, of one side - what is
 * staged of it, or what is not yet - under its path, the side, the branch and the last agent on record of it. Read
 * again with each of the bar's reads, and on what moves its git - a turn's end, a change applied or undone, a take in, a
 * branch switch -, the bar open or not; the bar closes it where its file has nothing left on that side.
 */
export function ScmDiff({ projectId }: { projectId: string }) {
  const diff = useScm(s => s.diff)
  const stamp = useScm(s => s.asked)
  const moved = useApp(s => movedKey(s.conv?.conversation.project_id === projectId ? s.conv : null))
  const switches = useApp(s => s.gitSwitches)
  const branch = useApp(s => s.gitBranch)
  const [read, setRead] = useState<Read | null>(null)
  const [path, side] = [diff?.path, diff?.side]
  const key = `${side}:${path}`
  useEffect(() => {
    // (closed since it was drawn - the project changed under it, `SourceControl`: never read under another project)
    if (!path || !side || useScm.getState().diff?.path !== path) return
    let gone = false
    const of = `${side}:${path}`
    api.get<{ diff: string }>(`/projects/${projectId}/changes/diff?path=${encodeURIComponent(path)}&side=${side}`).then(
      found => !gone && setRead({ of, diff: found.diff }),
      error => !gone && setRead({ of, failed: errorText(error) }),
    )
    return () => {
      gone = true
    }
  }, [projectId, path, side, stamp, moved, switches])
  // The Workspace closed under it (its ✕, Esc, its button): the diff is closed with it, the focus back on its row.
  useEffect(
    () => () => {
      if (!useApp.getState().filesOpen) closeDiff()
    },
    [],
  )
  if (!diff) return null
  // (a file clicked while another's diff is on its way: nothing of the other's shown under its name)
  const shown = read?.of === key ? read : null
  return (
    <>
      <div className="view-where">
        <p className="mono" title={diff.path}>
          <b>{diff.path}</b>
          <span className="muted">
            {' '}
            ·{' '}
            {[SIDE_WORDS[diff.side], branch, diff.by && `${titleOf(diff.by.agent)} · ${when(diff.by.at)}`]
              .filter(Boolean)
              .join(' · ')}
          </span>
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
      {/* (Selected code here can be asked about, by its path and lines: slice 80.) */}
      <div className="changes-body" data-ask={diff.path}>
        {shown &&
          ('failed' in shown ? (
            <p className="view-empty muted">{shown.failed}</p>
          ) : (
            <DiffView diff={shown.diff} path={diff.path} />
          ))}
      </div>
    </>
  )
}
