import { ArrowCounterClockwise, ArrowsClockwise, GitBranch, Minus, Plus, X } from '@phosphor-icons/react'
import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { api, errorText } from '../api/client'
import type { GitCommitRow, GitCommitted, GitDiscarded, GitEntry, GitStash, GitState, GitSynced } from '../api/types'
import { when } from '../canvas/turns'
import { useConfirm } from '../shell/Confirm'
import { SECTIONS, gitRows, type Row } from '../shell/gitMap'
import { usePanel } from '../shell/usePanel'
import { useApp } from '../state/store'
import { BranchPicker } from './BranchPicker'
import {
  OPEN_CANVAS,
  SCM_DIFF,
  keepDiff,
  letterOf,
  listed,
  mainOf,
  movedKey,
  names,
  requests,
  unstaged,
  upstreamLine,
  useGit,
  useScm,
  useSwitch,
  whyNot,
  type ScmList,
  type Side,
} from './scm'

/**
 * Source Control (0.1.11): the project's own repository in a bar at the right, as an editor has it - what is staged
 * and what is not, each file's diff (in the Workspace, as an editor opens it beside its bar), stage and unstage, a
 * discard KOLONİ keeps to bring back, your own commit and its undo. Your clicks, on your repository: nothing here is
 * an agent's doing, and nothing leaves the machine. Read again as it opens, after each click, at a turn's end and as
 * you come back to the page.
 * Sync, Publish, Fetch, Pull and Push are your own too, as you would type them: the only things here that reach a remote.
 * Under the file lists, folded: where the work is - the agents' copies, the other branches, what was said (it was
 * the top bar's map). The bar is opened from the strip at the page's right edge, which stands there beside every page
 * of the workspace while the project is a git repository - and the bar only with it.
 * shortcut: tags and the graph are not here yet; they come with their own parts of the bar.
 */
export function SourceControl({ projectId }: { projectId: string }) {
  const open = useScm(s => s.open)
  // (the top bar's read of git, of this project: no request of the strip's own)
  const changed = useGit(projectId)?.changed
  if (changed === undefined) return null
  return (
    <>
      {open && <Bar key={projectId} projectId={projectId} />}
      <nav className="scm-strip" aria-label="Side bars">
        <button
          type="button"
          className="icon-btn"
          aria-pressed={open}
          aria-label={changed > 0 ? `Source Control, ${changed} changed` : 'Source Control'}
          title="Source Control: what changed, stage, commit, discard"
          onClick={() => useScm.getState().setOpen(!open)}
        >
          <GitBranch size={19} />
          {changed > 0 && (
            <span className="tag tag-warn scm-count" aria-hidden>
              {changed}
            </span>
          )}
        </button>
      </nav>
    </>
  )
}

/** Where the bar lies over the page: theme/scm.css's `@media (max-width: 1199px)` line - keep the two in step. */
const OVER_THE_PAGE = '(max-width: 1199px)'

/**
 * Before the bar opens something on the canvas - the inspector, the Workspace: where the bar lies over the page, it
 * closes first, or what it opened would be under it (the inspector lies there too) - the focus on the strip's button,
 * as a panel gives it back to what opened it (`usePanel`), not lost with the button pressed.
 * The inspector and the Workspace are the canvas's: from another page the Canvas is asked for first (`OPEN_CANVAS`).
 */
function makeWay(open: () => void) {
  if (window.matchMedia?.(OVER_THE_PAGE).matches) {
    useScm.getState().setOpen(false)
    document.querySelector<HTMLElement>('.scm-strip button')?.focus()
  }
  window.dispatchEvent(new Event(OPEN_CANVAS))
  open()
}

type Read = { git: GitState | null } | { failed: string } | null

/** git's state for the bar, and `reload`; `stamp` moves with each read asked for (an open diff is read again with it). */
function useGitState(projectId: string) {
  const moved = useApp(s => movedKey(s.conv?.conversation.project_id === projectId ? s.conv : null))
  // (the project went onto another branch - from a picker, or under Other branches: its files are others)
  const switches = useApp(s => s.gitSwitches)
  const [asked, setAsked] = useState(0)
  const [read, setRead] = useState<Read>(null)
  // What the bar shows beside its own read - the strip's count, the branches - is the top bar's read of git: asked
  // for again with each of the bar's own, but for a turn's end (it reads again there itself).
  const reload = () => {
    setAsked(n => n + 1)
    useScm.getState().readAgain()
  }
  // (as the bar opens too: what was read at the last turn's end may have moved)
  useEffect(() => {
    if (useScm.getState().git) useScm.getState().readAgain()
  }, [])
  useEffect(() => {
    let gone = false
    api.get<GitState | null>(`/projects/${projectId}/git/state`).then(
      git => !gone && setRead({ git }),
      error => !gone && setRead({ failed: errorText(error) }),
    )
    return () => {
      gone = true
    }
  }, [projectId, moved, switches, asked])
  // (A file changed outside KOLONİ: read as the user comes back to the page, at most every 2 s - as the Workspace does.)
  useEffect(() => {
    let last = Date.now()
    const again = () => {
      if (document.visibilityState !== 'visible' || Date.now() - last < 2000) return
      last = Date.now()
      setAsked(n => n + 1)
      useScm.getState().readAgain()
    }
    window.addEventListener('focus', again)
    document.addEventListener('visibilitychange', again)
    return () => {
      window.removeEventListener('focus', again)
      document.removeEventListener('visibilitychange', again)
    }
  }, [])
  return { read, stamp: `${moved} ${switches} ${asked}`, reload }
}

