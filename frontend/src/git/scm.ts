import { useEffect, useState } from 'react'
import { create } from 'zustand'
import { api, errorText } from '../api/client'
import type { GitEntry, GitState, GitStatus } from '../api/types'
import { since } from '../board/columns'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { keep, stored } from '../views/TwoPane'

const OPEN = 'koloni-scm-open'

/** The parts of the full page. */
export type Area = 'changes' | 'history' | 'branches' | 'back'

interface Scm {
  /** The small window beside the canvas: open or not - remembered on this machine, as a pane's width is. */
  open: boolean
  setOpen(open: boolean): void
  /** The full page, by the part of it shown; null: not open. While it is, the small window is not drawn. */
  page: Area | null
  /** What was chosen on the page last: the changed file whose lines are shown, a commit, a branch by its full name. */
  file: string | null
  commit: string | null
  branch: string | null
  /** The project's git as the page last read it (`GitStatus`): the button's count, the branches - and the project it is of. */
  git: GitStatus | null
  gitOf: string | null
  /** How many times that read was asked for again: as a picker or the branches open, after a click in Source control. */
  asked: number
  readAgain(): void
  /** How many branch pickers are open: while one is, git is read every few seconds. */
  watching: number
  /** New branch or Switch branch asked for from elsewhere: the page's branch picker opens (on New branch where `naming`), once each. */
  pickAsked: { n: number; naming: boolean } | null
  /** The commit being written, by its project - kept while KOLONİ is open: the same words in both places. */
  drafts: Record<string, DraftKept>
}

/**
 * The message - null: nothing was written, a merge's own stands in the box -, and how the commit is made: signed off,
 * without the repository's hooks - `amend`: the commit to be changed instead (its id).
 */
export interface DraftKept {
  message: string | null
  amend: string | null
  signoff: boolean
  noHooks: boolean
}

/** "Change the last commit" taken off: that commit is made, sent, or not the last one any more. */
export const untick = (projectId: string) =>
  useScm.setState(({ drafts }) =>
    drafts[projectId]?.amend == null
      ? {}
      : { drafts: { ...drafts, [projectId]: { ...drafts[projectId], amend: null } } },
  )

/** Source control's own store, of both its places: the app's is at its size. */
export const useScm = create<Scm>()(set => ({
  open: stored(OPEN, false, read => typeof read === 'boolean'),
  setOpen(open) {
    keep(OPEN, open)
    set({ open })
  },
  page: null,
  file: null,
  commit: null,
  branch: null,
  git: null,
  gitOf: null,
  asked: 0,
  readAgain: () => set(s => ({ asked: s.asked + 1 })),
  watching: 0,
  pickAsked: null,
  drafts: {},
}))

// What opened the full page, for the focus as it closes: the element, or - drawn anew by then - its `data-from`.
let opener: HTMLElement | null = null

/** The full page on one of its parts - Changes at a file, where one is named. */
export function showPage(page: Area, file?: string) {
  if (useScm.getState().page === null)
    opener = document.activeElement instanceof HTMLElement ? document.activeElement : null
  useScm.setState(file === undefined ? { page } : { page, file })
}

/** Back to the chat: the canvas as it was, the small window open or not as it was, the focus on what opened the page. */
export function leavePage() {
  if (useScm.getState().page === null) return
  useScm.setState({ page: null })
  requestAnimationFrame(() => {
    // (what opened in its place took the focus already)
    if (document.activeElement && document.activeElement !== document.body) return
    const again = Array.from(document.querySelectorAll<HTMLElement>('.scm [data-from]')).find(
      one => one.dataset.from === opener?.dataset.from,
    )
    const to = opener?.isConnected && opener !== document.body ? opener : again
    ;(to ?? document.querySelector<HTMLElement>('.scm-button'))?.focus()
  })
}

/** Where the small window lies over the canvas: theme/scm.css's `@media (max-width: 1199px)` line - keep the two in step. */
const OVER_THE_PAGE = '(max-width: 1199px)'

