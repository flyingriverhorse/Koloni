import { ArrowCounterClockwise } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { GitCommitRow } from '../api/types'
import { Act } from './Act'
import { sentWhy } from './commit'
import { focusSoon } from './commands'
import { CommitFiles } from './Diff'
import { lanesOf, refKind, type Lanes } from './lanes'
import type { Repo } from './repo'
import { showPage, useScm } from './scm'
import { busyWhy, home, many, notSent } from './words'

/** How many commits are read. */
const HISTORY = 30
/** The most lanes drawn (theme/scm.css colours them, by lane). */
const LANES = 3
/** Between two lanes, the first one's middle, a commit's row and a day's over it: theme/scm.css has the same heights. */
const [STEP, PAD, ROW, DAY] = [22, 16, 48, 32]

/** A lane's x; any past the last drawn is one column beyond it. */
const x = (lane: number) => PAD + Math.min(lane, LANES) * STEP
const tone = (lane: number) => `scm-lane-${Math.min(lane, LANES - 1)}`
/** Whether lanes are drawn: a line from or into one past the last would look joined to another - none is drawn. */
const drawn = (...lanes: number[]) => lanes.every(lane => lane < LANES)
/** From (x1, y1) down to (x2, y2): straight, or bending from one lane into another. */
const line = (x1: number, y1: number, x2: number, y2: number) =>
  x1 === x2 ? `M${x1} ${y1}V${y2}` : `M${x1} ${y1}C${x1} ${(y1 + y2) / 2} ${x2} ${(y1 + y2) / 2} ${x2} ${y2}`

/**
 * One row's drawing, from the top of the day over it, where it has one (`above`): decoration only - the row's text says
 * everything. A commit not sent yet is hollow; one in a lane past the last drawn stands in the column beyond, with no line.
 */
function Lines({ row, wide, above, hollow }: { row: Lanes; wide: number; above: number; hollow: boolean }) {
  const [middle, end] = [above + ROW / 2, above + ROW]
  const at = x(row.at)
  return (
    <svg aria-hidden className="scm-graph" width={x(wide) + PAD} height={end}>
      {row.by
        .filter(i => drawn(i))
        .map(i => (
          <path key={`by${i}`} className={tone(i)} d={line(x(i), 0, x(i), end)} />
        ))}
      {row.up
        .filter(i => drawn(i, row.at))
        .map(i => (
          <path key={`up${i}`} className={tone(i)} d={line(x(i), 0, at, middle)} />
        ))}
      {row.down
        .filter(lanes => drawn(...lanes))
        .map(([from, to]) => (
          <path key={`down${to}`} className={tone(to)} d={line(x(from), middle, x(to), end)} />
        ))}
      <path
        className={`scm-node ${tone(row.at)}${hollow || !drawn(row.at) ? ' scm-hollow' : ''}`}
        d={`M${at} ${middle - 9}L${at + 8} ${middle - 4.5}V${middle + 4.5}L${at} ${middle + 9}L${at - 8} ${middle + 4.5}V${middle - 4.5}Z`}
      />
    </svg>
  )
}

const clock = (at: number) => new Date(at * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })

/** The day of a commit, in words. */
export function dayOf(at: number, now = new Date()): string {
  const day = new Date(at * 1000)
  const before = new Date(now)
  before.setDate(now.getDate() - 1)
  if (day.toDateString() === now.toDateString()) return 'Today'
  if (day.toDateString() === before.toDateString()) return 'Yesterday'
  const year = day.getFullYear() === now.getFullYear() ? undefined : 'numeric'
  return day.toLocaleDateString([], { day: 'numeric', month: 'long', year })
}

/**
 * History: the branch's last commits by day, newest first, drawn in lanes - each its subject, its author and when,
 * whether it is sent, and the branches and tags that point at it -, and the chosen one's files with their lines. Read
 * only; what a commit says of itself is its author's words, shown as text.
 */
export function HistoryArea({ repo }: { repo: Repo }) {
  const { git, projectId, stamp } = repo
  const [read, setRead] = useState<GitCommitRow[] | { failed: string } | null>(null)
  const wanted = useScm(s => s.commit)
  useEffect(() => {
    let gone = false
    api.get<GitCommitRow[] | null>(`/projects/${projectId}/git/log?most=${HISTORY}`).then(
      // (none: the look ran out, or git failed - not "No commit yet")
      found => !gone && setRead(found ?? { failed: 'git did not answer: there is nothing to show here.' }),
      error => !gone && setRead({ failed: errorText(error) }),
    )
    return () => {
      gone = true
    }
  }, [projectId, stamp])
  if (!read) return <div className="scm-card scm-note">Reading the history…</div>
  if ('failed' in read) return <div className="scm-card scm-note">{read.failed}</div>
  if (read.length === 0)
    return (
      <div className="scm-card scm-empty">
        <b>No commit yet</b>
        <p>The first one shows here once it is made.</p>
      </div>
    )
  const chosen = read.find(one => one.sha === wanted) ?? read[0]
  return (
    <div className="scm-two scm-wide-left">
      <section className="scm-card" aria-label="The last commits">
        {!!git.behind && (
          <p className="scm-told">
            {many(git.behind, 'commit')} on {home(git)} {git.behind === 1 ? 'is' : 'are'} not here yet.
          </p>
        )}
        <Commits commits={read} repo={repo} chosen={chosen.sha} />
        {read.length === HISTORY && <p className="scm-note">The last {HISTORY} are shown.</p>}
      </section>
      <CommitCard key={chosen.sha} repo={repo} one={chosen} last={chosen === read[0]} />
    </div>
  )
}