type Ask = ReturnType<typeof useConfirm>['ask']
type CommitBody = { message: string; amend: boolean; signoff: boolean; hooks: boolean; anyway?: boolean }

/**
 * What the bar's buttons do. Each is one request from the page; git is read again after it, whatever it answered.
 * What the server will not do unasked comes back as an answer, not an error - a secret left out of a stage, a file a
 * discard could not keep, a commit under an agent's work - and is asked here, then sent again with the yes.
 */
function useActions(projectId: string, reload: () => void, ask: Ask) {
  // (how many requests are on their way: a push sent after a commit or a pull is sent before the first one's end)
  const [working, setWorking] = useState(0)
  const [said, setSaid] = useState<string | null>(null)
  // (what git said of a fetch, a pull or a push that went well)
  const [note, setNote] = useState<string | null>(null)
  const send = <T,>(path: string, body?: unknown, then?: (answer: T) => void) => {
    setWorking(n => n + 1)
    setSaid(null)
    setNote(null)
    api
      .post<T>(`/projects/${projectId}/git/${path}`, body)
      .then(
        answer => then?.(answer),
        error => setSaid(errorText(error)),
      )
      .finally(() => {
        setWorking(n => n - 1)
        reload()
      })
  }
  const stage = (paths: string[], secretsToo = false) =>
    send<{ left_out: string[] }>('stage', { paths, secrets_too: secretsToo }, ({ left_out: left }) => {
      if (left.length === 0) return
      ask(
        `${names(left)} may hold a secret (by its name, or it is a hard link to a file elsewhere). Once committed, a secret stays in the repository's history. Stage anyway?`,
        'Stage anyway',
        () => stage(left, true),
        'Leave out',
      )
    })
  const discard = (paths: string[], forGood = false) =>
    send<GitDiscarded>('discard', { paths, for_good: forGood }, done => {
      if (done.not_kept.length > 0)
        ask(
          `KOLONİ cannot bring ${names(done.not_kept)} back once discarded (too big, a link, a secret, or more at once than it keeps). Discard for good?`,
          'Discard for good',
          () => discard(paths, true),
          'Keep',
        )
      else if (done.stayed.length > 0)
        setSaid(`${names(done.stayed)} stayed as it is: written meanwhile, or held open by another program.`)
    })
  const commit = (body: CommitBody, done: () => void) =>
    send<GitCommitted>('commit', body, answer => {
      if (answer.commit) done()
      else if (answer.busy)
        ask(
          `${answer.busy}. A commit now may take half-done files. Commit anyway?`,
          'Commit anyway',
          () => commit({ ...body, anyway: true }, done),
          'Wait',
        )
    })
  // A push asks once more for a branch that leaves the machine for the first time, and for main.
  // (each yes is sent with the place it was asked about: it opens no other)
  // `after`: once it went well, with what git said - Sync's push after its pull; nothing after a refusal, nor after a
  // "Not now". `earlier`: what git said of the step before (Sync's pull), kept in sight over what this one says.
  const sync = (
    path: 'fetch' | 'pull' | 'push',
    body: Record<string, boolean | string | null | undefined> = {},
    after?: (said: string) => void,
    earlier?: string,
  ) => {
    send<GitSynced>(path, body, answer => {
      const yes = (to: string) => () =>
        sync(path, { ...body, [to]: true, branch: answer.branch, remote: answer.remote, to: answer.to }, after, earlier)
      if (answer.ask === 'publish')
        ask(
          `${answer.branch} is not on ${answer.remote} yet. Publish it there? It leaves this machine.`,
          'Publish',
          yes('publish'),
          'Not now',
        )
      else if (answer.ask === 'elsewhere')
        ask(
          `Push ${answer.branch} to ${answer.to} on ${answer.remote}? A plain git push would not send it there.`,
          'Push there',
          yes('elsewhere'),
          'Not now',
        )
      else if (answer.ask === 'protected')
        ask(`Push straight to ${answer.to} on ${answer.remote}?`, `Push to ${answer.to}`, yes('protected'), 'Not now')
      else {
        const said = [earlier, answer.said || 'Done: git had nothing to say.'].filter(Boolean).join('\n')
        setNote(said)
        after?.(said)
      }
    })
    // (`send` put away what was said: the step before stays in sight while this one is on its way, or asks)
    if (earlier) setNote(earlier)
  }
  return {
    working: working > 0,
    said,
    note,
    sync,
    setSaid,
    stage,
    discard,
    commit,
    unstage: (paths: string[]) => send('unstage', { paths }),
    bringBack: (id: string) => send(`discards/${id}/undo`),
    // Stashes: set aside (the new files too where asked), bring one back, drop one - each by the commit it is.
    stash: (untracked: boolean) => send<GitSynced>('stash', { untracked }, answer => setNote(answer.said || null)),
    stashApply: (sha: string, pop: boolean) =>
      send<GitSynced>('stashes/apply', { sha, pop }, answer => setNote(answer.said || null)),
    stashDrop: (sha: string) => send('stashes/drop', { sha }),
    undoCommit: () => send('commit/undo'),
  }
}

type Actions = ReturnType<typeof useActions>

