import { CaretRight, GitBranch } from '@phosphor-icons/react'
import { type ReactNode, memo, useCallback, useEffect, useMemo, useState } from 'react'
import type { FileChange, GitChange } from '../api/types'
import { ChangeActions, type ChangeAction } from '../changes/ChangeActions'
import { glanceAt } from '../changes/pieces'
import type { DiffLine } from '../changes/parseDiff'
import { useColours } from '../changes/useColours'
import { showPage } from '../git/scm'
import { useApp } from '../state/store'
import { GIT_SAYS, didOf } from './changeGroups'
import { Note } from './Drawn'
import { Line, differing, manyLines } from './Lines'
import { ahead, useDiff } from './reading'
import { clock } from './views'

/** The files open at first. */
const OPEN_AT_FIRST = 8

/** How many lines were added, and removed. */
type Count = readonly [number, number]

/** A file that changed: as this chat's agents have it on record, as git has it, or both. */
export interface Changed {
  key: string
  path: string
  change: FileChange | undefined
  inGit: GitChange['status'] | undefined
  who: string | null
}

interface Props {
  projectId: string
  branch: string | null
  files: Changed[]
  /** What git said last: null, the project shows none; undefined, not asked yet. */
  git: GitChange[] | null | undefined
  /** Git could not be read: asks it again. */
  onAgain: (() => void) | null
  stamp: string
  /** The project's README, and whether anything is in the folder at all; null: not known yet. */
  readme: string | null
  empty: boolean
  /** The files the user folded or opened, by their key. */
  folds: Record<string, boolean>
  onFolds(folds: Record<string, boolean>): void
  onDecide(changeId: string, action: ChangeAction): Promise<void>
}

/** Beside the list of files: all that changed, one file under another; with nothing changed, the project's README. */
export function WhatChanged(props: Props) {
  const { branch, git, folds, onFolds, projectId, stamp, onDecide, onAgain } = props
  const [counts, setCounts] = useState<Record<string, Count>>({})
  const onCount = useCallback((key: string, count: Count) => setCounts(was => ({ ...was, [key]: count })), [])
  const beyond = git && !branch ? props.files.filter(notListed) : []
  const files = props.files.filter(one => !beyond.includes(one))
  const openAt = (n: number) => folds[files[n].key] ?? n < OPEN_AT_FIRST
  if (git === undefined) return null
  const row = (one: Changed, open: boolean) => (
    <FileChanged
      key={one.key}
      file={one}
      projectId={projectId}
      branch={branch}
      stamp={stamp}
      open={open}
      onFold={open => onFolds({ ...folds, [one.key]: open })}
      onCount={onCount}
      onDecide={onDecide}
    />
  )
  return (
    <div className="what">
      <Head
        of={props}
        count={files.length}
        beyond={beyond.length > 0}
        anyOpen={files.some((_, n) => openAt(n))}
        onAll={open => onFolds({ ...folds, ...Object.fromEntries(files.map(one => [one.key, open])) })}
      />
      <p className="muted what-said">
        {onAgain && 'Git did not answer. '}
        {files.length ? summary(files, counts, git, branch) : !onAgain && whyNothing(props, beyond.length > 0)}
      </p>
      {files.map((one, n) => row(one, openAt(n)))}
      {beyond.length > 0 && <Beyond>{beyond.map(one => row(one, folds[one.key] ?? false))}</Beyond>}
      {files.length === 0 && !branch && props.readme && <Readme projectId={projectId} path={props.readme} />}
    </div>
  )
}

/** An agent's change git does not list. (It may be long committed: under the rest, folded, not told as changed since.) */
const notListed = ({ inGit, change }: Changed) => !inGit && change?.status !== 'proposed'

const Beyond = ({ children }: { children: ReactNode }) => (
  <>
    <div className="what-head">
      <h2>Changed by this chat’s agents, not listed by git</h2>
    </div>
    <p className="muted what-said">Committed since, ignored by git, or outside the project.</p>
    {children}
  </>
)