/**
 * Before Source control opens something on the canvas - the inspector, the Workspace, the chat: the small window closes
 * where it lies over it, the focus on the Changes button, not lost with the button pressed. From the full page, or
 * another page, the Canvas is asked for first (`OPEN_CANVAS`).
 */
export function makeWay(open: () => void) {
  if (window.matchMedia?.(OVER_THE_PAGE).matches) {
    useScm.getState().setOpen(false)
    document.querySelector<HTMLElement>('.scm-button')?.focus()
  }
  window.dispatchEvent(new Event(OPEN_CANVAS))
  open()
}

/**
 * A request for the Orchestrator, put into the message box of the open chat (after what is typed there) - yours to
 * change, and sent only when you send it.
 */
export function askOrchestrator(text: string) {
  makeWay(() => {})
  const state = useApp.getState()
  const key = state.conv?.conversation.id ?? `new in ${state.projectId ?? ''}`
  const was = state.drafts[key] ?? ''
  state.setDraft(key, `${was}${was && !was.endsWith('\n') ? '\n\n' : ''}${text}`)
  state.showChatTab('Chat', true)
  requestAnimationFrame(() => document.querySelector<HTMLTextAreaElement>('.composer-input')?.focus())
}

/** Why a commit - of what is ticked, or the last one changed (`amend`) - cannot be made now, in words; undefined where it can. */
export function whyNot(git: GitState, message: string, amend = false): string | undefined {
  if (git.under_way && git.under_way !== 'a merge') return underWay(git.under_way)
  if (git.conflicted.length > 0) return 'A file is still in conflict.'
  if (!git.identity) return 'Say who commits first.'
  if (!amend && git.staged.length === 0 && git.under_way !== 'a merge') return 'Tick the files the commit is to hold.'
  return message.trim() ? undefined : NO_MESSAGE
}

/** The one reason that is not said before the button is pressed: the message box is right over it. */
export const NO_MESSAGE = 'Write what the commit is about first.'

/** What git began and left open - a rebase, a cherry-pick -, which KOLONİ does not finish. */
export const underWay = (what: string) =>
  `${what.charAt(0).toUpperCase()}${what.slice(1)} is under way: finish or abort it with git.`

/** Asked of the app by what Source control opens on the canvas (the inspector, the Workspace, the chat): the Canvas shown. */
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
  if (switched) untick(projectId)
  useApp.setState(s => ({ gitBranch: branch, gitSwitches: s.gitSwitches + Number(switched) }))
  useScm.setState({ git: seen, gitOf: seen ? projectId : null })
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
/** "a1b2c3d · 2 h ago": a branch's last commit, short - its subject is on the full page, under Branches. */
const lastOf = (b: { sha: string | null; last_at: string | null }) =>
  line(b.sha, b.last_at && `${since(b.last_at)} ago`)

/**
 * The picker's rows: the branch the project is on, then the other local ones as git lists them. A remote's branch is
 * not here: nothing switches to one yet (it is under Branches on the full page, with Look at its files).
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

/** What is not staged: changed and untracked files together, by path, as git sorts them. */
export function unstaged(git: GitState): GitEntry[] {
  return [...git.changed, ...git.untracked].sort((a, b) => (a.path < b.path ? -1 : a.path > b.path ? 1 : 0))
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
 * path (letters and digits of any language, . _ / - and spaces; no letter that is not seen). A file can be named
 * anything: one named like an instruction is counted, not said.
 */
export function quotedNames(paths: string[]): string {
  // (`\p{M}`: macOS writes "ü" as u and its dots)
  if (!paths.every(path => /^(?:(?!\p{DI})[\p{L}\p{M}\p{N}_./ -]){1,200}$/u.test(path)))
    return paths.length === 1 ? '1 file' : `${paths.length} files`
  return names(paths.map(path => `"${path}"`))
}

/**
 * What there is to ask the Orchestrator of, by how the repository stands: each a sentence of yours for the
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
