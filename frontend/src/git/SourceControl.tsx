import { GitBranch } from '@phosphor-icons/react'
import { useEffect, useRef } from 'react'
import { useConfirm } from '../shell/Confirm'
import { useDraft } from './commit'
import { FullPage } from './FullPage'
import { guardPresses } from './guard'
import { changesOf, useActions, useGitState, useRemotes, useStashes, type Repo } from './repo'
import { leavePage, showPage, useGit, useScm } from './scm'
import { SmallWindow } from './SmallWindow'

/**
 * Source control: the project's own repository, in two places that are never open at once. The small window beside the
 * canvas, for the usual - what changed, tick, say, commit, send; and the full page over the canvas, for everything
 * git does here. Both are drawn from one read and one draft: the ticks, the message and the chosen file are the same.
 * Your presses, on your repository: nothing here is an agent's doing, and only Pull, Push and a look at the remote
 * reach one. Read again as it opens, after each press, at a turn's end and as you come back to KOLONİ.
 * On another page the small window is kept, not shown (`hidden`).
 */
export function SourceControl({ projectId, hidden = false }: { projectId: string; hidden?: boolean }) {
  const open = useScm(s => s.open || s.page !== null)
  const place = useRef<HTMLDivElement>(null)
  useEffect(() => (place.current ? guardPresses(place.current) : undefined), [open])
  if (!open) return null
  return (
    <div ref={place} className="scm-place" hidden={hidden}>
      <Places key={projectId} projectId={projectId} />
    </div>
  )
}

/** "Changes 4", with the branch before it, at the right end of the canvas's row: it opens and closes the small window. */
export function ScmButton({ projectId }: { projectId: string }) {
  const open = useScm(s => s.open)
  // (the page's one read of git, of this project: no request of the button's own)
  const git = useGit(projectId)
  const changed = git?.changed ?? 0
  return (
    <>
      {git?.branch && (
        <span className="canvas-branch" title={`The project is on branch ${git.branch}`}>
          {git.branch}
        </span>
      )}
      <button
        type="button"
        className="btn btn-small scm-button"
        aria-pressed={open}
        aria-label={`Changes: Source Control${changed > 0 ? `, ${changed} changed` : ''}`}
        title="Source control: what changed, commit, pull and push"
        onClick={() => useScm.getState().setOpen(!open)}
      >
        <GitBranch size={13} aria-hidden />
        Changes
        {changed > 0 && (
          <span className="scm-count" aria-hidden>
            {changed}
          </span>
        )}
      </button>
    </>
  )
}

/** The one read, the one draft and the one question of both places, and whichever of them is open. */
function Places({ projectId }: { projectId: string }) {
  const page = useScm(s => s.page)
  const { read, stamp, reload } = useGitState(projectId)
  const confirm = useConfirm()
  const actions = useActions(projectId, reload, confirm.ask)
  const git = read && 'git' in read ? read.git : undefined
  const draft = useDraft(projectId, git, actions)
  const stashes = useStashes(projectId, !!git && git.stashes !== 0, stamp)
  const remotes = useRemotes(projectId, git)
  const repo: Repo | null = git
    ? {
        projectId,
        git,
        stamp,
        actions,
        changes: changesOf(git, actions, confirm.ask),
        draft,
        stashes,
        remotes,
        ask: confirm.ask,
        reload,
      }
    : null
  const both = { projectId, read, repo, reload, asking: confirm.shown() }
  return page ? <FullPage {...both} area={page} onArea={showPage} onBack={leavePage} /> : <SmallWindow {...both} />
}
