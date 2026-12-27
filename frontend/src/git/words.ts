import type { GitCommitRow, GitEntry, GitState } from '../api/types'
import { underWay, unstaged } from './scm'

/** "1 file", "3 files". */
export const many = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`

/** Whether a file is in the next commit: all of its change, none of it, or some (staged, and changed again since). */
export type Tick = 'true' | 'false' | 'mixed'

/** One changed file of the folder, once - whatever lists git has it in - in words. */
export interface ChangedFile extends GitEntry {
  tick: Tick
  word: string
  tone: 'new' | 'changed' | 'deleted' | 'conflict'
}

const WORDS: Record<string, [word: string, tone: ChangedFile['tone']]> = {
  A: ['new', 'new'],
  '?': ['new', 'new'],
  C: ['new', 'new'],
  D: ['deleted', 'deleted'],
  R: ['renamed', 'changed'],
  U: ['in conflict', 'conflict'],
}
const wordOf = (letter: string) => WORDS[letter] ?? ['changed', 'changed']

/**
 * What changed in the folder, by path: git lists a file that is staged and changed again twice; here it is one, ticked in
 * part - said by what its staged half says, or that it is deleted now.
 */
export function filesOf(git: GitState): ChangedFile[] {
  const found = new Map<string, ChangedFile>()
  const add = (entry: GitEntry, tick: Tick) => {
    const [word, tone] = wordOf(entry.letter)
    found.set(entry.path, { ...entry, tick, word, tone })
  }
  for (const one of git.staged) add(one, 'true')
  for (const one of unstaged(git)) {
    const was = found.get(one.path)
    if (!was) add(one, 'false')
    else if (one.letter === 'D') add({ ...one, was: was.was }, 'mixed')
    else was.tick = 'mixed'
  }
  for (const one of git.conflicted) add(one, 'false')
  return [...found.values()].sort((a, b) => (a.path < b.path ? -1 : a.path > b.path ? 1 : 0))
}

/** What the page calls where a push goes: "GitHub", or the remote's own name. */
export const home = (git: GitState) => git.remote ?? 'a remote'

/** Where a pull brings from: that remote, the one it follows where pushes go to another - or the branch here it follows. */
export const from = (git: GitState) => (git.upstream_here && git.upstream) || (git.pulls_from ?? home(git))

/** The branch's upstream is set, and the remote has it no more (as last read). */
export const isGone = (git: GitState) => !!git.upstream && git.born && (git.ahead === null || git.behind === null)

/** A branch that follows another one of this computer: how the two stand. It says nothing of a remote. */
function besideHere(git: GitState): string {
  if (isGone(git)) return `It follows ${git.upstream}, a branch that is not on this computer any more.`
  const apart = [git.behind && `${git.behind} new there`, git.ahead && `${git.ahead} of yours not in it`]
  const said = apart.filter(Boolean).join(', ')
  return `It follows ${git.upstream}, a branch on this computer${said && `: ${said}`}.`
}

/** Where the branch stands to its remote, in one sentence - as git knows it here: nothing is fetched to say it. */
export function standing(git: GitState): string {
  if (!git.branch) return 'You are on no branch: you are looking at one commit.'
  if (!git.born) return 'No commit yet.'
  if (!git.upstream)
    return git.there ? `It does not follow ${git.there}, though that is there.` : 'Only on this computer.'
  if (git.upstream_here) return besideHere(git)
  return besideRemote(git)
}

/** A branch that follows one of a remote: what each has that the other has not, as last read. */
function besideRemote(git: GitState): string {
  const [ahead, behind] = [git.ahead ?? 0, git.behind ?? 0]
  if (isGone(git)) return `${git.upstream} is not on ${from(git)} any more.`
  if (ahead && behind) return `${behind} new on ${from(git)}, ${ahead} of yours not sent.`
  if (behind) return `${many(behind, 'new commit')} on ${from(git)}.`
  if (ahead) return `${many(ahead, 'commit')} not sent yet.`
  return `${from(git)} has everything you committed.`
}

/** The one big button: what is next. `why`: why it cannot be done now; `say`: what it will do; `form`: git's own words for it. */
export interface Main {
  act: 'commit' | 'amend' | 'finish' | 'rebase' | 'pull' | 'publish' | 'track' | 'push'
  label: string
  why?: string
  say?: string
  form?: string
}

/** Whether the big button makes a commit - a new one, the last one again, a merge's -, not a pull or a push. */
export const isCommit = ({ act }: Main) => act === 'commit' || act === 'amend' || act === 'finish'

/** git puts commits on top of others only over a folder with nothing uncommitted (new files may stay). */
export const TIDY_FIRST = 'Commit or set aside your changed files first: git does this only in a tidy folder.'
export const PULL_FIRST = 'There are new commits there: pull them first.'

/** Why what moves files waits: an agent at work in the project, a Take in that waits. */
export const busyWhy = (git: GitState) => (git.busy ? `${git.busy}: this waits for it.` : undefined)

/** Why the branch's commits cannot be put on top of the remote's now. */
export const rebaseWhy = (git: GitState) =>
  busyWhy(git) ?? (git.staged.length + git.changed.length > 0 ? TIDY_FIRST : undefined)

/** What is next where the branch has a remote's to follow already: new commits there, yours to send, or both. */
function apart(git: GitState): Main | undefined {
  const [ahead, behind] = [git.ahead ?? 0, git.behind ?? 0]
  if (ahead && behind)
    return {
      act: 'rebase',
      label: `Pull ${behind}, then put yours on top`,
      say: `You and ${from(git)} both have new commits. Yours are put after theirs. If they do not fit, everything goes back as it was.`,
      form: 'git pull --rebase',
      why: rebaseWhy(git),
    }
  if (behind)
    return {
      act: 'pull',
      label: `Pull ${many(behind, 'commit')}`,
      say: `Brings what is new on ${from(git)}. If one of your changed files is in its way, git stops and nothing moves.`,
      form: 'git pull --ff-only',
      why: busyWhy(git),
    }
  // (a branch here is pushed to by nothing)
  if (ahead && !git.upstream_here)
    return {
      act: 'push',
      label: `Push ${many(ahead, 'commit')}`,
      say: `Sends ${ahead === 1 ? 'it' : 'them'} to ${git.pulls_from ? home(git) : git.upstream}. Nothing is forced.`,
      form: 'git push',
    }
  return undefined
}

/** What is next where nothing is ticked: what the branch and its remote have apart, or that it has none; undefined: nothing. */
function sending(git: GitState): Main | undefined {
  if (!git.branch || !git.born) return undefined
  const next = git.upstream ? apart(git) : undefined
  if (next || (git.upstream && !git.upstream_here)) return next
  if (git.there)
    return {
      act: 'track',
      label: `Follow ${git.there}`,
      say: `${git.there} is there, and this branch does not follow it yet. Nothing is sent; Pull and Push go by it then.`,
      form: `git branch --set-upstream-to=${git.there}`,
    }
  if (git.remotes)
    return {
      act: 'publish',
      label: 'Publish this branch',
      say: git.upstream_here
        ? `It follows ${git.upstream}, a branch on this computer. Publishing puts it on a remote.`
        : `It is only on this computer. Publishing puts it on ${home(git)}.`,
      form: 'git push -u',
    }
  return undefined
}

/** The big button of both places, by how the repository stands. `amend`: the last commit is to be changed instead. */
export function mainOf(git: GitState, amend = false): Main {
  const ticked = git.staged.length
  // (a rebase or the like: git's own to finish)
  if (git.under_way && git.under_way !== 'a merge')
    return { act: 'commit', label: 'Commit', why: underWay(git.under_way) }
  if (git.conflicted.length > 0 || git.under_way === 'a merge')
    return {
      act: 'finish',
      // (a stash brought back can conflict too: no merge to finish, only files to settle)
      label: git.under_way ? 'Finish the merge' : 'Commit',
      form: 'git commit',
      why: git.conflicted.length > 0 ? `${many(git.conflicted.length, 'file')} still in conflict.` : undefined,
    }
  if (amend)
    return {
      act: 'amend',
      label: ticked ? `Change the last commit, with ${many(ticked, 'file')}` : 'Change the last commit',
      form: 'git commit --amend',
    }
  if (ticked) return { act: 'commit', label: `Commit ${many(ticked, 'file')}`, form: 'git commit' }
  return (
    sending(git) ?? {
      act: 'commit',
      label: 'Commit',
      why:
        git.changed.length + git.untracked.length > 0
          ? 'Tick the files the commit is to hold.'
          : 'Nothing changed: there is nothing to commit.',
    }
  )
}

/** Push beside the big button, while commits wait to be sent and it is not the big one itself: how many, and why it waits. */
export function pushBeside(git: GitState, main: Main): { n: number; why?: string } | null {
  if (!git.ahead || git.upstream_here || main.act === 'push') return null
  return { n: git.ahead, why: git.behind ? PULL_FIRST : undefined }
}

/** The next step in one sentence, under the strip. */
export function nextStep(git: GitState, main: Main, message: string): string {
  const n = git.conflicted.length
  if (git.under_way && git.under_way !== 'a merge') return underWay(git.under_way)
  if (n > 0) return `Next: settle ${many(n, 'file')} in conflict.`
  if (main.act === 'finish') return 'Everything is settled. Next: finish the merge.'
  if (!isCommit(main)) return main.say ?? ''
  if (main.act === 'amend')
    return message.trim() ? 'Next: change the last commit.' : 'Next: say what the last commit is about.'
  if (git.staged.length > 0)
    return message.trim() ? 'Next: commit what is ticked.' : 'Next: say what the commit is about.'
  if (git.changed.length + git.untracked.length > 0) return 'Next: tick what goes in the commit.'
  return settled(git)
}

/** Nothing is left to do here: what is so. */
function settled(git: GitState): string {
  if (!git.born) return 'Nothing is here to commit yet.'
  if (git.upstream_here) return 'Everything is committed.'
  if (isGone(git))
    return `${git.upstream} is not on ${from(git)} any more. Push, under All commands, would put it there again.`
  return git.upstream ? `Everything is committed, and ${from(git)} has it.` : 'Everything is committed.'
}

/** One of the strip's four places. `n`: how many wait there (null: not known); `full`: filled, as something is on its way there. */
export interface Station {
  key: 'folder' | 'next' | 'committed' | 'sent'
  title: string
  n: number | null
  said: string
  full: boolean
}

/** Why it is not known how many commits wait to be sent. */
function noWhere(git: GitState): string {
  if (!git.branch) return 'you are on no branch'
  if (!git.remotes) return 'there is nowhere to send to'
  if (git.upstream_here) return 'the branch follows no remote'
  return git.upstream ? 'its branch there is gone' : 'the branch follows none there yet'
}

/** What is on its way to the remote: how many commits wait there - null where the branch follows none, so it is not known. */
function committed(git: GitState): Station {
  const follows = !!git.upstream && !git.upstream_here && !isGone(git)
  const n = follows ? (git.ahead ?? 0) : null
  return {
    key: 'committed',
    title: 'Committed, not sent',
    n,
    said: n === null ? noWhere(git) : n ? 'only on this computer' : 'nothing waits',
    full: !!n,
  }
}

/** The remote's end of the way: what is new there, or what the branch follows. */
function sent(git: GitState): Station {
  if (git.upstream_here)
    return {
      key: 'sent',
      n: null,
      full: false,
      title: 'On no remote',
      said: `it follows ${git.upstream}, a branch on this computer`,
    }
  if (git.upstream && !isGone(git))
    return {
      key: 'sent',
      n: git.behind || null,
      title: `On ${from(git)}`,
      said: git.behind ? `${many(git.behind, 'new commit')} there` : git.upstream,
      full: !git.behind && !git.ahead,
    }
  return sentNowhere(git)
}

/** ... where the branch follows none that is there. */
function sentNowhere(git: GitState): Station {
  const base = { key: 'sent' as const, n: null, full: false }
  const title = git.remote ? `Not on ${git.upstream ? from(git) : git.remote}` : 'Not sent anywhere'
  if (git.upstream) return { ...base, title, said: `${git.upstream} is gone there` }
  if (git.there) return { ...base, title: `On ${from(git)}`, said: `${git.there}, not followed yet` }
  if (!git.branch) return { ...base, title, said: 'you are on no branch' }
  return { ...base, title, said: git.remotes ? 'nothing was sent yet' : 'the repository has no remote' }
}

/** The way a change goes: in your folder, in the next commit, committed and not sent, on the remote. */
export function stations(git: GitState): Station[] {
  const [files, ticked, clash] = [filesOf(git).length, git.staged.length, git.conflicted.length]
  const changed = files ? `${many(files, 'file')} changed` : 'as the last commit has it'
  return [
    { key: 'folder', title: 'In your folder', n: files, said: clash ? `${clash} in conflict` : changed, full: false },
    {
      key: 'next',
      title: 'In the next commit',
      n: ticked,
      said: ticked ? `of ${many(files, 'file')}` : 'nothing ticked',
      full: ticked > 0,
    },
    committed(git),
    sent(git),
  ]
}

/** The files of the page's list under the chat that changed them last, as KOLONİ's record has it; under null, those of no agent. */
export function byChat(files: ChangedFile[]): { chat: string | null; agents: string[]; files: ChangedFile[] }[] {
  const groups = new Map<string | null, ChangedFile[]>()
  for (const one of files) {
    const chat = one.by?.conversation_id ?? null
    const group = groups.get(chat)
    if (group) group.push(one)
    else groups.set(chat, [one])
  }
  return [...groups]
    .sort(([a], [b]) => Number(a === null) - Number(b === null))
    .map(([chat, files]) => ({
      chat,
      agents: [...new Set(files.flatMap(one => (one.by ? [one.by.agent] : [])))],
      files,
    }))
}

/**
 * The commits of the list that are not sent: the first `ahead` ones that the upstream's tip does not reach - told only
 * where that tip is in the list, and a remote's; else nothing is marked (null).
 */
export function notSent(commits: GitCommitRow[], git: GitState): Set<string> | null {
  if (git.upstream_here) return null
  if (!git.ahead) return git.ahead === 0 ? new Set() : null
  const tip = commits.find(one => one.refs.includes(git.upstream ?? ''))
  if (!tip) return null
  const parents = new Map(commits.map(one => [one.sha, one.parents]))
  const sent = new Set<string>()
  const left = [tip.sha]
  for (let sha = left.pop(); sha; sha = left.pop())
    if (!sent.has(sha)) {
      sent.add(sha)
      left.push(...(parents.get(sha) ?? []))
    }
  const waiting = commits.map(one => one.sha).filter(sha => !sent.has(sha))
  return waiting.length === git.ahead ? new Set(waiting) : null
}
