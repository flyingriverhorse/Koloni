import { useEffect, useMemo, useState } from 'react'
import { api, errorText, keyHeader } from '../api/client'
import type { FileChange, GitChange, ProjectFile } from '../api/types'
import { type DiffLine, parseDiff } from '../changes/parseDiff'
import { marked } from '../changes/pieces'
import { onBranch } from './views'

/** What an address answers, asked again with `stamp` - the last answer kept meanwhile; null: nothing to ask. */
export function useAsked<T>(url: string | null, stamp = ''): { read?: T; failed?: string } {
  const [got, setGot] = useState<{ of: string; read?: T; failed?: string } | null>(null)
  useEffect(() => {
    if (url === null) return
    let gone = false
    api.get<T>(url).then(
      read => !gone && setGot({ of: url, read }),
      error => !gone && setGot({ of: url, failed: errorText(error) }),
    )
    return () => {
      gone = true
    }
  }, [url, stamp])
  return got?.of === url ? got : {}
}

/** A change whose text is not what is on disk: it was proposed, approved or written in a copy. */
export const ahead = (change: FileChange | undefined) =>
  change !== undefined && ['proposed', 'approved', 'in_copy'].includes(change.status)

interface Of {
  projectId: string
  path: string
  /** K-dallar: a branch looked at. */
  branch: string | null
  /** This chat's change to it, and what git says of it. */
  change: FileChange | undefined
  inGit: GitChange['status'] | undefined
  /** When git was last asked: read again with it. */
  stamp: string
}

/**
 * What changed in a file, whole where the server has it so. Against git's last commit, where git says it changed; a
 * change that is not on disk yet, or git says nothing of, is what KOLONİ has on record of it. Asked while `on`.
 */
export function useDiff({ projectId, path, branch, change, inGit, stamp }: Of, on = true) {
  const git = inGit !== undefined && !ahead(change)
  const from = git
    ? `/projects/${projectId}/changes/diff?path=${encodeURIComponent(path)}${onBranch(branch)}`
    : change
      ? `/file-changes/${change.id}/diff`
      : null
  const asked = useAsked<{ diff: string }>(on ? from : null, stamp)
  // (on record it comes with a few lines round each change; whole once it is read, if it is not too large)
  const diff = asked.read?.diff ?? (git ? undefined : change?.diff)
  const lines = useMemo(() => (diff === undefined ? null : parseDiff(diff)), [diff])
  // (`entire`: read from the server - of what is on record, that is all of the file)
  return { lines, git, failed: asked.failed, entire: asked.read !== undefined }
}

/** An agent's output read where its view is served (its working copy while the file is only there), as the project's read is. */
async function readView(src: string): Promise<ProjectFile> {
  // (With the page's key: a document is served on its keyless door only with it - `api.deps.keyed_if_read_by_the_app`.)
  const answer = await fetch(src, { headers: keyHeader() })
  if (answer.status === 413) return { text: null, size: 0, binary: false, too_large: true }
  if (!answer.ok) throw new Error(String(answer.status))
  const bytes = new Uint8Array(await answer.arrayBuffer())
  const tooLarge = bytes.length > 256 * 1024
  let text: string | null = null
  try {
    text = bytes.includes(0) || tooLarge ? null : new TextDecoder('utf-8', { fatal: true }).decode(bytes)
  } catch {
    // (not UTF-8: not text)
  }
  return { text, size: bytes.length, binary: text === null && !tooLarge, too_large: tooLarge }
}

/**
 * A file of the project (or a branch), read while `on`. `copy`: an agent's output's own address - where the project has no
 * such file yet (it is only in the agent's working copy), it is read there.
 */
export function useFile({ projectId, path, branch, stamp }: Of, copy: string | null, on: boolean) {
  const [read, setRead] = useState<ProjectFile | 'failed' | 'gone' | null>(null)
  useEffect(() => {
    if (!on) return
    let gone = false
    api
      .get<ProjectFile>(`/projects/${projectId}/file?path=${encodeURIComponent(path)}${onBranch(branch)}`)
      .catch(err => (copy ? readView(copy) : Promise.reject(err)))
      .then(
        file => !gone && setRead(file),
        err => !gone && setRead(errorText(err) === 'no such file' ? 'gone' : 'failed'),
      )
    return () => {
      gone = true
    }
  }, [projectId, path, branch, stamp, copy, on])
  return read
}

const plain = (text: string[]): DiffLine[] =>
  text.map((line, n) => ({ kind: 'ctx', oldNo: null, newNo: n + 1, text: line }))

/** The whole file with what is new in it marked: `unsure` where what is on record of it is not of the text on disk any more. */
export function wholeFile(text: string, changed: DiffLine[] | null): { lines: DiffLine[]; unsure: boolean } {
  const all = text.replace(/\n$/, '').split('\n')
  const lines = changed && marked(all, changed)
  return { lines: lines ?? plain(all), unsure: changed !== null && lines === null }
}