function headingOf(count: number, branch: string | null, failed: boolean): string {
  if (count === 0) return failed ? 'What changed could not be read' : 'Nothing changed'
  return branch ? `What ${branch.replace(/^refs\/(heads|remotes)\//, '')} changed` : 'What changed'
}

/** What is shown, and what can be done with all of it. */
const Head = ({
  of: { branch, git, onAgain },
  count,
  beyond,
  anyOpen,
  onAll,
}: {
  of: Props
  count: number
  beyond: boolean
  anyOpen: boolean
  onAll(open: boolean): void
}) => (
  <div className="what-head">
    <h2>{count === 0 && beyond ? 'Git lists no changes' : headingOf(count, branch, onAgain !== null)}</h2>
    {onAgain && (
      <button type="button" className="btn btn-small" onClick={onAgain}>
        Try again
      </button>
    )}
    {count > 0 && (
      <button type="button" className="btn btn-small" onClick={() => onAll(!anyOpen)}>
        {anyOpen ? 'Fold all' : 'Open all'}
      </button>
    )}
    {git && !branch && (
      <button type="button" className="btn btn-small" onClick={() => showPage('branches')}>
        <GitBranch size={14} aria-hidden />
        Look at another branch
      </button>
    )}
  </div>
)

/** "7 files, 20 lines added, 5 removed, since the last commit": the lines once every file is read. */
function summary(files: Changed[], counts: Record<string, Count>, git: Props['git'], branch: string | null): string {
  const known = files.map(one => counts[one.key]).filter(one => one !== undefined)
  const sum = (of: 0 | 1) => known.reduce((all, one) => all + one[of], 0)
  const since = git ? 'since the last commit' : 'by this chat’s agents. Your own edits are not listed'
  return [
    files.length === 1 ? '1 file' : `${files.length} files`,
    known.length === files.length && `${manyLines(sum(0))} added, ${sum(1)} removed`,
    branch ? 'since it left your branch' : since,
  ]
    .filter(Boolean)
    .join(', ')
}

function whyNothing({ branch, git, empty }: Props, beyond: boolean): string {
  if (beyond) return 'What git keeps is as the last commit has it.'
  if (branch) return 'It has nothing your branch does not. Pick a file on the left to read it.'
  if (empty)
    return 'This folder is empty. Say in the chat what you want to make: its files show here as they are written.'
  return git ? 'The folder is as the last commit has it.' : 'No agent of this chat changed anything here.'
}

const Readme = ({ projectId, path }: { projectId: string; path: string }) => (
  <section className="what-file" aria-label={path}>
    <header>
      <button
        type="button"
        className="what-name"
        title="Open it in a tab"
        onClick={() => useApp.getState().openFiles(path)}
      >
        <b>{path}</b>
      </button>
    </header>
    <Note src={`/api/projects/${projectId}/raw/${encodeURIComponent(path)}`} />
  </section>
)

interface FileProps {
  file: Changed
  projectId: string
  branch: string | null
  stamp: string
  open: boolean
  onFold(open: boolean): void
  onCount(key: string, count: Count): void
  onDecide: Props['onDecide']
}

/** One file's changes, to read in passing. */
function FileChanged({ file, projectId, branch, stamp, open, onFold, onCount, onDecide }: FileProps) {
  const { key, path, change, inGit } = file
  const [near, box] = useNear()
  // (asked once it is open and in view: of two hundred opened at once, those looked at alone)
  const [at, setAt] = useState<string | null>(null)
  if (open && near && at !== stamp) setAt(stamp)
  const diff = useDiff({ projectId, path, branch, change, inGit, stamp: at ?? '' }, at !== null)
  const count = useMemo(() => (diff.lines ? counted(diff.lines) : null), [diff.lines])
  useEffect(() => {
    if (count) onCount(key, count)
  }, [key, count, onCount])
  return (
    <section ref={box} className={`what-file${change?.status === 'proposed' ? ' what-waits' : ''}`} aria-label={path}>
      <header>
        <button
          type="button"
          className="icon-btn what-fold"
          aria-expanded={open}
          aria-label={`${open ? 'Fold' : 'Show'} ${path}`}
          onClick={() => onFold(!open)}
        >
          <CaretRight size={14} />
        </button>
        <Said file={file} branch={branch} count={count} onDecide={onDecide} />
      </header>
      {open && <Glance path={path} lines={diff.lines} failed={change ? undefined : diff.failed} />}
    </section>
  )
}