function Bar({ projectId }: { projectId: string }) {
  const { read, stamp, reload } = useGitState(projectId)
  const confirm = useConfirm()
  const actions = useActions(projectId, reload, confirm.ask)
  // (Show git: the focus to the heading, as a panel takes it as it opens - `usePanel`)
  const heading = useRef<HTMLHeadingElement>(null)
  const focusAsked = useScm(s => s.focusAsked)
  useEffect(() => {
    if (!focusAsked) return
    heading.current?.focus()
    useScm.setState({ focusAsked: false })
  }, [focusAsked])
  const git = read && 'git' in read ? read.git : undefined
  return (
    <aside className="scm" aria-label="Source control">
      <header className="scm-head">
        <h2 ref={heading} tabIndex={-1} className="kicker">
          Source control
        </h2>
        <span className="scm-fill" />
        <button type="button" className="icon-btn" aria-label="Read git again" title="Read git again" onClick={reload}>
          <ArrowsClockwise size={16} />
        </button>
        <button
          type="button"
          className="icon-btn"
          aria-label="Close Source Control"
          title="Close"
          onClick={() => useScm.getState().setOpen(false)}
        >
          <X size={16} />
        </button>
      </header>
      <div className="scm-body">
        {read && 'failed' in read && (
          <div role="alert" className="alert">
            {read.failed}
          </div>
        )}
        {git === null && (
          <p className="muted scm-note">
            This project's folder is not the top folder of a git repository, or git did not answer: there is nothing to
            show here.
          </p>
        )}
        {git && (
          <Repository
            projectId={projectId}
            git={git}
            stamp={stamp}
            actions={actions}
            reload={reload}
            ask={confirm.ask}
            asking={confirm.shown()}
          />
        )}
        {/* (from the top bar's read of git alone: there whatever the bar's own read answered) */}
        <Work projectId={projectId} />
        {git && <History projectId={projectId} stamp={stamp} />}
      </div>
    </aside>
  )
}

function Repository({
  projectId,
  git,
  stamp,
  actions,
  reload,
  ask,
  asking,
}: {
  projectId: string
  git: GitState
  stamp: string
  actions: Actions
  reload: () => void
  ask: Ask
  asking: ReactNode
}) {
  const rest = unstaged(git)
  // (the diff open in the Workspace follows what is true: closed where its file has nothing left on that side)
  useEffect(() => keepDiff(git), [git])
  const discardAll = () =>
    ask(
      `Discard all ${rest.length} changes? KOLONİ keeps what it can, to bring back.`,
      'Discard all',
      () => actions.discard(rest.map(one => one.path)),
      'Keep',
    )
  return (
    <>
      <Branch projectId={projectId} git={git} />
      {/* (what git said of a sync, a fetch, a pull or a push that went well) */}
      {actions.note && (
        <p role="status" className="muted scm-note scm-said">
          {actions.note}
        </p>
      )}
      {git.under_way && <p className="scm-note">{git.under_way} is under way: finish or abort it with git.</p>}
      {git.busy && <p className="muted scm-note">{git.busy}. Nothing is discarded or taken back meanwhile.</p>}
      {!git.identity && <Identity projectId={projectId} onSaid={reload} />}
      <CommitBox git={git} actions={actions} />
      <AskOrchestrator git={git} />
      {actions.said && (
        <div role="alert" className="alert">
          {actions.said}
        </div>
      )}
      {asking}
      <Files
        title="Staged changes"
        list="staged"
        entries={git.staged}
        head={
          <IconAction label="Unstage all" onClick={() => actions.unstage(staged(git.staged))} busy={actions.working}>
            <Minus size={14} />
          </IconAction>
        }
        row={one => (
          <IconAction
            label={`Unstage ${one.path}`}
            onClick={() => actions.unstage(staged([one]))}
            busy={actions.working}
          >
            <Minus size={14} />
          </IconAction>
        )}
      />
      <Files
        title="In conflict"
        list="conflicted"
        entries={git.conflicted}
        row={one => (
          <IconAction
            label={`Mark ${one.path} as resolved`}
            onClick={() => actions.stage([one.path])}
            busy={actions.working}
          >
            <Plus size={14} />
          </IconAction>
        )}
      />
      <Files
        title="Changes"
        list="unstaged"
        entries={rest}
        head={
          <>
            <IconAction label="Discard all changes" onClick={discardAll} busy={actions.working || !!git.busy}>
              <ArrowCounterClockwise size={14} />
            </IconAction>
            <IconAction
              label="Stage all except secrets"
              onClick={() => actions.stage(rest.filter(one => !one.secret).map(one => one.path))}
              busy={actions.working || rest.every(one => one.secret)}
            >
              <Plus size={14} />
            </IconAction>
          </>
        }
        row={one => (
          <>
            <IconAction
              label={`Discard the changes in ${one.path}`}
              onClick={() => actions.discard([one.path])}
              busy={actions.working || !!git.busy}
            >
              <ArrowCounterClockwise size={14} />
            </IconAction>
            <IconAction label={`Stage ${one.path}`} onClick={() => actions.stage([one.path])} busy={actions.working}>
              <Plus size={14} />
            </IconAction>
          </>
        )}
      />
      {git.staged.length + git.conflicted.length + rest.length === 0 && (
        <p className="muted scm-note">Nothing changed: the folder is as the last commit has it.</p>
      )}
      <Discards git={git} actions={actions} />
      <Stashes projectId={projectId} git={git} stamp={stamp} actions={actions} ask={ask} />
    </>
  )
}

