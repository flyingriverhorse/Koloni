import { useEffect, useState } from 'react'
import { api, ApiError, errorText } from '../api/client'
import type { GitCommitted, GitDiscarded, GitEntry, GitStaged, GitStash, GitState, GitSynced } from '../api/types'
import type { useConfirm } from '../shell/Confirm'
import { useApp } from '../state/store'
import type { Draft } from './commit'
import { askOrchestrator, movedKey, names, unstaged, untick, useGit, useScm } from './scm'
import { many } from './words'

export type Read = { git: GitState | null } | { failed: string } | null

/** git's state for both places, and `reload`; `stamp` moves with each read asked for (an open diff is read again with it). */
export function useGitState(projectId: string) {
  const moved = useApp(s => movedKey(s.conv?.conversation.project_id === projectId ? s.conv : null))
  // (the project went onto another branch: its files are others)
  const switches = useApp(s => s.gitSwitches)
  const [asked, setAsked] = useState(0)
  const [read, setRead] = useState<Read>(null)
  // What is shown beside this read - the button's count, the branches - is the page's one read of git: asked for again
  // with each of these, but for a turn's end (it reads again there itself).
  const reload = () => {
    setAsked(n => n + 1)
    useScm.getState().readAgain()
  }
  // (as it opens too: what was read at the last turn's end may have moved)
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
type PushBody = Partial<Pick<GitSynced, 'branch' | 'remote' | 'to' | 'head'>> & Record<string, unknown>
type CommitBody = { message: string; amend: string | null; signoff: boolean; hooks: boolean; anyway?: boolean }

/** The server's answer to a push of what is another by now (409): how it stands, to be asked about anew. */
function moved(error: unknown): GitSynced {
  const now = error instanceof ApiError && error.status === 409 ? (error.raw as GitSynced | undefined) : undefined
  if (!now?.ask) throw error
  return now
}

/** What is asked before a push: how many commits go - where this computer knows the remote -, and where to. */
function pushQuestion({ ask, branch, remote, to, count }: GitSynced): string {
  const some = count ? many(count, 'commit') : ''
  if (ask === 'publish')
    return `${branch} is not on ${remote} yet. Publish it there${some && `, with ${some}`}? It leaves this computer.`
  if (ask === 'elsewhere')
    return `Push ${some && `${some} of `}${branch} to ${to} on ${remote}? A plain git push would not send it there.`
  if (ask === 'protected') return `Push ${some && `${some} `}straight to ${to} on ${remote}?`
  return `Push ${some || branch} to ${to} on ${remote}?`
}

/**
 * What the buttons do. Each is one request from the page (a list past `MOST_PATHS` files: a few, in a row);
 * git is read again after it, whatever it answered.
 * What the server will not do unasked comes back as an answer, not an error - a secret left out of a stage, a file a
 * discard could not keep, a commit under an agent's work - and is asked here, then sent again with the yes. A question
 * about what goes out or cannot be taken back starts on its no.
 */
export function useActions(projectId: string, git: GitState | null | undefined, reload: () => void, ask: Ask) {
  // (how many requests are on their way: a push sent after a commit or a pull is sent before the first one's end)
  const [working, setWorking] = useState(0)
  const [said, setSaid] = useState<string | null>(null)
  // (what git said of a fetch, a pull or a push that went well)
  const [note, setNote] = useState<string | null>(null)
  const doing = <T>(work: () => Promise<T>, then?: (answer: T) => void) => {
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
  const send = <T>(path: string, body?: unknown, then?: (answer: T) => void) =>
    doing(() => api.post<T>(`/projects/${projectId}/git/${path}`, body), then)
  // A list of files, in pieces (`MOST_PATHS`): each answer, and the paths not sent - from the piece `stop` was true of.
  const inPieces = async <T>(path: string, paths: string[], body: object, stop = (_answer: T) => false) => {
    const answers: T[] = []
    const all = pieces(paths)
    for (const [at, piece] of all.entries()) {
      answers.push(await api.post<T>(`/projects/${projectId}/git/${path}`, { paths: piece, ...body }))
      if (stop(answers[at])) return { answers, rest: all.slice(at).flat() }
    }
    return { answers, rest: [] }
  }
  const stage = (paths: string[], secretsToo = false, then = '', marksToo = false) =>
    doing(
      () => inPieces<GitStaged>('stage', paths, { secrets_too: secretsToo, marks_too: marksToo }),
      ({ answers }) => {
        const marked = answers.flatMap(one => one.marked)
        if (marked.length > 0)
          return ask(
            `${names(marked)} still ${marked.length === 1 ? 'has' : 'have'} conflict marks (<<<<<<<), which would go into the commit. Settle ${marked.length === 1 ? 'it' : 'them'} anyway?`,
            'Settle anyway',
            () => stage(marked, secretsToo, then, true),
            'Not yet',
            true,
          )
        const left = answers.flatMap(one => one.left_out)
        if (left.length === 0) return setNote(then || null)
        ask(
          `${names(left)} may hold a secret (by its name, or it is a hard link to a file elsewhere). Once committed, a secret stays in the repository's history. Put it in the commit anyway?`,
          'Put it in anyway',
          () => stage(left, true, '', marksToo),
          'Leave it out',
          true,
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
            `KOLONİ cannot bring ${names(notKept)} back once thrown away (too big, a link, a secret, or more at once than it keeps). Throw away for good?`,
            'Throw away for good',
            () => discard(rest, true),
            'Keep',
            true,
          )
      },
    )
  const commit = (body: CommitBody, done: (made: string) => void) =>
    send<GitCommitted>('commit', body, answer => {
      if (answer.commit) done(answer.commit)
      else if (answer.busy)
        ask(
          `${answer.busy}. A commit now may take half-done files. Commit anyway?`,
          'Commit anyway',
          () => commit({ ...body, anyway: true }, done),
          'Wait',
          true,
        )
    })
  const sync = (path: 'fetch' | 'pull' | 'track', body: { rebase?: boolean } = {}) =>
    send<GitSynced>(path, body, answer => {
      // (a look: what is new shows by itself, in the counts)
      if (path === 'fetch') return setNote('Read again, as it is there now.')
      untick(projectId)
      setNote(answer.said || 'Done.')
    })
  // A push is of the branch and the commit the page showed, and each yes of what its question named: where one of them
  // is another by now the server sends nothing (`moved`), and it is asked anew, from the first question on.
  const push = (body: PushBody): void =>
    doing(
      () => api.post<GitSynced>(`/projects/${projectId}/git/push`, body).catch(moved),
      answer => {
        if (!answer.ask) {
          untick(projectId)
          return setNote(answer.said || 'Done.')
        }
        if (answer.ask === 'publish' && answer.there)
          return ask(
            `${answer.branch} does not follow ${answer.there}, though that is there. Follow it first? Push then goes to it.`,
            `Follow ${answer.there}`,
            () => sync('track'),
            'Not now',
          )
        const { branch, remote, to, head } = answer
        const yes = answer.ask === 'moved' ? {} : { [answer.ask]: true }
        ask(
          [answer.said, pushQuestion(answer)].filter(Boolean).join(' '),
          { publish: 'Publish', elsewhere: 'Push there', protected: `Push to ${to}`, moved: 'Push' }[answer.ask],
          () => push({ ...(answer.said ? {} : body), ...yes, branch, remote, to, head }),
          'Not now',
          true,
        )
      },
    )
  return {
    working: working > 0,
    /** A request for the Orchestrator, written into the chat's message box (`askOrchestrator`) - and said here. */
    askChat: (text: string) => {
      askOrchestrator(text)
      setSaid(null)
      setNote('Written into the chat’s message box. Nothing is sent until you send it.')
    },
    said,
    note,
    sync,
    /** Sends the branch as the page shows it, to the one it shows it to follow - or at `head`, the commit just made. */
    push: (head = git?.head) => push({ branch: git?.branch, head, upstream: git?.upstream }),
    stage,
    discard,
    commit,
    unstage: (paths: string[]) => doing(() => inPieces('unstage', paths, {})),
    bringBack: (id: string) => send(`discards/${id}/undo`),
    // Stashes: set aside (the new files too where asked), bring one back, drop one - each by the commit it is.
    stash: (untracked: boolean) => send<GitSynced>('stash', { untracked }, answer => setNote(answer.said || null)),
    stashApply: (sha: string, pop: boolean) =>
      // (git says the whole folder's state here: what it comes to is enough)
      send('stashes/apply', { sha, pop }, () => setNote(pop ? 'Brought back.' : 'Brought back, and kept here.')),
    stashDrop: (sha: string) => send('stashes/drop', { sha }),
    /** (`sha`: the commit shown - another one, made since, is not taken back in its place.) */
    undoCommit: () => send('commit/undo', git?.head ? { sha: git.head } : undefined),
  }
}

export type Actions = ReturnType<typeof useActions>

/** The stashes, read while the repository says there are some - newest first. */
export function useStashes(projectId: string, some: boolean, stamp: string) {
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

/** The paths that take these files out of the next commit: a renamed one by both its names. */
export function staged(entries: GitEntry[]): string[] {
  return entries.flatMap(one => (one.was ? [one.path, one.was] : [one.path]))
}

/**
 * What is done to the list as one: tick all but the secrets, untick all, throw all away (asked first).
 * `some`: `git` has not all of it (`shownOf`).
 */
export function changesOf(git: GitState, actions: Actions, ask: Ask, some = false) {
  const rest = unstaged(git)
  const toStage = rest.filter(one => !one.secret).map(one => one.path)
  const secrets = rest.filter(one => one.secret).map(one => one.path)
  return {
    rest,
    toStage,
    stageAll: () =>
      actions.stage(toStage, false, secrets.length ? `Left out, as it may hold a secret: ${names(secrets)}.` : ''),
    unstageAll: () => actions.unstage(staged(git.staged)),
    discardAll: () =>
      ask(
        `Throw away ${some ? 'the' : 'all'} ${rest.length} changes ${some ? 'shown ' : ''}that are not ticked? KOLONİ keeps what it can, to bring back.`,
        some ? 'Throw away the shown' : 'Throw all away',
        () => actions.discard(rest.map(one => one.path)),
        'Keep',
        true,
      ),
  }
}

export type Changes = ReturnType<typeof changesOf>

/** The repository as the list shows it while a file is looked for: what is done to all is done to these alone. */
export function shownOf(repo: Repo, paths: Set<string>): Repo {
  const only = (entries: GitEntry[]) => entries.filter(one => paths.has(one.path))
  const { staged, changed, untracked } = repo.git
  const git = { ...repo.git, staged: only(staged), changed: only(changed), untracked: only(untracked) }
  return { ...repo, git, changes: changesOf(git, repo.actions, repo.ask, true) }
}

/** The remotes the top bar's read of git names (`origin` too): what tells a remote's branch from a local one. */
export function useRemotes(projectId: string, git: GitState | null | undefined) {
  const top = useGit(projectId)
  const named = (top?.branches ?? []).filter(one => one.remote).map(one => one.name.split('/')[0])
  const followed = git?.upstream && !git.upstream_here ? [git.upstream.split('/')[0]] : []
  return [...new Set(['origin', ...named, ...followed])]
}

/** What both places are drawn from: git's state, what can be done with it, and the commit being written. */
export interface Repo {
  projectId: string
  git: GitState
  /** Moves with each read of git: an open diff, the commits and the stashes are read again with it. */
  stamp: string
  actions: Actions
  changes: Changes
  draft: Draft
  stashes: GitStash[]
  remotes: string[]
  ask: Ask
  reload: () => void
}
