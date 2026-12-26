import { useEffect, useState } from 'react'
import { create } from 'zustand'
import { api, errorText } from '../api/client'
import type { GitEntry, GitState, GitStatus } from '../api/types'
import { since } from '../board/columns'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { keep, stored } from '../views/TwoPane'

const OPEN = 'koloni-scm-open'
const REPOS = 'koloni-scm-repos'

interface Scm {
  open: boolean
  setOpen(open: boolean): void
  /** The projects git last read as repositories, remembered on this machine: their strip - and the bar, left open -
   *  are drawn from the page's first paint, before git answers. */
  repos: string[]
  /** The project's git as the top bar last read it (`GitStatus`): the strip's count, the picker's branches, the bar's
   *  sections on where the work is - and the project it is of. */
  git: GitStatus | null
  gitOf: string | null
  /** How many times that read was asked for again: as a picker or a section opens, after a click in the bar. */
  asked: number
  readAgain(): void
  /** How many branch pickers are open: while one is, git is read every few seconds. */
  watching: number
  /** "Show git" asked for the bar: its heading takes the focus as it is drawn (or at once, open already). */
  focusAsked: boolean
  /** The file whose diff the bar opened in the Workspace (`SCM_DIFF`), until it is closed there or has none left. */
  diff: ScmDiff | null
  /** The bar's file lists folded, by their names - while the page is open. */
  folded: Record<string, boolean>
  /** ⋯'s New branch… or Switch to…: the bar's branch picker opens (on New branch where `naming`), once each. */
  pickAsked: { n: number; naming: boolean } | null
  /** The commit being written, of one project (`of`) - kept while the page is open, the bar closed and opened again. */
  draft: ({ of: string } & DraftWords) | null
}

/** The message and the commit's two choices: sign-off, and without the repository's hooks. */
export interface DraftWords {
  message: string
  signoff: boolean
  noHooks: boolean
}

/** What a diff of the bar shows: what is staged of a file, what is not staged yet, or a commit of the Graph - and in words. */
export type Side = 'staged' | 'worktree' | 'commit'
export const SIDE_WORDS: Record<Side, string> = { staged: 'Staged', worktree: 'Changes', commit: 'Commit' }

/**
 * A diff the bar opened: a file's path, its side, the last agent on record of changing it (as its row says) - or a
 * commit, its whole id the path, and its subject.
 */
export interface ScmDiff {
  path: string
  side: Side
  by: GitEntry['by']
  subject?: string
}

/** A diff's name: its file's path, or the commit's short id. */
export const diffName = (diff: ScmDiff) => (diff.side === 'commit' ? diff.path.slice(0, 7) : diff.path)

/** The Workspace's tab of the bar's diff: one, the file clicked last - as an editor's preview tab is. */
export const SCM_DIFF = 'scm:diff'

/**
 * Whether the Source Control bar is open - remembered on this machine, as a pane's width is - and the project's git
 * as the top bar reads it, for the bar and its strip. A store of its own: the app's is at its size.
 */
export const useScm = create<Scm>()(set => ({
  open: stored(OPEN, false, read => typeof read === 'boolean'),
  setOpen(open) {
    keep(OPEN, open)
    set({ open })
  },
  repos: stored(REPOS, [], read => Array.isArray(read) && read.every(one => typeof one === 'string')),
  git: null,
  gitOf: null,
  asked: 0,
  readAgain: () => set(s => ({ asked: s.asked + 1 })),
  watching: 0,
  focusAsked: false,
  diff: null,
  folded: {},
  pickAsked: null,
  draft: null,
}))

/** Where the bar lies over the page: theme/scm.css's `@media (max-width: 1199px)` line - keep the two in step. */
const OVER_THE_PAGE = '(max-width: 1199px)'

/**
 * Before the bar opens something on the canvas - the inspector, the Workspace: where the bar lies over the page, it
 * closes first, or what it opened would be under it (the inspector lies there too) - the focus on the strip's button,
 * as a panel gives it back to what opened it (`usePanel`), not lost with the button pressed.
 * The inspector and the Workspace are the canvas's: from another page the Canvas is asked for first (`OPEN_CANVAS`).
 */
export function makeWay(open: () => void) {
  if (window.matchMedia?.(OVER_THE_PAGE).matches) {
    useScm.getState().setOpen(false)
    document.querySelector<HTMLElement>('.scm-strip button')?.focus()
  }
  window.dispatchEvent(new Event(OPEN_CANVAS))
  open()
}

