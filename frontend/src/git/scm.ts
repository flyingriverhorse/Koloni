import { create } from 'zustand'
import type { GitEntry, GitState } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { keep, stored } from '../views/TwoPane'

const OPEN = 'koloni-scm-open'

/**
 * Whether the Source Control bar is open - remembered on this machine, as a pane's width is. A store of its own: the
 * app's is at its size.
 */
export const useScm = create<{ open: boolean; setOpen(open: boolean): void }>()(set => ({
  open: stored(OPEN, false, read => typeof read === 'boolean'),
  setOpen(open) {
    keep(OPEN, open)
    set({ open })
  },
}))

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
