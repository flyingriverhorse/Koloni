import { useEffect, useState } from 'react'
import { api, errorText, keyHeader } from '../api/client'
import type { ProjectFile } from '../api/types'
import { DiffView } from '../changes/DiffView'
import { LONGEST_COLOURED, MOST_COLOURED, colourLines, languageOf } from '../changes/highlight'
import { FileButtons } from './FileButtons'
import { onBranch } from './views'

/** A file's diff against the project's git HEAD (K-degisenler), read whole: its folds open on a click. Why not, in a line. */
export function GitDiff({
  projectId,
  path,
  branch,
  stamp,
  split,
}: {
  projectId: string
  path: string
  branch: string | null
  stamp: string
  split: boolean
}) {
  const [read, setRead] = useState<{ diff: string } | { failed: string } | null>(null)
  useEffect(() => {
    let gone = false
    api
      .get<{ diff: string }>(`/projects/${projectId}/changes/diff?path=${encodeURIComponent(path)}${onBranch(branch)}`)
      .then(
        found => !gone && setRead(found),
        error => !gone && setRead({ failed: errorText(error) }),
      )
    return () => {
      gone = true
    }
  }, [projectId, path, branch, stamp])
  if (read === null) return null
  if ('failed' in read) return <p className="view-empty muted">{read.failed}</p>
  return <DiffView diff={read.diff} path={path} split={split} />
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
 * A file of the project as read-only code: numbered, coloured as its name says (42a's colours). `copy`: an agent's output's
 * own address - where the project has no such file yet (it is only in the agent's working copy), it is read there.
 */
export function Code({
  projectId,
  path,
  branch,
  copy,
}: {
  projectId: string
  path: string
  branch: string | null
  copy: string | null
}) {
  const [read, setRead] = useState<ProjectFile | 'failed' | null>(null)
  useEffect(() => {
    let gone = false
    api
      .get<ProjectFile>(`/projects/${projectId}/file?path=${encodeURIComponent(path)}${onBranch(branch)}`)
      .catch(err => (copy ? readView(copy) : Promise.reject(err)))
      .then(
        file => !gone && setRead(file),
        () => !gone && setRead('failed'),
      )
    return () => {
      gone = true
    }
  }, [projectId, path, branch, copy])
  if (read === null) return null
  // (a file outside the project is not read here: only a change to it is shown)
  if (read === 'failed') return <p className="view-empty muted">It could not be read.</p>
  // (a .pptx, a picture: what can be done with it instead - from the project's own files, not a branch's)
  if (read.binary)
    return (
      <div className="view-empty muted">
        <p>Not text: there is no code to show.</p>
        {!branch && <FileButtons projectId={projectId} path={path} labelled />}
      </div>
    )
  if (read.too_large || read.text === null) return <p className="view-empty muted">Too large to show: over 256 KB.</p>
  const lines = read.text.replace(/\n$/, '').split('\n')
  const language = lines.length <= MOST_COLOURED ? languageOf(path) : null
  // As one text, so a string over several lines is one (a line too long to colour stands in it empty).
  const coloured = language
    ? colourLines(lines.map(line => (line.length > LONGEST_COLOURED ? '' : line)).join('\n'), language)
    : null
  return (
    <div className="diff mono">
      {lines.map((line, n) => (
        <div key={n} className="diff-line diff-ctx">
          <span className="diff-no">{n + 1}</span>
          {/* (highlight.js's own output, which escapes the text: the only HTML set here) */}
          {coloured && line.length <= LONGEST_COLOURED ? (
            <span className="diff-text" dangerouslySetInnerHTML={{ __html: coloured[n] }} />
          ) : (
            <span className="diff-text">{line}</span>
          )}
        </div>
      ))}
    </div>
  )
}