/** A diff of the bar's opened in the Workspace on the canvas (`SCM_DIFF`) - the bar closed first where it lies over the page. */
export const openDiff = (diff: ScmDiff) =>
  makeWay(() => {
    useScm.setState({ diff })
    useApp.getState().openFiles(SCM_DIFF)
  })

/**
 * A request for the Orchestrator, put into the message box of the open chat (after what is typed there) - yours to
 * change, and sent only when you send it.
 */
export function askOrchestrator(text: string) {
  const state = useApp.getState()
  const key = state.conv?.conversation.id ?? `new in ${state.projectId ?? ''}`
  const was = state.drafts[key] ?? ''
  state.setDraft(key, `${was}${was && !was.endsWith('\n') ? '\n\n' : ''}${text}`)
  state.showChatTab('Chat', true)
  requestAnimationFrame(() => document.querySelector<HTMLTextAreaElement>('.composer-input')?.focus())
}

/**
 * The bar's diff closed - its ✕, or the Workspace closed under it: the focus back on its row while the bar is open;
 * `else`: where it is not, on the strip's button (what it was on is gone).
 */
export function closeDiff(orElse = false) {
  const was = useScm.getState().diff
  if (!was) return
  useScm.setState({ diff: null })
  const key = `${was.side}:${was.path}`
  // (after the Workspace gave the focus back to its own button: `ChatPanel`'s close)
  requestAnimationFrame(() => {
    const row = Array.from(document.querySelectorAll<HTMLElement>('.scm [data-diff]')).find(
      one => one.dataset.diff === key,
    )
    ;(row ?? (orElse ? document.querySelector<HTMLElement>('.scm-strip button') : null))?.focus()
  })
}

/** After a read of git: the bar's diff is closed where its file has nothing left on that side (staged, committed, discarded). */
export function keepDiff(git: GitState) {
  const open = useScm.getState().diff
  if (open?.side === 'commit') return
  const list = open?.side === 'staged' ? git.staged : unstaged(git)
  if (open && !list.some(one => one.path === open.path)) useScm.setState({ diff: null })
}

/** Why the main button is Commit, off, where nothing staged can be synced - said under it. */
export const OFF_WHY = {
  // (a pull steps forward only: git refuses histories that parted, and the push would never be sent)
  parted: "Your commits and the remote's have parted: ⋯ › Pull (rebase), then push.",
}

/**
 * The main button under the message box: Commit what is staged (or a merge whose conflicts are resolved); with nothing
 * staged, Sync where the branch is ahead of its upstream or behind it - one of the two; both: the histories `parted`
 * -, Publish where it has no upstream and the repository a remote (none: a repository of its own, nothing said of it);
 * else Commit, off.
 */
export function mainOf(git: GitState): 'commit' | 'sync' | 'publish' | keyof typeof OFF_WHY {
  if (git.staged.length > 0 || git.under_way === 'a merge') return 'commit'
  const apart = git.branch && git.upstream ? [git.ahead, git.behind].filter(Boolean).length : 0
  if (apart > 0) return apart === 1 ? 'sync' : 'parted'
  if (!git.branch || git.upstream || !git.born) return 'commit'
  return git.remotes ? 'publish' : 'commit'
}

/** Why a commit - an amend, with `amend` - cannot be made now, in words; undefined where it can. */
export function whyNot(git: GitState, message: string, amend = false): string | undefined {
  if (!git.identity) return 'Say who commits first.'
  if (!amend && git.staged.length === 0 && git.under_way !== 'a merge') return 'Stage what the commit is to hold first.'
  return message.trim() ? undefined : 'Write the message first.'
}

/** Asked of the app by what the bar opens on the canvas (the inspector, the Workspace): the Canvas page shown. */
export const OPEN_CANVAS = 'koloni:open-canvas'

/** The top bar's read of git, of this project alone: another project's, read before this one's answered, is none. */
export const useGit = (projectId: string) => useScm(s => (s.gitOf === projectId ? s.git : null))

// The branch last read, of which project: only another one after it, in the same project, is a switch - not the first
// read, nor the same after a failed one.
let known: { projectId: string; branch: string } | null = null

