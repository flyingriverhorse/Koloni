import type { GitStash, GitState } from '../api/types'
import type { Actions, Ask } from './repo'
import { useScm, whyNot, type DraftWords } from './scm'
import { busyWhy, home, mainOf, rebaseWhy, type Main } from './words'

const NONE: DraftWords = { message: '', amend: false, signoff: false, noHooks: false }

/** Why the last commit cannot be changed or undone: the remote has it already; undefined where it may be (the server holds to it). */
export const sentWhy = (git: GitState) =>
  git.born ? (git.upstream && git.ahead === 0 ? `${home(git)} has it already.` : undefined) : 'No commit yet.'

/** The choices ticked, in words, for under the main button: "Signed off, no hooks." */
export function tickedWords({ signoff, noHooks }: DraftWords): string {
  if (signoff) return noHooks ? 'Signed off, no hooks.' : 'Signed off.'
  return noHooks ? 'No hooks.' : ''
}

/**
 * The message and how the commit is made, of this project, and the commit made so. Kept in `useScm` while KOLONİ is
 * open: the same in both places, and as the project is left and come back to. Once a commit is made the message is
 * emptied and "change the last one" unticked, the other two stay; "and push" is a push of its own, with its own
 * questions (a "Not now" leaves the commit made).
 */
export function useDraft(projectId: string, git: GitState | null | undefined, actions: Actions) {
  const kept = useScm(s => s.drafts[projectId]) ?? NONE
  // (asked for, and sent since: a commit of its own then, as the button says)
  const words = { ...kept, amend: kept.amend && !!git && !sentWhy(git) }
  const put = (part: Partial<DraftWords>) =>
    useScm.setState(s => ({ drafts: { ...s.drafts, [projectId]: { ...NONE, ...s.drafts[projectId], ...part } } }))
  const { message, amend, signoff, noHooks } = words
  const commit = (push = false) =>
    actions.commit({ message, amend, signoff, hooks: !noHooks }, () => {
      // (only the message committed: one written since - the commit on its way - is not this commit's to empty)
      if (useScm.getState().drafts[projectId]?.message === message) put({ message: '' })
      put({ amend: false })
      if (push) actions.sync('push')
    })
  return { words, put, commit }
}

export type Draft = ReturnType<typeof useDraft>

/** The big button, as the draft makes it. */
export const mainFor = (git: GitState, draft: Draft): Main => mainOf(git, draft.words.amend)

/** What pressing the big button does, by what is next. */
export function press(main: Main, actions: Actions, draft: Draft) {
  if (main.act === 'commit' || main.act === 'finish') draft.commit()
  else if (main.act === 'rebase') actions.sync('pull', { rebase: true })
  else if (main.act === 'pull' || main.act === 'track') actions.sync(main.act)
  else actions.sync('push')
}

/** Why a plain pull cannot be made now. */
export function pullWhy(git: GitState): string | undefined {
  if (!git.branch) return 'You are on no branch.'
  if (!git.upstream)
    return git.there ? `The branch does not follow ${git.there} yet.` : 'The branch is on no remote yet.'
  return busyWhy(git)
}

/** Why yours cannot be put on top of what is there now. */
export const onTopWhy = (git: GitState) =>
  pullWhy(git) ??
  (git.ahead && git.behind ? rebaseWhy(git) : 'Only one side has new commits: a plain pull or push does it.')

/** Why a commit cannot be made now, as the draft has it. */
export const commitWhy = (git: GitState, draft: Draft) => whyNot(git, draft.words.message, draft.words.amend)

/** Delete what was set aside - asked first: what it holds is gone for good. */
export function dropStash(one: GitStash, actions: Actions, ask: Ask) {
  ask(
    `Delete “${one.message}”? What it holds is nowhere else, and gone for good.`,
    'Delete it',
    () => actions.stashDrop(one.sha),
    'Keep it',
  )
}