const KIND_WORDS = { tag: 'tag', remote: 'remote branch', local: 'branch' }

/** A branch or tag that points at a commit: a chip by its kind, the one you are on filled - the kind in words for a screen reader. */
function Ref({ name, kind, here }: { name: string; kind: keyof typeof KIND_WORDS; here: boolean }) {
  return (
    <span className={`scm-ref scm-ref-${kind}${here ? ' scm-ref-here' : ''}`} title={name}>
      <span className="visually-hidden">{here ? 'the branch you are on ' : `${KIND_WORDS[kind]} `}</span>
      {name}
    </span>
  )
}

function Commits({ commits, repo, chosen }: { commits: GitCommitRow[]; repo: Repo; chosen: string }) {
  const { git, remotes } = repo
  const rows = lanesOf(commits)
  const waits = notSent(commits, git)
  const wide = Math.max(0, ...rows.flatMap(row => [row.at, ...row.by, ...row.down.map(([, to]) => to)]))
  const days = commits.map(one => (one.at === null ? null : dayOf(one.at)))
  return (
    <ol className="scm-commits" style={{ ['--gx' as string]: `${x(wide) + PAD}px` }}>
      {commits.map((one, n) => {
        const day = days[n] !== days[n - 1] ? days[n] : null
        const unsent = !!waits?.has(one.sha)
        return (
          <li key={one.sha}>
            <Lines row={rows[n]} wide={wide} above={day ? DAY : 0} hollow={unsent} />
            {day && <h3>{day}</h3>}
            <button
              type="button"
              aria-current={one.sha === chosen || undefined}
              title={one.sha.slice(0, 7)}
              onClick={() => useScm.setState({ commit: one.sha })}
            >
              <span>
                <b>{one.subject || 'no message'}</b>
                <small>
                  {[one.author, one.at !== null && clock(one.at), unsent && 'not sent yet'].filter(Boolean).join(', ')}
                </small>
              </span>
              <span className="scm-refs">
                {one.refs.includes('HEAD') && !git.branch && <Ref name="you are here" kind="local" here />}
                {one.refs
                  .filter(ref => ref !== 'HEAD')
                  .map(ref => (
                    <Ref
                      key={ref}
                      name={ref.replace(/^tag: /, '')}
                      kind={refKind(ref, remotes)}
                      here={ref === git.branch}
                    />
                  ))}
              </span>
            </button>
          </li>
        )
      })}
    </ol>
  )
}

/** The chosen commit: what it says, and what it changed. The last one, while it is on no remote, can be undone or changed. */
function CommitCard({ repo, one, last }: { repo: Repo; one: GitCommitRow; last: boolean }) {
  const { git, actions, draft, projectId } = repo
  const who = [one.author, one.at !== null && `${dayOf(one.at).toLowerCase()} ${clock(one.at)}`].filter(Boolean)
  return (
    <section className="scm-card" aria-label="The chosen commit">
      <h2>{one.subject || 'no message'}</h2>
      <p className="scm-note">
        {who.join(', ')} · <span className="mono">{one.sha.slice(0, 7)}</span>
      </p>
      {last && !sentWhy(git) && (
        <div className="scm-buttons">
          <UndoCommit repo={repo} />
          <Act
            working={actions.working}
            title="git commit --amend"
            onClick={() => {
              draft.put({ amend: true })
              showPage('changes')
              focusSoon('.scm-message textarea')
            }}
          >
            Change its message
          </Act>
        </div>
      )}
      <CommitFiles projectId={projectId} sha={one.sha} />
    </section>
  )
}

/** The last commit taken back: its changes stay in the folder, ticked. */
export function UndoCommit({ repo: { git, actions } }: { repo: Repo }) {
  return (
    <Act
      why={sentWhy(git) ?? busyWhy(git)}
      working={actions.working}
      title="git reset --soft: its changes stay in your folder, ticked"
      onClick={actions.undoCommit}
    >
      <ArrowCounterClockwise size={14} aria-hidden />
      Undo this commit
    </Act>
  )
}