/** What git answered for a project - a read, or a switch: shown, and the app told its branch (and that it switched). */
export function take(projectId: string, seen: GitStatus | null) {
  const branch = seen?.branch ?? null
  const switched = branch !== null && known?.projectId === projectId && branch !== known.branch
  if (branch !== null) known = { projectId, branch }
  useApp.setState(s => ({ gitBranch: branch, gitSwitches: s.gitSwitches + Number(switched) }))
  // (a read with no answer - git too slow, the server not reached - forgets it too: its strip waits for the next one)
  const repos = [...useScm.getState().repos.filter(one => one !== projectId), ...(seen ? [projectId] : [])]
  keep(REPOS, repos)
  useScm.setState({ git: seen, gitOf: seen ? projectId : null, repos })
}

/** The top bar's git went (no project): nothing is shown, and the next read is a first one. */
export function forget() {
  known = null
  useScm.setState({ git: null, gitOf: null })
}

/** While `on` - a branch picker open: git is read as it opens, and again a few seconds after each answer. */
export function useWatch(on: boolean) {
  useEffect(() => {
    if (!on) return
    useScm.setState(s => ({ watching: s.watching + 1, asked: s.asked + 1 }))
    return () => useScm.setState(s => ({ watching: s.watching - 1 }))
  }, [on])
}

/**
 * Switches the project to a branch, or makes one where it stands (`isNew`) and goes onto it - only while the server
 * says nothing holds the project there (`switch_blocked`: a turn at work, a Take in, files not committed). What it
 * answers is git read anew; `done` is called once it went well, and why it did not is `refused`.
 */
export function useSwitch(projectId: string) {
  const [switching, setSwitching] = useState(false)
  const [refused, setRefused] = useState<string | null>(null)
  const switchTo = (name: string, isNew = false, done?: () => void) => {
    setSwitching(true)
    setRefused(null)
    api
      .post<GitStatus | null>(`/projects/${projectId}/git/switch`, { name, new: isNew })
      .then(
        seen => {
          // (the Workspace is made anew on the branch read here: `gitSwitches`, its key)
          take(projectId, seen)
          // (a read asked for before the switch, still on its way, would put the old branch back: it is dropped, and
          // git read again)
          useScm.getState().readAgain()
          done?.()
        },
        error => setRefused(errorText(error)),
      )
      .finally(() => setSwitching(false))
  }
  return { switching, refused, switchTo }
}

/** A row of the picker: a local branch, whether the project is on it, the note at its right, why it cannot be switched to. */
export interface PickRow {
  name: string
  here: boolean
  note: string
  why: string | null
}

const line = (...parts: (string | number | null | false | undefined)[]) => parts.filter(Boolean).join(' · ')
/** "a1b2c3d · 2 h ago": a branch's last commit, short - its subject is in the bar, under Branches. */
const lastOf = (b: { sha: string | null; last_at: string | null }) =>
  line(b.sha, b.last_at && `${since(b.last_at)} ago`)

/**
 * The picker's rows: the branch the project is on, then the other local ones as git lists them. A remote's branch is
 * not here: nothing switches to one yet (it is under Branches in the bar, with Look).
 */
export function pickRows(git: GitStatus): PickRow[] {
  const rows: PickRow[] = []
  if (git.branch)
    rows.push({
      name: git.branch,
      here: true,
      note: line(git.current && lastOf(git.current), git.changed > 0 && `${git.changed} changed`),
      why: null,
    })
  for (const b of git.branches)
    if (!b.remote)
      rows.push({
        name: b.name,
        here: false,
        note: b.worktree ? 'open in its own folder' : line(b.ahead && `${b.ahead} ahead`, lastOf(b)),
        why: b.worktree ? `open in its own folder ${b.worktree}: git switches to it only there` : git.switch_blocked,
      })
  return rows
}

/** The lists of the bar: what the next commit holds, what is in conflict, and the rest (changed and new files together). */
export type ScmList = 'staged' | 'conflicted' | 'unstaged'

/** What is not staged: changed and untracked files together, by path, as git sorts them. */
export function unstaged(git: GitState): GitEntry[] {
  return [...git.changed, ...git.untracked].sort((a, b) => (a.path < b.path ? -1 : a.path > b.path ? 1 : 0))
}

/** How many files the bar lists (one that is staged and changed again counts in both lists, as it is shown in both). */
export function listed(git: GitState): number {
  return git.staged.length + git.changed.length + git.untracked.length + git.conflicted.length
}