/**
 * The branch, which opens the picker (as the top bar's git button does), how far it is from its upstream, and See
 * changes: the Workspace - the project's tree and what this chat changed.
 */
function Branch({ projectId, git }: { projectId: string; git: GitState }) {
  // (the picker's branches are the top bar's read of git; until it answered, the name alone)
  const top = useGit(projectId)
  const name = git.branch ?? 'no branch (detached)'
  return (
    <div className="scm-branch">
      {top ? (
        <BranchPicker
          projectId={projectId}
          git={top}
          className="btn btn-small scm-pick mono"
          title="Switch to another branch, or make one"
        >
          {name}
          <span aria-hidden> ▾</span>
        </BranchPicker>
      ) : (
        <b className="mono">{name}</b>
      )}
      <span className="muted">{upstreamLine(git)}</span>
      <span className="scm-fill" />
      <button type="button" className="btn btn-small" onClick={() => makeWay(() => useApp.getState().openFiles())}>
        See changes
      </button>
    </div>
  )
}

/**
 * Where the work is (slice 70; it was the top bar's map), under the file lists: the open chat's copies, the other
 * branches, and what an agent said that git does not show - each a section folded until asked for, with its count and,
 * folded, a line of what is in it. From the top bar's read of git; nothing here changes but the branch switched to.
 */
function Work({ projectId }: { projectId: string }) {
  const git = useGit(projectId)
  const conv = useApp(s => (s.conv?.conversation.project_id === projectId ? s.conv : null))
  const { switching, refused, switchTo } = useSwitch(projectId)
  if (!git) return null
  const work = gitRows(git, conv)
  return (
    <>
      {SECTIONS.map(([section, title]) => {
        const rows = work.filter(row => row.section === section)
        if (rows.length === 0) return null
        return (
          <WorkSection key={section} title={title} rows={rows}>
            {section === 'branches' && git.switch_blocked && (
              <p className="muted git-note">Can't switch branches now: {git.switch_blocked}.</p>
            )}
            {section === 'branches' && refused && (
              <p role="alert" className="git-note">
                {refused}
              </p>
            )}
            <ul className="git-branches">
              {rows.map(row => (
                <WorkRow
                  key={row.key}
                  row={row}
                  blocked={git.switch_blocked}
                  switching={switching}
                  onSwitch={switchTo}
                />
              ))}
            </ul>
          </WorkSection>
        )
      })}
    </>
  )
}

/** A folded section's line: the branches by name, a copy by its agent and how it stands, the rest in its own words. */
const hint = (row: Row) => row.branch?.name ?? (row.act ? `${row.what} · ${row.state}` : row.what)

/**
 * One section of where the work is. Opened, git is read again: a turn's agents move on. Not every few seconds while it
 * is open - it is read again at a turn's end, after each click in the bar and as you come back to the page.
 */
function WorkSection({ title, rows, children }: { title: string; rows: Row[]; children: ReactNode }) {
  return (
    <details
      className="scm-more scm-work"
      aria-label={title}
      onToggle={event => event.currentTarget.open && useScm.getState().readAgain()}
    >
      <summary>
        <span className="kicker">{title}</span>
        <span className="tag">{rows.length}</span>
        <span className="scm-hint">{rows.map(hint).join(' · ')}</span>
      </summary>
      {children}
    </details>
  )
}

/** One piece of work: what it is and how it stands in words, a line under it, its buttons. */
function WorkRow({
  row,
  blocked,
  switching,
  onSwitch,
}: {
  row: Row
  blocked: string | null
  switching: boolean
  onSwitch: (name: string) => void
}) {
  const { act, branch } = row
  // See changes: the copy's diff in the Workspace; Take in… and Look: the agent's window, where its card is.
  const see = (agentId: string, copy: boolean) =>
    makeWay(() =>
      copy ? useApp.getState().openFiles(`copy:${agentId}`) : useApp.getState().select(`agent:${agentId}`),
    )
  return (
    <li className="git-row">
      <span className="git-what">
        <b>{row.what}</b> · <span className={`git-state git-state-${row.tone}`}>{row.state}</span>
        {row.small && <small>{row.small}</small>}
      </span>
      {act && (
        <button
          type="button"
          className={`btn btn-small${act.label === 'Take in…' ? ' btn-primary' : ''}`}
          onClick={() => see(act.agentId, act.copy)}
        >
          {act.label}
        </button>
      )}
      {branch && (
        <button
          type="button"
          className="btn btn-small"
          title={`${branch.name}'s files in the Workspace, read only - nothing is switched`}
          onClick={() => makeWay(() => useApp.getState().lookAt(branch.ref))}
        >
          Look
        </button>
      )}
      {branch && !branch.remote && (
        <button
          type="button"
          className="btn btn-small"
          disabled={switching || !!blocked || !!branch.worktree}
          title={
            branch.worktree
              ? `open in its own folder ${branch.worktree}: git switches to it only there`
              : (blocked ?? `the project goes onto ${branch.name}`)
          }
          onClick={() => onSwitch(branch.name)}
        >
          Switch to
        </button>
      )}
    </li>
  )
}

