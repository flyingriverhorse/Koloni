import { useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { Project } from '../api/types'
import { useApp } from '../state/store'

/**
 * A folder made a git repository with its first commit (0.2.0): whether that is offered here, or why not, what KOLONİ
 * said when it did it, and `make` - for the Project page's Tests and git, and Source control where there is no git.
 */
export function useGitStart(project: Project) {
  const [said, setSaid] = useState(project.git_start ?? null)
  // (null: not answered yet)
  const [offered, setOffered] = useState<boolean | null>(null)
  // Why no first commit is made here, where one is not (something staged, a place KOLONİ does not open).
  const [whyNot, setWhyNot] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // (Asked again after each click: a first commit that failed is offered once more.)
  const [asked, setAsked] = useState(0)
  const at = `/projects/${project.id}/git-start`
  useEffect(() => {
    let gone = false
    api.get<{ offered: boolean; why_not: string | null }>(at).then(
      read => {
        if (gone) return
        setOffered(read.offered === true)
        setWhyNot(read.why_not ?? null)
      },
      () => !gone && setOffered(false),
    )
    return () => {
      gone = true
    }
  }, [at, asked])
  async function make(done?: () => void) {
    setBusy(true)
    setError(null)
    try {
      const made = await api.post<Project>(at)
      setSaid(made.git_start ?? null)
      setAsked(n => n + 1)
      // (Opened again later, the page reads the project from the store: it says this too.)
      useApp.setState(s => ({ projects: s.projects.map(p => (p.id === made.id ? made : p)) }))
      done?.()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return { said, offered, whyNot, busy, error, make }
}
