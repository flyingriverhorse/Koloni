import { useEffect, useRef } from 'react'
import { api } from '../api/client'
import type { GitStatus as Git } from '../api/types'
import { BranchPicker } from '../git/BranchPicker'
import { forget, movedKey, take, useGit, useScm } from '../git/scm'
import { useApp } from '../state/store'
import { gitLabel, worktreesOf } from './gitMap'

/** "Branch: main" in the project's panel, which opens the branch picker; nothing for a folder that is no repository. */
export function BranchButton({ projectId }: { projectId: string }) {
  const git = useGit(projectId)
  if (!git) return null
  return (
    <BranchPicker
      projectId={projectId}
      git={git}
      className="btn btn-small git-button"
      title={`${gitLabel(git)} - the project's branch: switch to another, or make one`}
    >
      Branch: {git.branch || 'none'}
      {worktreesOf(git) && ` · ${worktreesOf(git)}`}
    </BranchPicker>
  )
}

/**
 * The one read of the project's git (slice 70), with git only; it draws nothing itself: the Changes button, the picker and
 * the bar's sections on where the work is show what it read (`useScm`). Read again at each turn's end, as a picker or one of
 * those sections opens (and every few seconds while a picker is open, the page in sight), and after a click in the bar.
 */
export function GitStatus({ projectId }: { projectId: string }) {
  // B-186: read again at a turn's end and as what reaches the project moves after it - a take in, an Undo, a commit.
  // shortcut: a change made outside KOLONİ shows once one of these happens or a picker opens; read on focus if missed.
  // (Only what is in the project: a change proposed, or in a copy, has not reached it.)
  const moved = useApp(s => movedKey(s.conv?.conversation.project_id === projectId ? s.conv : null))
  const shown = useApp(s => s.gitAsked)
  const asked = useScm(s => s.asked)
  useEffect(() => {
    let gone = false
    let again: ReturnType<typeof setTimeout> | undefined
    const answered = (seen: Git | null) => {
      if (gone) return
      const scm = useScm.getState()
      // What is open keeps what it shows through a read with no answer (git slower than its 5 s on a big repository,
      // the server not reached): only where nothing was read yet, or nothing of it is open, is there no git.
      // shortcut: a project that stops being a repository while its bar is open shows its last git until it is closed.
      if (seen || !(scm.watching > 0 || scm.open) || scm.gitOf !== projectId) take(projectId, seen)
      // While a picker is open, a few seconds after each answer: a turn's agents move on, and an answer read just
      // before they did would stay (the 70 e2e under load). Not while the page is out of sight: the next look waits.
      // (the next read only once this one is in: a slow one is never cut short by it)
      const look = () => {
        if (document.visibilityState === 'visible') scm.readAgain()
        else again = setTimeout(look, 3000)
      }
      if (scm.watching > 0) again = setTimeout(look, 3000)
    }
    api.get<Git | null>(`/projects/${projectId}/git`).then(
      // (Not what this page knows - a server from before slice 70: no git.)
      seen => answered(seen && Array.isArray(seen.worktrees) ? seen : null),
      () => answered(null),
    )
    return () => {
      gone = true
      clearTimeout(again)
    }
  }, [projectId, moved, asked])
  // "Show git" in the chat: the bar opens, where the work is, with the focus in it (open already, too); git is read
  // again for it.
  const took = useRef(shown)
  useEffect(() => {
    if (shown === took.current) return
    took.current = shown
    useScm.setState({ focusAsked: true })
    useScm.getState().setOpen(true)
    useScm.getState().readAgain()
  }, [shown])
  useEffect(() => forget, [])
  return null
}