/**
 * Under More: Fetch, Pull and Push, as you would type them - with Sync and Publish the only buttons here that reach a
 * remote. Pull steps the branch forward and no more; where your commits and the remote's have parted, "Pull, rebase" is
 * offered beside it.
 */
function SyncButtons({ git, actions }: { git: GitState; actions: Actions }) {
  if (!git.branch) return null
  const parted = !!git.ahead && !!git.behind
  const cannotPull = actions.working || !git.upstream || !!git.busy
  return (
    <div className="scm-sync">
      <button type="button" className="btn btn-small" disabled={actions.working} onClick={() => actions.sync('fetch')}>
        Fetch
      </button>
      <button
        type="button"
        className="btn btn-small"
        disabled={cannotPull}
        title={git.busy ?? 'git pull --ff-only: the branch steps forward to what its upstream has'}
        onClick={() => actions.sync('pull')}
      >
        Pull{git.behind ? ` ↓${git.behind}` : ''}
      </button>
      {parted && (
        <button
          type="button"
          className="btn btn-small"
          disabled={cannotPull}
          title="git pull --rebase: your commits are put onto what the upstream has"
          onClick={() => actions.sync('pull', { rebase: true })}
        >
          Pull, rebase
        </button>
      )}
      <button type="button" className="btn btn-small" disabled={actions.working} onClick={() => actions.sync('push')}>
        Push{git.ahead ? ` ↑${git.ahead}` : ''}
      </button>
    </div>
  )
}

/** The paths that take these files out of what is staged: a renamed one by both its names. */
function staged(entries: GitEntry[]): string[] {
  return entries.flatMap(one => (one.was ? [one.path, one.was] : [one.path]))
}

function IconAction({
  label,
  onClick,
  busy,
  children,
}: {
  label: string
  onClick: () => void
  busy: boolean
  children: ReactNode
}) {
  return (
    <button
      type="button"
      className="icon-btn scm-act"
      aria-label={label}
      title={label}
      disabled={busy}
      onClick={onClick}
    >
      {children}
    </button>
  )
}

/**
 * A file's diff, of one side, opened in the Workspace on the canvas (`SCM_DIFF`) - the bar closed first where it lies
 * over the page - with what its row says: its path and the last agent on record of it.
 */
const openDiff = (one: GitEntry, side: Side) =>
  makeWay(() => {
    useScm.setState({ diff: { path: one.path, side, by: one.by ?? null } })
    useApp.getState().openFiles(SCM_DIFF)
  })

/**
 * One list of the bar, folded away while it is empty: its files, each with its letter and its buttons - in Staged
 * changes and Changes those are in sight while the row is pointed at or holds the focus (theme/scm.css).
 */
function Files({
  title,
  list,
  entries,
  head,
  row,
}: {
  title: string
  list: ScmList
  entries: GitEntry[]
  head?: ReactNode
  row: (entry: GitEntry) => ReactNode
}) {
  const open = useScm(s => s.diff)
  // (the diff is open where the Workspace shows the project, not a branch looked at)
  const looking = useApp(s => s.filesOpen && s.filesRef === null)
  if (entries.length === 0) return null
  // (one in conflict has no diff of one side)
  const side = list === 'conflicted' ? null : list === 'staged' ? 'staged' : 'worktree'
  return (
    <section className={`scm-list${side ? ' scm-hover' : ''}`} aria-label={title}>
      <h3 className="scm-title">
        <span className="kicker">{title}</span>
        <span className="tag">{entries.length}</span>
        <span className="scm-fill" />
        {head}
      </h3>
      <ul>
        {entries.map(one => (
          <FileRow
            key={one.path}
            one={one}
            side={side}
            selected={looking && open?.side === side && open.path === one.path}
          >
            {row(one)}
          </FileRow>
        ))}
      </ul>
    </section>
  )
}

/** A file of a list: its path (which opens its diff), what is said of it, its buttons, its letter. */
function FileRow({
  one,
  side,
  selected,
  children,
}: {
  one: GitEntry
  side: Side | null
  selected: boolean
  children: ReactNode
}) {
  const { letter, words, tone } = letterOf(one)
  // (a secret's diff is not shown, nor asked for)
  const diffed = side !== null && !one.secret
  return (
    <li className={`scm-row${selected ? ' scm-sel' : ''}`}>
      <button
        type="button"
        className="scm-path mono"
        data-diff={side ? `${side}:${one.path}` : undefined}
        aria-current={selected || undefined}
        disabled={!diffed}
        title={diffed ? `${one.path}: its diff, in the Workspace` : one.path}
        onClick={() => side && openDiff(one, side)}
      >
        {one.path}
      </button>
      {one.was && <small className="muted">from {one.was}</small>}
      {one.secret && <small className="scm-secret">secret · diff hidden</small>}
      {one.by && (
        <small
          className="muted"
          title={`${one.by.agent} is the last agent KOLONİ has on record of changing it in the project - not who wrote what is in it now`}
        >
          {one.by.agent} · {when(one.by.at)}
        </small>
      )}
      <span className="scm-fill" />
      {children}
      <span className={`scm-letter scm-${tone}`} title={words}>
        {letter}
      </span>
    </li>
  )
}

/**
 * "Ask the Orchestrator": what it can do here with its git tool, each a sentence put into the message box of the open
 * chat (after what is typed there) - yours to change, and sent only when you send it.
 */
