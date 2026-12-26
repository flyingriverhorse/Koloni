import { titleOf } from '../agents/agentStatus'
import { ArrowCounterClockwise, ArrowsClockwise, GitBranch, Minus, Plus, X } from '@phosphor-icons/react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { api, errorText } from '../api/client'
import type { GitCommitted, GitDiscarded, GitEntry, GitStash, GitState, GitSynced } from '../api/types'
import { when } from '../canvas/turns'
import { useConfirm } from '../shell/Confirm'
import { SECTIONS, gitRows, type Row } from '../shell/gitMap'
import { useApp } from '../state/store'
import { fileName } from '../views/views'
import { AskMenu, BarMenu } from './BarMenu'
import { BranchPicker } from './BranchPicker'
import { CommitBox } from './CommitBox'
import { dropStash, useDraft, type Draft } from './commit'
import { Graph } from './Graph'
import {
  keepDiff,
  letterOf,
  makeWay,
  openDiff,
  movedKey,
  names,
  unstaged,
  upstreamLine,
  useGit,
  useScm,
  useSwitch,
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
 * Under the file lists, folded: where the work is - the agents' copies, the branches, what was said (it was the top
 * bar's map) -, the stashes and the graph. The bar is opened from the canvas's row (`ScmButton`) while the project is a git
 * repository, and lies under it; on another page it is kept, not shown (`hidden`). A project git last read as a repository
 * has its button from the page's first paint (`repos`), before git answers.
 * shortcut: no remotes or tags of their own here yet; they come with their own parts of the bar.
 */
export function SourceControl({ projectId, hidden = false }: { projectId: string; hidden?: boolean }) {
  const open = useScm(s => s.open)
  // (another project: the commit written for the one before is not this one's; nor is the diff open in the Workspace -
  // closed as the project changes, before the Workspace made anew reads it: `ScmDiff`)
  useEffect(() => {
    if (useScm.getState().draft?.of !== projectId) useScm.setState({ draft: null })
    return () => useScm.setState({ diff: null })
  }, [projectId])
  const git = useRepository(projectId)
  if (!git.known || !open) return null
  return (
    <div className="scm-place" hidden={hidden}>
      <Bar key={projectId} projectId={projectId} />
    </div>
  )
}

/** Whether the project is a repository, as git - or, before it answers, its last read - says, and how many files changed. */
function useRepository(projectId: string) {
  const known = useScm(s => s.repos.includes(projectId))
  // (the page's one read of git, of this project: no request of the button's own)
  const top = useGit(projectId)
  return { known: known || !!top, changed: top?.changed ?? 0, branch: top?.branch }
}

/** The branch, and "Changes 4", at the right end of the canvas's row: it opens and closes the Source Control bar under it. */
export function ScmButton({ projectId }: { projectId: string }) {
  const open = useScm(s => s.open)
  const { known, changed, branch } = useRepository(projectId)
  if (!known) return null
  return (
    <>
      {branch && (
        <span className="canvas-branch" title={`The project is on branch ${branch}`}>
          {branch}
        </span>
      )}
      <button
        type="button"
        className="btn btn-small scm-button"
        aria-pressed={open}
        aria-label={`Changes: Source Control${changed > 0 ? `, ${changed} changed` : ''}`}
        title="Source Control: what changed, stage, commit, discard"
        onClick={() => useScm.getState().setOpen(!open)}
      >
        <GitBranch size={13} aria-hidden />
        Changes
        {changed > 0 && (
          <span className="scm-count" aria-hidden>
            {changed}
          </span>
        )}
      </button>
    </>
  )
}

type Read = { git: GitState | null } | { failed: string } | null

/** git's state for the bar, and `reload`; `stamp` moves with each read asked for (an open diff is read again with it). */
function useGitState(projectId: string) {
  const moved = useApp(s => movedKey(s.conv?.conversation.project_id === projectId ? s.conv : null))
  // (the project went onto another branch - from a picker, or under Branches: its files are others)
  const switches = useApp(s => s.gitSwitches)
  const [asked, setAsked] = useState(0)
  const [read, setRead] = useState<Read>(null)
  // What the bar shows beside its own read - the button's count, the branches - is the page's one read of git: asked
  // for again with each of the bar's own, but for a turn's end (it reads again there itself).
  const reload = () => {
    setAsked(n => n + 1)
    useScm.getState().readAgain()
  }
  // (as the bar opens too: what was read at the last turn's end may have moved)
  // (not before this project's first read is in: `GitStatus` is asking already)
  useEffect(() => {
    if (useScm.getState().gitOf === projectId) useScm.getState().readAgain()
  }, [projectId])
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

export type Ask = ReturnType<typeof useConfirm>['ask']
// The most files one request names (`schemas_git.MOST_PATHS`): a longer list goes in pieces, one after another.
const MOST_PATHS = 5000
const pieces = (paths: string[]) =>
  Array.from({ length: Math.ceil(paths.length / MOST_PATHS) }, (_, at) =>
    paths.slice(at * MOST_PATHS, (at + 1) * MOST_PATHS),
  )
type CommitBody = { message: string; amend: boolean; signoff: boolean; hooks: boolean; anyway?: boolean }

/**
 * What the bar's buttons do. Each is one request from the page (a list past `MOST_PATHS` files: a few, in a row);
 * git is read again after it, whatever it answered.
 * What the server will not do unasked comes back as an answer, not an error - a secret left out of a stage, a file a
 * discard could not keep, a commit under an agent's work - and is asked here, then sent again with the yes.
 */
function useActions(projectId: string, reload: () => void, ask: Ask) {
  // (how many requests are on their way: a push sent after a commit or a pull is sent before the first one's end)
  const [working, setWorking] = useState(0)
  const [said, setSaid] = useState<string | null>(null)
  // (what git said of a fetch, a pull or a push that went well)
  const [note, setNote] = useState<string | null>(null)
  const doing = <T,>(work: () => Promise<T>, then?: (answer: T) => void) => {
    setWorking(n => n + 1)
    setSaid(null)
    setNote(null)
    work()
      .then(
        answer => then?.(answer),
        error => setSaid(errorText(error)),
      )
      .finally(() => {
        setWorking(n => n - 1)
        reload()
      })
  }
  const send = <T,>(path: string, body?: unknown, then?: (answer: T) => void) =>
    doing(() => api.post<T>(`/projects/${projectId}/git/${path}`, body), then)
  // A list of files, in pieces (`MOST_PATHS`): each answer, and the paths not sent - from the piece `stop` was true of.
  const inPieces = async <T,>(path: string, paths: string[], body: object, stop = (_answer: T) => false) => {
    const answers: T[] = []
    const all = pieces(paths)
    for (const [at, piece] of all.entries()) {
      answers.push(await api.post<T>(`/projects/${projectId}/git/${path}`, { paths: piece, ...body }))
      if (stop(answers[at])) return { answers, rest: all.slice(at).flat() }
    }
    return { answers, rest: [] }
  }
  const stage = (paths: string[], secretsToo = false) =>
    doing(
      () => inPieces<{ left_out: string[] }>('stage', paths, { secrets_too: secretsToo }),
      ({ answers }) => {
        const left = answers.flatMap(one => one.left_out)
        if (left.length === 0) return
        ask(
          `${names(left)} may hold a secret (by its name, or it is a hard link to a file elsewhere). Once committed, a secret stays in the repository's history. Stage anyway?`,
          'Stage anyway',
          () => stage(left, true),
          'Leave out',
        )
      },
    )
  // (a piece with what cannot be kept touched nothing: it and the pieces after it wait for the one question)
  const discard = (paths: string[], forGood = false) =>
    doing(
      () => inPieces<GitDiscarded>('discard', paths, { for_good: forGood }, done => done.not_kept.length > 0),
      ({ answers, rest }) => {
        const notKept = answers.flatMap(one => one.not_kept)
        const stayed = answers.flatMap(one => one.stayed)
        if (stayed.length > 0)
          setSaid(`${names(stayed)} stayed as it is: written meanwhile, or held open by another program.`)
        if (notKept.length > 0)
          ask(
            `KOLONİ cannot bring ${names(notKept)} back once discarded (too big, a link, a secret, or more at once than it keeps). Discard for good?`,
            'Discard for good',
            () => discard(rest, true),
            'Keep',
          )
      },
    )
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
  const sync = (
    path: 'fetch' | 'pull' | 'push' | 'track',
    body: Record<string, boolean | string | null | undefined> = {},
  ) =>
    send<GitSynced>(path, body, answer => {
      const yes = (to: string) => () =>
        sync(path, { ...body, [to]: true, branch: answer.branch, remote: answer.remote, to: answer.to })
      if (answer.ask === 'publish' && answer.there)
        ask(
          `${answer.branch} tracks no branch, though ${answer.there} is there. Track it first? Push then goes to it.`,
          `Track ${answer.there}`,
          () => sync('track'),
          'Not now',
        )
      else if (answer.ask === 'publish')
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
      else setNote(answer.said || 'Done: git had nothing to say.')
    })
  return {
    working: working > 0,
    said,
    note,
    sync,
    setSaid,
    stage,
    discard,
    commit,
    unstage: (paths: string[]) => doing(() => inPieces('unstage', paths, {})),
    bringBack: (id: string) => send(`discards/${id}/undo`),
    // Stashes: set aside (the new files too where asked), bring one back, drop one - each by the commit it is.
    stash: (untracked: boolean) => send<GitSynced>('stash', { untracked }, answer => setNote(answer.said || null)),
    stashApply: (sha: string, pop: boolean) =>
      send<GitSynced>('stashes/apply', { sha, pop }, answer => setNote(answer.said || null)),
    stashDrop: (sha: string) => send('stashes/drop', { sha }),
    undoCommit: () => send('commit/undo'),
  }
}

export type Actions = ReturnType<typeof useActions>

/** The stashes, read while the repository says there are some - newest first. */
function useStashes(projectId: string, some: boolean, stamp: string) {
  const [found, setFound] = useState<GitStash[]>([])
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
  return found
}

/** The paths that take these files out of what is staged: a renamed one by both its names. */
function staged(entries: GitEntry[]): string[] {
  return entries.flatMap(one => (one.was ? [one.path, one.was] : [one.path]))
}

/** The lists' own buttons - stage all but the secrets, unstage all, discard all (asked first) - for their heads and ⋯. */
function changesOf(git: GitState, actions: Actions, ask: Ask) {
  const rest = unstaged(git)
  const toStage = rest.filter(one => !one.secret).map(one => one.path)
  return {
    rest,
    toStage,
    stageAll: () => actions.stage(toStage),
    unstageAll: () => actions.unstage(staged(git.staged)),
    discardAll: () =>
      ask(
        `Discard all ${rest.length} changes? KOLONİ keeps what it can, to bring back.`,
        'Discard all',
        () => actions.discard(rest.map(one => one.path)),
        'Keep',
      ),
  }
}

export type Changes = ReturnType<typeof changesOf>

/** The remotes the top bar's read of git names (`origin` too): what tells a remote's branch from a local one. */
function useRemotes(projectId: string, git: GitState | null | undefined) {
  const top = useGit(projectId)
  const named = (top?.branches ?? []).filter(one => one.remote).map(one => one.name.split('/')[0])
  return [...new Set(['origin', ...named, ...(git?.upstream ? [git.upstream.split('/')[0]] : [])])]
}

function Bar({ projectId }: { projectId: string }) {
  const { read, stamp, reload } = useGitState(projectId)
  const confirm = useConfirm()
  const actions = useActions(projectId, reload, confirm.ask)
  // (the message, sign-off and the hooks: for the box and for ⋯, while the page is open)
  const draft = useDraft(projectId, actions)
  // (Show git: the focus to the heading, as a panel takes it as it opens - `usePanel`)
  const heading = useRef<HTMLHeadingElement>(null)
  const focusAsked = useScm(s => s.focusAsked)
  useEffect(() => {
    if (!focusAsked) return
    heading.current?.focus()
    useScm.setState({ focusAsked: false })
  }, [focusAsked])
  const git = read && 'git' in read ? read.git : undefined
  const stashes = useStashes(projectId, !!git && git.stashes !== 0, stamp)
  const remotes = useRemotes(projectId, git)
  const picker = !!useGit(projectId)
  const repo = git ? { git, changes: changesOf(git, actions, confirm.ask) } : null
  return (
    <aside className="scm" aria-label="Source control">
      <header className="scm-head">
        <h2 ref={heading} tabIndex={-1} className="kicker">
          Source control
        </h2>
        <span className="scm-fill" />
        {repo && <AskMenu git={repo.git} />}
        <button
          type="button"
          className="icon-btn"
          aria-label="Read git again"
          title="Read git again"
          disabled={!read}
          onClick={reload}
        >
          <ArrowsClockwise size={16} />
        </button>
        {repo && (
          <BarMenu {...repo} actions={actions} draft={draft} stashes={stashes} picker={picker} ask={confirm.ask} />
        )}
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
        {/* (its first read not in yet: the frame alone - nothing to press, nothing of what was read before) */}
        {!read && <p className="muted scm-note">Reading git…</p>}
        <NotRead read={read} />
        {repo && (
          <Repository
            {...repo}
            projectId={projectId}
            actions={actions}
            draft={draft}
            reload={reload}
            asking={confirm.shown()}
          />
        )}
        {/* (from the top bar's read of git alone: there whatever the bar's own read answered) */}
        {read && <Work projectId={projectId} />}
        <Stashes git={git} stashes={stashes} actions={actions} ask={confirm.ask} />
        {repo && (
          <Graph
            projectId={projectId}
            stamp={stamp}
            remotes={remotes}
            working={actions.working}
            onFetch={() => actions.sync('fetch')}
          />
        )}
      </div>
    </aside>
  )
}

/** Why there is nothing to show: the read failed, or the project's folder is no repository's top. */
function NotRead({ read }: { read: Read }) {
  if (read && 'failed' in read)
    return (
      <div role="alert" className="alert">
        {read.failed}
      </div>
    )
  if (!read || 'failed' in read || read.git !== null) return null
  return (
    <p className="muted scm-note">
      This project's folder is not the top folder of a git repository, or git did not answer: there is nothing to show
      here.
    </p>
  )
}

function Repository({
  projectId,
  git,
  actions,
  draft,
  changes,
  reload,
  asking,
}: {
  projectId: string
  git: GitState
  actions: Actions
  draft: Draft
  changes: Changes
  reload: () => void
  asking: ReactNode
}) {
  const { rest } = changes
  // (the diff open in the Workspace follows what is true: closed where its file has nothing left on that side)
  useEffect(() => keepDiff(git), [git])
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
      <CommitBox git={git} actions={actions} draft={draft} />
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
          <IconAction label="Unstage all" onClick={changes.unstageAll} busy={actions.working}>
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
            <IconAction label="Discard all changes" onClick={changes.discardAll} busy={actions.working || !!git.busy}>
              <ArrowCounterClockwise size={14} />
            </IconAction>
            <IconAction
              label="Stage all except secrets"
              onClick={changes.stageAll}
              busy={actions.working || changes.toStage.length === 0}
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
    </>
  )
}

/**
 * The branch, which opens the picker (as the top bar's git button does - and ⋯'s New branch… and Switch to…), and how
 * far it is from its upstream.
 */
function Branch({ projectId, git }: { projectId: string; git: GitState }) {
  // (the picker's branches are the top bar's read of git; until it answered, the name alone)
  const top = useGit(projectId)
  const asked = useScm(s => s.pickAsked)
  const name = git.branch ?? 'no branch (detached)'
  return (
    <div className="scm-branch">
      {top ? (
        <BranchPicker
          projectId={projectId}
          git={top}
          className="btn btn-small scm-pick mono"
          title="Switch to another branch, or make one"
          asked={asked}
        >
          <GitBranch size={13} aria-hidden />
          {name}
          <span aria-hidden> ▾</span>
        </BranchPicker>
      ) : (
        <b className="mono">{name}</b>
      )}
      <span className="muted">{upstreamLine(git)}</span>
    </div>
  )
}

/**
 * Where the work is (slice 70; it was the top bar's map), under the file lists: the open chat's copies, the other
 * branches, and what an agent said that git does not show (right after the branches) - each a section folded until
 * asked for, with its count and, folded, a line of what is in it. From the top bar's read of git; nothing here changes
 * but the branch switched to.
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

/** A list's head: ▾ / ▸ folds it (remembered while the page is open), its name, how many; its own buttons at the right. */
function ListHead({ title, count, head }: { title: string; count: number; head?: ReactNode }) {
  const folded = useScm(s => !!s.folded[title])
  return (
    <h3 className="scm-title">
      <button
        type="button"
        className="scm-fold"
        aria-expanded={!folded}
        aria-label={title}
        onClick={() => useScm.setState(s => ({ folded: { ...s.folded, [title]: !folded } }))}
      >
        <span aria-hidden className="scm-twisty">
          {folded ? '▸' : '▾'}
        </span>
        <span className="kicker">{title}</span>
        <span className="tag">{count}</span>
      </button>
      <span className="scm-fill" />
      {head}
    </h3>
  )
}

/**
 * One list of the bar, away while it is empty: its files, each with its letter and its buttons - in Staged changes and
 * Changes those are in sight while the row is pointed at or holds the focus (theme/scm.css). Folded, its head alone.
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
  const folded = useScm(s => !!s.folded[title])
  // (the diff is open where the Workspace shows the project, not a branch looked at)
  const looking = useApp(s => s.filesOpen && s.filesRef === null)
  if (entries.length === 0) return null
  // (one in conflict has no diff of one side)
  const side = list === 'conflicted' ? null : list === 'staged' ? 'staged' : 'worktree'
  return (
    <section className={`scm-list${side ? ' scm-hover' : ''}`} aria-label={title}>
      <ListHead title={title} count={entries.length} head={head} />
      {!folded && (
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
      )}
    </section>
  )
}

/**
 * A file of a list, as an editor has it: its name (which opens its diff; named by its whole path), its folder where it
 * is not at the top, what is said of it - the last agent on record as a small chip -, its buttons, its letter.
 */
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
  const folder = one.path.includes('/') ? one.path.slice(0, one.path.lastIndexOf('/')) : null
  return (
    <li className={`scm-row${selected ? ' scm-sel' : ''}`}>
      <button
        type="button"
        className="scm-path mono"
        data-diff={side ? `${side}:${one.path}` : undefined}
        aria-label={one.path}
        aria-current={selected || undefined}
        disabled={!diffed}
        title={diffed ? `${one.path}: its diff, in the Workspace` : one.path}
        onClick={() => side && openDiff({ path: one.path, side, by: one.by ?? null })}
      >
        {fileName(one.path)}
      </button>
      {folder && <small className="muted scm-folder">{folder}</small>}
      {one.was && <small className="muted">from {one.was}</small>}
      {one.secret && <small className="scm-secret">secret · diff hidden</small>}
      {one.by && (
        <small
          className="muted scm-who"
          title={`${titleOf(one.by.agent)} is the last agent KOLONİ has on record of changing it in the project - not who wrote what is in it now`}
        >
          {titleOf(one.by.agent)} · {when(one.by.at)}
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

/**
 * STASHES, folded while there are some (its count, and folded the newest's words): each stash with what was said of
 * it, to bring back (Apply keeps it, Pop drops it once it went on cleanly) or to drop - asked first: what it holds is
 * gone for good. Stash and the newest's Apply / Pop / Drop are in ⋯ too.
 */
function Stashes({
  git,
  stashes,
  actions,
  ask,
}: {
  git: GitState | null | undefined
  stashes: GitStash[]
  actions: Actions
  ask: Ask
}) {
  if (!git || stashes.length === 0) return null
  const off = actions.working || !!git.busy
  return (
    <details className="scm-more scm-work" aria-label="Stashes">
      <summary>
        <span className="kicker">Stashes</span>
        <span className="tag">{stashes.length}</span>
        <span className="scm-hint">{stashes[0].message}</span>
      </summary>
      <ul className="scm-stashes">
        {stashes.map(one => (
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
              onClick={() => dropStash(one, actions, ask)}
            >
              Drop
            </button>
          </li>
        ))}
      </ul>
    </details>
  )
}

const WAS: Record<string, string> = { changed: 'its changes', deleted: 'its deletion', untracked: 'a new file' }

/** What was discarded and can still be brought back - each once, and only over what the discard left. */
function Discards({ git, actions }: { git: GitState; actions: Actions }) {
  if (git.discards.length === 0) return null
  return (
    <section className="scm-list scm-discards" aria-label="Discarded">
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
