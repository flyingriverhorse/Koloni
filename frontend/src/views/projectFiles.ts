import { type Dispatch, type SetStateAction, useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import type { FileChange, GitChange, ProjectEntry, ProjectFound } from '../api/types'
import { onBranch } from './views'

interface Of {
  projectId: string
  /** K-dallar: a branch looked at. */
  branch: string | null
  /** The Workspace is shown; nothing is read while it is not. */
  open: boolean
  /** What is read is read again as this changes (`useStamp`). */
  stamp: string
}

/**
 * Read again as changes come and are decided, as the Workspace opens - and as the user comes back to the page (B-338: a
 * file added outside KOLONİ), at most every 2 s. `again`: as the user asks for it.
 */
export function useStamp(open: boolean, changes: FileChange[]): [stamp: string, again: () => void] {
  const [back, setBack] = useState(0)
  useEffect(() => {
    if (!open) return
    let last = Date.now()
    const again = () => {
      if (document.visibilityState !== 'visible' || Date.now() - last < 2000) return
      last = Date.now()
      setBack(n => n + 1)
    }
    window.addEventListener('focus', again)
    document.addEventListener('visibilitychange', again)
    return () => {
      window.removeEventListener('focus', again)
      document.removeEventListener('visibilitychange', again)
    }
  }, [open])
  return [`${open} ${back} ${changes.map(c => c.id + c.status).join(' ')}`, () => setBack(n => n + 1)]
}

/** What git says is changed: null where the project shows no git, or git did not answer (`failed`); `at`: by which stamp. */
export type GitList = { at: string; list: GitChange[] | null; failed?: boolean }

/** `GitList`, asked once a stamp and kept till the new answer comes. The latest question's answer is the one kept. */
export function useGitList({ projectId, branch, open, stamp }: Of): GitList | undefined {
  const [gitList, setGitList] = useState<GitList>()
  const asked = useRef(0)
  useEffect(() => {
    if (!open) return
    const n = ++asked.current
    api
      .get<GitChange[] | null>(`/projects/${projectId}/changes${branch ? `?ref=${encodeURIComponent(branch)}` : ''}`)
      .then(
        found => n === asked.current && setGitList({ at: stamp, list: Array.isArray(found) ? found : null }),
        () => n === asked.current && setGitList({ at: stamp, list: null, failed: true }),
      )
  }, [open, stamp, projectId, branch])
  return gitList
}

/** The folders read so far, by their path in the project ('' the root), and by which stamp; null: not there. */
export type FoldersRead = Record<string, { at: string; list: ProjectEntry[] | null }>

/** Reads each folder of `want` (one a line) one level, once a stamp - what was read stays till its new answer comes. */
export function useFolders(
  { projectId, branch, stamp }: Of,
  want: string,
  setRead: Dispatch<SetStateAction<FoldersRead>>,
) {
  const asking = useRef(new Set<string>())
  useEffect(() => {
    for (const folder of want ? want.split('\n') : []) {
      const ask = `${stamp}\n${folder}`
      if (asking.current.has(ask)) continue
      asking.current.add(ask)
      const done = (list: ProjectEntry[] | null) => {
        asking.current.delete(ask)
        setRead(was => ({ ...was, [folder]: { at: stamp, list } }))
      }
      // (a folder that is not there - one a change will make, or took away - is empty)
      api
        .get<ProjectEntry[]>(`/projects/${projectId}/files?path=${encodeURIComponent(folder)}${onBranch(branch)}`)
        .then(
          list => done(Array.isArray(list) ? list : null),
          () => done(null),
        )
    }
  }, [want, stamp, projectId, branch, setRead])
}

/** The files whose path holds `words`, asked a moment after the last letter: `undefined` while they are looked for. */
export function useFound(projectId: string, words: string): ProjectFound | 'failed' | undefined {
  const [found, setFound] = useState<{ of: string; said: ProjectFound | 'failed' }>()
  useEffect(() => {
    if (!words) return
    let gone = false
    const soon = setTimeout(
      () =>
        api.get<ProjectFound>(`/projects/${projectId}/files/find?name=${encodeURIComponent(words)}`).then(
          said => !gone && setFound({ of: words, said }),
          () => !gone && setFound({ of: words, said: 'failed' }),
        ),
      150,
    )
    return () => {
      gone = true
      clearTimeout(soon)
    }
  }, [projectId, words])
  return found?.of === words ? found.said : undefined
}
