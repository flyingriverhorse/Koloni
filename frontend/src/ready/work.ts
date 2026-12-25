import { useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { Work, WorkReport } from '../api/types'
import { count } from '../board/columns'

const seenKey = (projectId: string) => `koloni-work-seen-${projectId}`

/** When this browser last showed the project's work; null: never, its storage is closed to the page, or the moment lies
 *  ahead (the clock was set back). */
function lastLook(projectId: string): string | null {
  try {
    const kept = localStorage.getItem(seenKey(projectId))
    return kept && new Date(kept).getTime() <= Date.now() ? kept : null
  } catch {
    return null
  }
}

function looked(projectId: string) {
  try {
    localStorage.setItem(seenKey(projectId), new Date().toISOString())
  } catch {
    // (then nothing is said of "since you last looked")
  }
}

/**
 * When the user last looked at the project's work, before now; null: not known. A look ends as the page is left, covered
 * or its other tab shown (`shown`), or as the window goes out of sight: that moment is the next look's.
 */
export function useLastLook(projectId: string, shown: boolean): string | null {
  const [last, setLast] = useState(() => lastLook(projectId))
  // (Its tab shown again: since it was left.)
  const [was, setWas] = useState(shown)
  if (was !== shown) {
    setWas(shown)
    if (shown) setLast(lastLook(projectId))
  }
  useEffect(() => {
    if (!shown) return
    // (Closed while out of sight: that look had ended already.)
    const leave = () => document.hidden || looked(projectId)
    const turned = () => (document.hidden ? looked(projectId) : setLast(lastLook(projectId)))
    document.addEventListener('visibilitychange', turned)
    window.addEventListener('pagehide', leave)
    return () => {
      document.removeEventListener('visibilitychange', turned)
      window.removeEventListener('pagehide', leave)
      leave()
    }
  }, [projectId, shown])
  return last
}

/** The project's work, read as the page is shown, every `every` ms while it is, and again when `heard` changes. */
export function useWork(projectId: string, last: string | null, shown: boolean, every: number, heard: string) {
  const [work, setWork] = useState<Work | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [again, setAgain] = useState(0)
  useEffect(() => {
    if (!shown) return
    let live = true
    const read = () =>
      api.get<Work>(`/projects/${projectId}/work${last ? `?since=${encodeURIComponent(last)}` : ''}`).then(
        now => {
          if (!live) return
          setWork(now)
          setError(null)
        },
        err => live && setError(errorText(err)),
      )
    void read()
    const timer = setInterval(() => document.hidden || void read(), every)
    return () => {
      live = false
      clearInterval(timer)
    }
  }, [projectId, last, shown, every, heard, again])
  return { work, error, reread: () => setAgain(n => n + 1) }
}

/** What a finished agent said at its end, read as its row opens; `said` null: not read yet. */
export function useReport(projectId: string, agentId: string) {
  const [read, setRead] = useState<{ said: WorkReport | null; error: string | null }>({ said: null, error: null })
  useEffect(() => {
    let live = true
    api.get<WorkReport>(`/projects/${projectId}/work/${agentId}/report`).then(
      said => live && setRead({ said, error: null }),
      err => live && setRead({ said: null, error: errorText(err) }),
    )
    return () => {
      live = false
    }
  }, [projectId, agentId])
  return read
}

/** What happened since the last look, after "Since you last looked:"; `decided` null: more than is known. */
export function sinceSentence(landed: number, decided: number | null, working: number): string {
  const parts = [
    landed > 0 && `${count(landed, 'piece')} of work went into the project`,
    decided === null
      ? 'decisions were made'
      : decided > 0 && `${count(decided, 'decision')} ${decided === 1 ? 'was' : 'were'} made`,
  ].filter(Boolean)
  if (parts.length === 0) parts.push('nothing new')
  if (working > 0) parts.push(`${count(working, 'agent')} ${working === 1 ? 'is' : 'are'} at work`)
  return `${parts.join(', ')}.`
}