function AskOrchestrator({ git }: { git: GitState }) {
  const offered = requests(git)
  if (offered.length === 0) return null
  const ask = (text: string) => {
    const state = useApp.getState()
    const key = state.conv?.conversation.id ?? `new in ${state.projectId ?? ''}`
    const was = state.drafts[key] ?? ''
    state.setDraft(key, `${was}${was && !was.endsWith('\n') ? '\n\n' : ''}${text}`)
    state.showChatTab('Chat', true)
    requestAnimationFrame(() => document.querySelector<HTMLTextAreaElement>('.composer-input')?.focus())
  }
  return (
    <details className="scm-more scm-ask">
      <summary>Ask the Orchestrator</summary>
      {offered.map(one => (
        <button
          key={one.label}
          type="button"
          className="btn btn-small"
          title={`Writes into the message box: “${one.text}”`}
          onClick={() => ask(one.text)}
        >
          {one.label}
        </button>
      ))}
    </details>
  )
}

/** How a commit is made from the bar: as it is or amending the last one - and pushed once it is made. */
type How = { amend?: boolean; push?: boolean }

/** The amend's rule, in sight before it is chosen (the server holds to it) - and why it is off where it is broken. */
const AMEND_RULE = 'Only while it is on no remote.'

/** Why the last commit cannot be amended now: the rule, where its upstream has it already; else as a commit. */
const amendWhy = (git: GitState, message: string) =>
  git.upstream && git.ahead === 0 ? AMEND_RULE : whyNot(git, message, true)

/**
 * The message; under it the one main button (▾ beside it: more ways to commit); under More, what is used now and then:
 * sign-off and without the hooks - for every way of committing while ticked -, undo, Fetch / Pull / Push, stash.
 * Ctrl+Enter (⌘+Enter) in the message commits as the button would.
 */
function CommitBox({ git, actions }: { git: GitState; actions: Actions }) {
  const [message, setMessage] = useState('')
  // (as long as the bar is open, as before: each commit made meanwhile is signed off)
  const [signoff, setSignoff] = useState(false)
  const [noHooks, setNoHooks] = useState(false)
  const why = whyNot(git, message)
  const ready = !actions.working && why === undefined
  const commit = (how: How = {}) =>
    actions.commit({ message, amend: !!how.amend, signoff, hooks: !noHooks }, () => {
      setMessage('')
      // (then the bar's own push, with its own questions: a "Not now" leaves the commit made and nothing pushed)
      if (how.push) actions.sync('push')
    })
  const onKey = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key !== 'Enter' || !(event.ctrlKey || event.metaKey)) return
    event.preventDefault()
    // (ready: something staged, a message, someone to commit as - where the main button is Commit, and on)
    if (ready) commit()
  }
  return (
    <div className="scm-commit">
      <textarea
        className="input"
        aria-label="Commit message"
        aria-keyshortcuts="Control+Enter Meta+Enter"
        placeholder={`Message (Ctrl+Enter to commit${git.branch ? ` on "${git.branch}"` : ''})`}
        rows={2}
        maxLength={20000}
        value={message}
        onChange={event => setMessage(event.target.value)}
        onKeyDown={onKey}
      />
      <MainButton
        git={git}
        actions={actions}
        why={why}
        signoff={signoff}
        menu={[
          ['Commit and push', why, () => commit({ push: true })],
          ['Amend the last commit', amendWhy(git, message), () => commit({ amend: true }), AMEND_RULE],
        ]}
        onCommit={() => commit()}
      />
      <details className="scm-more">
        <summary>More</summary>
        <label>
          <input type="checkbox" checked={signoff} onChange={event => setSignoff(event.target.checked)} /> Sign off
          (Signed-off-by)
        </label>
        <label>
          <input type="checkbox" checked={noHooks} onChange={event => setNoHooks(event.target.checked)} /> Skip the
          repository's commit hooks
        </label>
        <button
          type="button"
          className="btn btn-small"
          disabled={actions.working || !!git.busy}
          title="takes the last commit back and keeps its changes staged; only a commit that is on no remote"
          onClick={actions.undoCommit}
        >
          Undo last commit
        </button>
        <SyncButtons git={git} actions={actions} />
        <StashButtons git={git} actions={actions} />
      </details>
    </div>
  )
}

/**
 * A way to commit in the ▾ menu: its words, why it cannot be done now (none: it can), what it does - and the rule it
 * holds to, in sight before it is chosen.
 */
type Way = [name: string, why: string | undefined, act: () => void, rule?: string]

/**
 * The one main button: Commit N staged (and "signed off" while that is ticked); with nothing staged, Sync Changes where
 * the branch is ahead or behind, Publish branch where it is on no remote; else Commit, off - why, under it. ▾ beside
 * it: more ways to commit, whichever it is.
 */
