import type { GitStash, GitState } from '../api/types'
import type { Entry } from './ScmMenu'
import { useScm, whyNot, type DraftWords } from './scm'
import type { Actions, Ask } from './SourceControl'

/** How a commit is made from the bar: as it is or amending the last one - and pushed once it is made. */
type How = { amend?: boolean; push?: boolean }

/** The amend's rule, in sight before it is chosen (the server holds to it) - and why it is off where it is broken. */
export const AMEND_RULE = 'Only while it is on no remote.'

/** Why the last commit cannot be amended now: the rule, where its upstream has it already; else as a commit. */
const amendWhy = (git: GitState, message: string) =>
  git.upstream && git.ahead === 0 ? AMEND_RULE : whyNot(git, message, true)

const NONE: DraftWords = { message: '', signoff: false, noHooks: false }

/** The choices ticked, in the words the main button and ⋯'s ways to commit say them: "signed off · no hooks". */
export const tickedWords = (draft: DraftWords) =>
  [draft.signoff && 'signed off', draft.noHooks && 'no hooks'].filter(Boolean).join(' · ')

/**
 * The message and the commit's two choices - sign-off and without the hooks: for every way of committing while they
 * are ticked - and the commit made with them. Kept in `useScm`, of this project, while the page is open: the bar closed
 * (in a narrow window a file's diff closes it) and opened again shows them. Once a commit is made the message is
 * emptied, the ticks stay; "and push" is the bar's own push, with its own questions (a "Not now" leaves the commit made).
 */
export function useDraft(projectId: string, actions: Actions) {
  const { message, signoff, noHooks } = useScm(s => (s.draft?.of === projectId ? s.draft : null)) ?? NONE
  const put = (part: Partial<DraftWords>) =>
    useScm.setState(s => ({ draft: { ...NONE, ...(s.draft?.of === projectId && s.draft), ...part, of: projectId } }))
  const commit = (how: How = {}) =>
    actions.commit({ message, amend: !!how.amend, signoff, hooks: !noHooks }, () => {
      // (only the message committed: one written since - the commit on its way, or the page in another project and
      // back - is not this commit's to empty)
      const now = useScm.getState().draft
      if (now?.of === projectId && now.message === message) put({ message: '' })
      if (how.push) actions.sync('push')
    })
  return {
    message,
    setMessage: (words: string) => put({ message: words }),
    signoff,
    setSignoff: (on: boolean) => put({ signoff: on }),
    noHooks,
    setNoHooks: (on: boolean) => put({ noHooks: on }),
    commit,
  }
}

export type Draft = ReturnType<typeof useDraft>

/** The ways to commit, each with why it cannot be made now - for ▾ beside the main button, and ⋯'s Commit. */
export function commitWays(git: GitState, actions: Actions, draft: Draft) {
  const why = whyNot(git, draft.message)
  // (what is ticked, under each way of committing: it is made so)
  const ticked = tickedWords(draft) || undefined
  return {
    commit: { name: 'Commit', why, ticked, act: () => draft.commit() } as Entry,
    push: { name: 'Commit and push', why, ticked, act: () => draft.commit({ push: true }) } as Entry,
    amend: {
      name: 'Amend the last commit',
      why: amendWhy(git, draft.message),
      rule: AMEND_RULE,
      ticked,
      act: () => draft.commit({ amend: true }),
    } as Entry,
    undo: {
      name: 'Undo the last commit',
      why: git.busy ?? undefined,
      rule: 'Its changes stay staged; only one on no remote.',
      act: actions.undoCommit,
    } as Entry,
    // (ticked: every commit made meanwhile)
    signoff: {
      name: 'Sign off (Signed-off-by)',
      checked: draft.signoff,
      act: () => draft.setSignoff(!draft.signoff),
    } as Entry,
    hooks: {
      name: "Skip the repository's commit hooks",
      checked: draft.noHooks,
      act: () => draft.setNoHooks(!draft.noHooks),
    } as Entry,
  }
}

/** Drop a stash - asked first: what it holds is gone for good. */
export function dropStash(one: GitStash, actions: Actions, ask: Ask) {
  ask(
    `Drop the stash “${one.message}”? What it holds is gone for good.`,
    'Drop it',
    () => actions.stashDrop(one.sha),
    'Keep',
  )
}
