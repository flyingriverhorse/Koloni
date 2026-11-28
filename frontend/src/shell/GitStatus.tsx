import { useEffect, useRef } from 'react'
import { api } from '../api/client'
import type { GitStatus as Git } from '../api/types'
import { BranchPicker } from '../git/BranchPicker'
import { forget, movedKey, take, useGit, useScm } from '../git/scm'
import { useApp } from '../state/store'
import { gitLabel } from './gitMap'

/**
 * The project's git in the top bar (slice 70): "⑂ main · 4 changed", and under it, as it opens, the branch picker
 * (0.1.11: as an editor has it - what was Where the work is here is in the Source Control bar, under its file lists).
 * Read with git only; nothing is shown for a folder that is no repository. This is the one read of it: the bar's
 * strip, the picker and the bar's sections on where the work is show what it read (`useScm`). Read again at each
 * turn's end, as a picker or one of those sections opens (and every few seconds while a picker is open, the page in
 * sight), and after a click in the bar.
 */
export function GitStatus({ projectId }: { projectId: string }) {
  // B-186: read again at a turn's end and as what reaches the project moves after it - a take in, an Undo, a commit.
  // shortcut: a change made outside KOLONİ shows once one of these happens or a picker opens; read on focus if missed.
  // (Only what is in the project: a change proposed, or in a copy, has not reached it.)
  const moved = useApp(s => movedKey(s.conv?.conversation.project_id === projectId ? s.conv : null))
  const shown = useApp(s => s.gitAsked)
  const git = useGit(projectId)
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
  if (!git) return null
  const label = gitLabel(git)
  return (
    <BranchPicker
      projectId={projectId}
      git={git}
      className="git-button mono"
      title={`${label} - the project's branch: switch to another, or make one`}
    >
      {label}
    </BranchPicker>
  )
}