function MainButton({
  git,
  actions,
  why,
  signoff,
  menu,
  onCommit,
}: {
  git: GitState
  actions: Actions
  why: string | undefined
  signoff: boolean
  menu: Way[]
  onCommit: () => void
}) {
  const reason = useId()
  const main = mainOf(git)
  const off = main === 'commit' && why !== undefined
  return (
    <>
      <div className="scm-go">
        {main === 'commit' && (
          <button
            type="button"
            className="btn btn-primary"
            disabled={actions.working || off}
            aria-describedby={off ? reason : undefined}
            onClick={onCommit}
          >
            <span aria-hidden>✓ </span>Commit {git.staged.length} staged{signoff && ' · signed off'}
          </button>
        )}
        {main === 'sync' && <SyncChanges git={git} actions={actions} />}
        {main === 'publish' && (
          <button
            type="button"
            className="btn btn-primary"
            disabled={actions.working}
            title="git push: the branch goes to the remote for the first time - asked first"
            onClick={() => actions.sync('push')}
          >
            Publish branch
          </button>
        )}
        <CommitMenu ways={menu} working={actions.working} />
      </div>
      {off && (
        <small id={reason} className="muted scm-note">
          {why}
        </small>
      )}
    </>
  )
}

/**
 * Sync Changes: the existing pull where the branch is behind (a plain step forward), then the existing push where it
 * is ahead - each with its own questions. A pull refused pushes nothing; it waits while an agent works in the project.
 */
function SyncChanges({ git, actions }: { git: GitState; actions: Actions }) {
  const [ahead, behind] = [git.ahead ?? 0, git.behind ?? 0]
  const busy = behind > 0 ? git.busy : null
  // (what git said of the pull stays in sight over what it says of the push)
  const push = ahead > 0 ? (said?: string) => actions.sync('push', {}, undefined, said) : undefined
  return (
    <button
      type="button"
      className="btn btn-primary"
      disabled={actions.working || !!busy}
      title={busy ?? 'git pull --ff-only where it is behind, then git push where it is ahead'}
      onClick={() => (behind > 0 ? actions.sync('pull', {}, push) : push?.())}
    >
      Sync Changes ↑{ahead} ↓{behind}
    </button>
  )
}

/** Up and down move between a menu's items (as memory/records.tsx's menus do). */
function moveFocus(event: KeyboardEvent<HTMLDivElement>) {
  const step = ({ ArrowDown: 1, ArrowUp: -1 } as Record<string, number>)[event.key]
  if (!step) return
  event.preventDefault()
  const items = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('[role="menuitem"]'))
  const at = items.indexOf(document.activeElement as HTMLElement)
  items[at < 0 ? (step > 0 ? 0 : items.length - 1) : (at + step + items.length) % items.length]?.focus()
}

/**
 * ▾ beside the main button: more ways to commit, as a small menu (`usePanel`: Esc or a click elsewhere closes it, the
 * focus back on ▾). One that cannot be done now stays in the list, off, says why under its name, and does nothing when
 * picked.
 */
function CommitMenu({ ways, working }: { ways: Way[]; working: boolean }) {
  const { open, setOpen, close, button, panel } = usePanel()
  const id = useId()
  return (
    <>
      <button
        ref={button}
        type="button"
        className="btn btn-primary scm-ways"
        aria-label="More ways to commit"
        title="Commit and push · amend the last commit"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => (open ? close() : setOpen(true))}
      >
        <span aria-hidden>▾</span>
      </button>
      {open && (
        <div
          ref={panel}
          tabIndex={-1}
          className="allow-list-panel msg-menu scm-menu"
          role="menu"
          aria-label="More ways to commit"
          onKeyDown={moveFocus}
        >
          {ways.map(([name, why, act, rule], n) => {
            // (why it is off, and its rule, each once: the rule broken is the reason)
            const note = [...new Set([why, rule])].filter(Boolean).join(' ')
            // (and off while a request of the bar is on its way)
            const off = why !== undefined || working
            return (
              <button
                key={name}
                type="button"
                role="menuitem"
                aria-label={name}
                aria-describedby={note ? `${id}-${n}` : undefined}
                aria-disabled={off || undefined}
                onClick={() => {
                  if (off) return
                  close()
                  act()
                }}
              >
                {name}
                {note && (
                  <small id={`${id}-${n}`} className="muted">
                    {note}
                  </small>
                )}
              </button>
            )
          })}
        </div>
      )}
    </>
  )
}

/** git does not know who commits here: a name and an e-mail, for this repository alone. */
function Identity({ projectId, onSaid }: { projectId: string; onSaid: () => void }) {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [error, setError] = useState<string | null>(null)
  return (
    <form
      className="scm-identity"
      aria-label="Git identity"
      onSubmit={event => {
        event.preventDefault()
        setError(null)
        api.put(`/projects/${projectId}/git/identity`, { name, email }).then(onSaid, err => setError(errorText(err)))
      }}
    >
      <p>git does not know who commits here. A name and an e-mail, for this repository alone:</p>
      <input
        className="input"
        aria-label="Your name"
        placeholder="Your name"
        maxLength={200}
        value={name}
        onChange={event => setName(event.target.value)}
      />
      <input
        className="input"
        aria-label="Your e-mail"
        placeholder="you@example.com"
        maxLength={200}
        value={email}
        onChange={event => setEmail(event.target.value)}
      />
      <button type="submit" className="btn btn-small" disabled={!name.trim() || !email.trim()}>
        Save
      </button>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </form>
  )
}

/** Under More: set what changed aside - and, with the second, the new files too. */
function StashButtons({ git, actions }: { git: GitState; actions: Actions }) {
  return (
    <>
      <button
        type="button"
        className="btn btn-small"
        disabled={actions.working || !!git.busy || git.staged.length + git.changed.length === 0}
        title="git stash: what changed is set aside, and the folder is as the last commit has it"
        onClick={() => actions.stash(false)}
      >
        Stash changes
      </button>
      <button
        type="button"
        className="btn btn-small"
        disabled={actions.working || !!git.busy || listed(git) === 0}
        title="git stash --include-untracked: the new files too"
        onClick={() => actions.stash(true)}
      >
        Stash, with new files
      </button>
    </>
  )
}