const WORDS: Record<string, [letter: string, words: string, tone: 'ok' | 'warn' | 'del' | 'new']> = {
  M: ['M', 'modified', 'warn'],
  T: ['M', 'its kind changed', 'warn'],
  A: ['A', 'added', 'ok'],
  D: ['D', 'deleted', 'del'],
  R: ['R', 'renamed', 'ok'],
  C: ['C', 'copied', 'ok'],
  '?': ['U', 'untracked: new, not in git yet', 'new'],
  U: ['!', 'in conflict', 'del'],
}

/** git's letter for a file as the bar shows it - a new file U, as editors have it, one in conflict "!" - and in words. */
export function letterOf(entry: GitEntry): { letter: string; words: string; tone: string } {
  const [letter, words, tone] = WORDS[entry.letter] ?? [entry.letter, 'changed', 'warn']
  return { letter, words, tone }
}

/** "↑2 ↓0 · origin/main" - how far the branch is from its upstream as git knows here; nothing is fetched to say it. */
export function upstreamLine(git: GitState): string {
  if (!git.upstream && git.there) return `tracks no branch (${git.there} is there)`
  if (!git.upstream) return git.branch ? 'not on a remote yet' : ''
  if (!git.born) return `${git.upstream} (no commit yet)`
  return git.ahead === null || git.behind === null
    ? `${git.upstream} (gone)`
    : `↑${git.ahead} ↓${git.behind} · ${git.upstream}`
}

/** A few paths in a sentence: the first three by name, the rest counted. */
export function names(paths: string[]): string {
  const shown = paths.slice(0, 3).join(', ')
  return paths.length > 3 ? `${shown} and ${paths.length - 3} more` : shown
}

/**
 * When to read git again for a chat: a turn of it ended, or what reaches the project moved - a take in, an Undo, a
 * commit (as the top bar's git reads again: `GitStatus`).
 */
export function movedKey(conv: ConvState | null): string {
  if (!conv) return ''
  return [
    ...conv.runs.filter(r => r.ended_at).map(r => r.id),
    ...conv.merges.map(m => m.status + (m.commit?.state ?? '')),
    ...conv.fileChanges.filter(c => c.status === 'applied' || c.status === 'reverted').map(c => c.id + c.status),
  ].join()
}

/**
 * File names for a sentence the user sends as their own: each in quotes - and only where every one is a plain
 * path (letters, digits, . _ / - and spaces). A file can be named anything: one named like an instruction is
 * counted, not said.
 */
export function quotedNames(paths: string[]): string {
  if (!paths.every(path => /^[\w./ -]{1,200}$/.test(path)))
    return paths.length === 1 ? '1 file' : `${paths.length} files`
  return names(paths.map(path => `"${path}"`))
}

/**
 * What the bar offers to ask the Orchestrator of, by how the repository stands: each a sentence of yours for the
 * message box - nothing is sent until you send it, and the Orchestrator does it with its git tool, held as a command is.
 */
export function requests(git: GitState): { label: string; text: string }[] {
  const changed = git.staged.length + git.changed.length + git.untracked.length
  const found: { label: string; text: string }[] = []
  if (git.conflicted.length > 0)
    found.push({
      label: 'Resolve the conflict',
      text: `${git.under_way ?? 'A merge'} is under way and ${quotedNames(git.conflicted.map(one => one.path))} ${git.conflicted.length === 1 ? 'is' : 'are'} in conflict. Resolve ${git.conflicted.length === 1 ? 'it' : 'them'}, tell me what you chose, and stage what you resolved.`,
    })
  if (git.staged.length > 0)
    found.push({
      label: 'Write the commit message',
      text: 'Look at what is staged and commit it with your git tool, with a message that says what it does and why.',
    })
  if (changed > 1)
    found.push({
      label: 'Split into small commits',
      text: 'Split what changed into small commits that each do one thing: stage and commit them one by one with your git tool, each with its own message.',
    })
  if (git.branch && (git.ahead || !git.upstream))
    found.push({
      label: 'Review before I push',
      text: `Review what a push of ${git.branch} would send${git.upstream ? ` (the commits ahead of ${git.upstream})` : ''}: anything wrong, missing or that should not leave this machine? Do not push.`,
    })
  return found
}