/** Its name, which opens it; what became of it, by whom - and what there is to decide. */
function Said({
  file: { path, change, inGit, who },
  branch,
  count,
  onDecide,
}: Pick<FileProps, 'file' | 'branch' | 'onDecide'> & { count: Count | null }) {
  const waits = change?.status === 'proposed'
  const recorded = change && didOf(change, inGit)
  const did = inGit !== undefined && !ahead(change) ? GIT_SAYS[inGit] : recorded
  return (
    <>
      <button
        type="button"
        className="what-name"
        title="Open it in a tab"
        onClick={() => useApp.getState().openFiles(path)}
      >
        <b>{path}</b>
        {!branch && <small>{change ? `${who}, ${clock(change.created_at)}` : 'Not by an agent'}</small>}
      </button>
      <small className={waits ? 'what-word-waits' : 'muted'}>
        {[waits ? 'waits for you' : did, count && `+${count[0]} −${count[1]}`].filter(Boolean).join(', ')}
      </small>
      {waits && <ChangeActions change={change} onDecide={action => onDecide(change.id, action)} />}
    </>
  )
}

/** What changed in it with two lines round each place; a number opens the file at that line. */
const Glance = memo(function Glance({
  path,
  lines,
  failed,
}: {
  path: string
  lines: DiffLine[] | null
  failed: string | undefined
}) {
  const { shown, left } = useMemo(() => glanceAt(lines ?? []), [lines])
  const only = useMemo(() => shown.filter(one => one !== null), [shown])
  const { html } = useColours(only, path)
  const differs = useMemo(() => differing(only), [only])
  if (failed) return <p className="what-note muted">{failed}</p>
  // (as high as a few lines: what is under it is not in view before it is read)
  if (!lines) return <div className="what-reading" aria-busy />
  if (!only.length) return <p className="what-note muted">No textual difference.</p>
  let at = 0
  return (
    <>
      <div className="what-lines diff mono" tabIndex={0} role="group" aria-label={`Changes in ${path}`}>
        {shown.map((line, n) => {
          if (line === null) return <div key={n} className="what-gap" aria-hidden />
          const i = at++
          return (
            <Line
              key={n}
              as="line"
              no={line.newNo ?? line.oldNo}
              now={line.newNo}
              kind={line.kind}
              text={line.text}
              html={html?.[i] ?? null}
              from={differs[i]?.[0]}
              to={differs[i]?.[1]}
              path={path}
            />
          )
        })}
      </div>
      {left > 0 && (
        <p className="what-note muted">
          {left === 1 ? '1 more line' : `${left} more lines`}.{' '}
          <button type="button" className="link-btn" onClick={() => useApp.getState().openFiles(path)}>
            Open it to read on
          </button>
        </p>
      )}
    </>
  )
})

const counted = (lines: DiffLine[]): Count => [
  lines.filter(line => line.kind === 'add').length,
  lines.filter(line => line.kind === 'del').length,
]

/** Whether a box is in view; it is where the browser cannot tell. */
function useNear() {
  const [near, setNear] = useState(typeof IntersectionObserver === 'undefined')
  const [el, box] = useState<HTMLElement | null>(null)
  useEffect(() => {
    if (!el || typeof IntersectionObserver === 'undefined') return
    const watch = new IntersectionObserver(seen => setNear(seen.at(-1)!.isIntersecting))
    watch.observe(el)
    return () => watch.disconnect()
  }, [el])
  return [near, box] as const
}