/**
 * What is set aside: each stash with what was said of it, to bring back (Apply keeps it, Pop drops it once it went
 * on cleanly) or to drop - asked first: what it holds is gone for good. Read while the repository says there are some.
 */
function Stashes({
  projectId,
  git,
  stamp,
  actions,
  ask,
}: {
  projectId: string
  git: GitState
  stamp: string
  actions: Actions
  ask: Ask
}) {
  const [found, setFound] = useState<GitStash[]>([])
  const some = git.stashes !== 0
  useEffect(() => {
    if (!some) return setFound([])
    let gone = false
    api.get<GitStash[] | null>(`/projects/${projectId}/git/stashes`).then(
      read => !gone && setFound(read ?? []),
      () => !gone && setFound([]),
    )
    return () => {
      gone = true
    }
  }, [projectId, some, stamp])
  if (found.length === 0) return null
  const off = actions.working || !!git.busy
  return (
    <section className="scm-list" aria-label="Stashes">
      <h3 className="scm-title">
        <span className="kicker">Stashes</span>
        <span className="tag">{found.length}</span>
      </h3>
      <ul>
        {found.map(one => (
          <li key={one.sha} className="scm-row">
            <span className="scm-path" title={one.message}>
              {one.message}
            </span>
            <span className="scm-fill" />
            <button
              type="button"
              className="btn btn-small"
              aria-label={`Apply the stash “${one.message}”`}
              title="brings it back and keeps it"
              disabled={off}
              onClick={() => actions.stashApply(one.sha, false)}
            >
              Apply
            </button>
            <button
              type="button"
              className="btn btn-small"
              aria-label={`Pop the stash “${one.message}”`}
              title="brings it back and drops it once it went on cleanly"
              disabled={off}
              onClick={() => actions.stashApply(one.sha, true)}
            >
              Pop
            </button>
            <button
              type="button"
              className="btn btn-small"
              aria-label={`Drop the stash “${one.message}”`}
              disabled={actions.working}
              onClick={() =>
                ask(
                  `Drop the stash “${one.message}”? What it holds is gone for good.`,
                  'Drop it',
                  () => actions.stashDrop(one.sha),
                  'Keep',
                )
              }
            >
              Drop
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}

/** How many commits the History section reads. */
const HISTORY = 30

/**
 * History, folded until asked for: the branch's last commits, newest first - short id, subject, who and when, and the
 * branches and tags that point at it. Read only; what a commit says of itself is its author's words, shown as text.
 */
function History({ projectId, stamp }: { projectId: string; stamp: string }) {
  const [open, setOpen] = useState(false)
  const [read, setRead] = useState<GitCommitRow[] | { failed: string } | null>(null)
  useEffect(() => {
    if (!open) return
    let gone = false
    api.get<GitCommitRow[] | null>(`/projects/${projectId}/git/log?most=${HISTORY}`).then(
      found => !gone && setRead(found ?? []),
      error => !gone && setRead({ failed: errorText(error) }),
    )
    return () => {
      gone = true
    }
  }, [projectId, open, stamp])
  return (
    <details className="scm-more scm-history" onToggle={event => setOpen(event.currentTarget.open)}>
      <summary>History</summary>
      {read && 'failed' in read && <p className="muted scm-note">{read.failed}</p>}
      {Array.isArray(read) && read.length === 0 && <p className="muted scm-note">No commit yet.</p>}
      {Array.isArray(read) && read.length > 0 && (
        <ol aria-label="The last commits">
          {read.map(one => (
            <li key={one.sha}>
              <span className="mono muted" title={one.sha}>
                {one.sha.slice(0, 7)}
              </span>{' '}
              <span className="scm-subject">{one.subject}</span>
              {one.refs.map(ref => (
                <span key={ref} className="tag">
                  {ref}
                </span>
              ))}
              <small className="muted">
                {one.author}
                {one.at !== null && ` · ${when(new Date(one.at * 1000).toISOString())}`}
              </small>
            </li>
          ))}
        </ol>
      )}
    </details>
  )
}

const WAS: Record<string, string> = { changed: 'its changes', deleted: 'its deletion', untracked: 'a new file' }

/** What was discarded and can still be brought back - each once, and only over what the discard left. */
function Discards({ git, actions }: { git: GitState; actions: Actions }) {
  if (git.discards.length === 0) return null
  return (
    <section className="scm-list" aria-label="Discarded">
      <h3 className="scm-title">
        <span className="kicker">Discarded</span>
        <span className="tag">{git.discards.length}</span>
      </h3>
      <ul>
        {git.discards.map(one => (
          <li key={one.id} className="scm-row">
            <span className="scm-path mono" title={one.path}>
              {one.path}
            </span>
            <small className="muted">{WAS[one.kind] ?? one.kind}</small>
            <span className="scm-fill" />
            <button
              type="button"
              className="btn btn-small"
              aria-label={`Bring back ${one.path}`}
              disabled={actions.working || !!git.busy}
              onClick={() => actions.bringBack(one.id)}
            >
              Bring back
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
