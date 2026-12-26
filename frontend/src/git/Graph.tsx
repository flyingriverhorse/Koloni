import { useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { GitCommitRow } from '../api/types'
import { when } from '../canvas/turns'
import { useApp } from '../state/store'
import { lanesOf, refKind, type Lanes } from './lanes'
import { openDiff, useScm } from './scm'

/** How many commits the Graph reads. */
const HISTORY = 30
/** The most lanes drawn (theme/scm.css colours them, by lane). */
const LANES = 3
const [STEP, PAD, ROW] = [12, 8, 24]

/** A lane's x; any past the last drawn is one column beyond it. */
const x = (lane: number) => PAD + Math.min(lane, LANES) * STEP
const tone = (lane: number) => `scm-lane-${Math.min(lane, LANES - 1)}`
/** Whether lanes are drawn: a line from or into one past the last would look joined to another - none is drawn. */
const drawn = (...lanes: number[]) => lanes.every(lane => lane < LANES)
/** From (x1, y1) down to (x2, y2): straight, or bending from one lane into another. */
const line = (x1: number, y1: number, x2: number, y2: number) =>
  x1 === x2 ? `M${x1} ${y1}V${y2}` : `M${x1} ${y1}C${x1} ${(y1 + y2) / 2} ${x2} ${(y1 + y2) / 2} ${x2} ${y2}`

/**
 * One row's drawing: decoration only - the row's text says everything (`aria-hidden`). A commit in a lane past the
 * last drawn is a hollow dot in the column beyond, with no line.
 */
function Lines({ row, wide }: { row: Lanes; wide: number }) {
  const middle = ROW / 2
  return (
    <svg aria-hidden className="scm-lines" width={x(wide) + PAD} height={ROW}>
      {row.by
        .filter(i => drawn(i))
        .map(i => (
          <path key={`by${i}`} className={tone(i)} d={line(x(i), 0, x(i), ROW)} />
        ))}
      {row.up
        .filter(i => drawn(i, row.at))
        .map(i => (
          <path key={`up${i}`} className={tone(i)} d={line(x(i), 0, x(row.at), middle)} />
        ))}
      {row.down
        .filter(lanes => drawn(...lanes))
        .map(([from, to]) => (
          <path key={`down${to}`} className={tone(to)} d={line(x(from), middle, x(to), ROW)} />
        ))}
      <circle
        className={drawn(row.at) ? tone(row.at) : `${tone(row.at)} scm-beyond`}
        cx={x(row.at)}
        cy={middle}
        r={4.2}
      />
    </svg>
  )
}

/**
 * GRAPH, open as the bar opens (it was History): the branch's last commits, newest first, drawn in lanes - each its
 * subject, its author and the branches and tags that point at it (HEAD is the first row), its short id and when in its
 * title; pressed, what it changed opens in the Workspace. Read only; what a commit says of itself is its author's
 * words, shown as text. ⇣ beside it fetches.
 */
export function Graph({
  projectId,
  stamp,
  remotes,
  working,
  onFetch,
}: {
  projectId: string
  stamp: string
  remotes: string[]
  working: boolean
  onFetch: () => void
}) {
  const [open, setOpen] = useState(true)
  const [read, setRead] = useState<GitCommitRow[] | { failed: string } | null>(null)
  useEffect(() => {
    if (!open) return
    let gone = false
    api.get<GitCommitRow[] | null>(`/projects/${projectId}/git/log?most=${HISTORY}`).then(
      // (none: the look ran out, or git failed - in the bar's own words for a read git did not answer, not "No commit yet.")
      found => !gone && setRead(found ?? { failed: 'git did not answer: there is nothing to show here.' }),
      error => !gone && setRead({ failed: errorText(error) }),
    )
    return () => {
      gone = true
    }
  }, [projectId, open, stamp])
  return (
    <div className="scm-graph">
      <details
        className="scm-more scm-work"
        aria-label="Graph"
        open={open}
        onToggle={event => setOpen(event.currentTarget.open)}
      >
        <summary>
          <span className="kicker">Graph</span>
        </summary>
        {read && 'failed' in read && <p className="muted scm-note">{read.failed}</p>}
        {Array.isArray(read) && read.length === 0 && <p className="muted scm-note">No commit yet.</p>}
        {Array.isArray(read) && read.length > 0 && <Commits commits={read} remotes={remotes} />}
      </details>
      <button
        type="button"
        className="icon-btn scm-graph-fetch"
        aria-label="Fetch"
        title="git fetch: what the remote has - no file of yours moves"
        disabled={working}
        onClick={onFetch}
      >
        <span aria-hidden>⇣</span>
      </button>
    </div>
  )
}

const KIND_WORDS = { tag: 'tag', remote: 'remote branch', local: 'branch' }

/** A branch or tag that points at a commit: a chip coloured by its kind - and its kind in words, for a screen reader. */
function Ref({ ref_, kind }: { ref_: string; kind: keyof typeof KIND_WORDS }) {
  return (
    <span className={`scm-ref scm-ref-${kind}`} title={ref_.replace(/^tag: /, '')}>
      <span className="visually-hidden">{KIND_WORDS[kind]} </span>
      {ref_.replace(/^tag: /, '')}
    </span>
  )
}

function Commits({ commits, remotes }: { commits: GitCommitRow[]; remotes: string[] }) {
  const rows = lanesOf(commits)
  const looking = useApp(s => s.filesOpen && s.filesRef === null)
  const opened = useScm(s => (s.diff?.side === 'commit' ? s.diff.path : null))
  const wide = Math.max(0, ...rows.flatMap(row => [row.at, ...row.by, ...row.down.map(([, to]) => to)]))
  return (
    <ol className="scm-commits" aria-label="The last commits">
      {commits.map((one, n) => {
        const at = one.at !== null ? when(new Date(one.at * 1000).toISOString()) : ''
        return (
          <li key={one.sha} title={[one.sha.slice(0, 7), one.author, at].filter(Boolean).join(' · ')}>
            <Lines row={rows[n]} wide={wide} />
            <span className="visually-hidden">{one.sha.slice(0, 7)} </span>
            <button
              type="button"
              className="scm-subject"
              data-diff={`commit:${one.sha}`}
              aria-current={(looking && opened === one.sha) || undefined}
              onClick={() => openDiff({ path: one.sha, side: 'commit', subject: one.subject, by: null })}
            >
              {one.subject || 'no message'}
            </button>
            <span className="muted scm-by">{one.author}</span>
            {at && <span className="visually-hidden"> · {at}</span>}
            {one.refs
              .filter(ref => ref !== 'HEAD')
              .map(ref => (
                <Ref key={ref} ref_={ref} kind={refKind(ref, remotes)} />
              ))}
          </li>
        )
      })}
    </ol>
  )
}
