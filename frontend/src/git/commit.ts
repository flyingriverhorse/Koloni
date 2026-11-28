import { useState } from 'react'
import type { GitStash, GitState } from '../api/types'
import type { Entry } from './ScmMenu'
import { whyNot } from './scm'
import type { Actions, Ask } from './SourceControl'

/** How a commit is made from the bar: as it is or amending the last one - and pushed once it is made. */
type How = { amend?: boolean; push?: boolean }

/** The amend's rule, in sight before it is chosen (the server holds to it) - and why it is off where it is broken. */
export const AMEND_RULE = 'Only while it is on no remote.'

/** Why the last commit cannot be amended now: the rule, where its upstream has it already; else as a commit. */
const amendWhy = (git: GitState, message: string) =>
  git.upstream && git.ahead === 0 ? AMEND_RULE : whyNot(git, message, true)

/**
 * The message and the commit's two choices - sign-off and without the hooks: for every way of committing while they
 * are ticked, as long as the bar is open (as before) - and the commit made with them; once made, the message is
 * emptied, and "and push" is the bar's own push, with its own questions (a "Not now" leaves the commit made).
 */
export function useDraft(actions: Actions) {
  const [message, setMessage] = useState('')
  const [signoff, setSignoff] = useState(false)
  const [noHooks, setNoHooks] = useState(false)
  const commit = (how: How = {}) =>
    actions.commit({ message, amend: !!how.amend, signoff, hooks: !noHooks }, () => {
      setMessage('')
      if (how.push) actions.sync('push')
    })
  return { message, setMessage, signoff, setSignoff, noHooks, setNoHooks, commit }
}

export type Draft = ReturnType<typeof useDraft>

/** The ways to commit, each with why it cannot be made now - for ▾ beside the main button, and ⋯'s Commit. */
export function commitWays(git: GitState, actions: Actions, draft: Draft) {
  const why = whyNot(git, draft.message)
  return {
    commit: { name: 'Commit', why, act: () => draft.commit() } as Entry,
    push: { name: 'Commit and push', why, act: () => draft.commit({ push: true }) } as Entry,
    amend: {
      name: 'Amend the last commit',
      why: amendWhy(git, draft.message),
      rule: AMEND_RULE,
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
