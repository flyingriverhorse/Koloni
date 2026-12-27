import { useEffect } from 'react'
import type { GitStash, GitState } from '../api/types'
import type { Actions, Ask } from './repo'
import { untick, useScm, whyNot, type DraftKept } from './scm'
import { busyWhy, from, isCommit, mainOf, rebaseWhy, type Main } from './words'

const NONE: DraftKept = { message: null, amend: null, signoff: false, noHooks: false }

/** Why the last commit cannot be changed or undone: the remote has it already; undefined where it may be (the server holds to it). */
export const sentWhy = (git: GitState) =>
  git.born
    ? git.upstream && !git.upstream_here && git.ahead === 0
      ? `${from(git)} has it already.`
      : undefined
    : 'No commit yet.'

/** Why the last commit cannot be changed instead of a new one made. */
export const amendWhy = (git: GitState) =>
  sentWhy(git) ?? (git.under_way ? `Finish ${git.under_way} first.` : undefined)

/** The choices ticked, in words, for under the main button: "Signed off, no hooks." */
export function tickedWords({ signoff, noHooks }: Pick<DraftKept, 'signoff' | 'noHooks'>): string {
  if (signoff) return noHooks ? 'Signed off, no hooks.' : 'Signed off.'
  return noHooks ? 'No hooks.' : ''
}

/**
 * The message and how the commit is made, of this project, and the commit made so. Kept in `useScm` while KOLONİ is
 * open: the same in both places, and as the project is left and come back to. Once a commit is made the message is
 * emptied and "change the last one" unticked, the other two stay; "and push" is a push of its own, with its own
 * questions (a "Not now" leaves the commit made). "Change the last one" is of the commit that was the last as it was
 * ticked, sent by its id (the server refuses it over a newer one): gone with a push, a branch change, or another commit
 * on top; and only the button that says it (`amend`) does it.
 */
export function useDraft(projectId: string, git: GitState | null | undefined, actions: Actions) {
  const kept = useScm(s => s.drafts[projectId]) ?? NONE
  const holds = !git || (!amendWhy(git) && kept.amend === git.head)
  const stale = kept.amend !== null && !holds
  useEffect(() => {
    if (stale) untick(projectId)
  }, [stale, projectId])
  const words = {
    ...kept,
    message: kept.message ?? git?.merge_message ?? '',
    amend: kept.amend !== null && !!git && holds,
  }
  const put = (part: Partial<DraftKept>) =>
    useScm.setState(s => ({ drafts: { ...s.drafts, [projectId]: { ...NONE, ...s.drafts[projectId], ...part } } }))
  const { message, signoff, noHooks } = words
  const commit = ({ amend = false, push = false } = {}) =>
    actions.commit({ message, amend: amend ? kept.amend : null, signoff, hooks: !noHooks }, made => {
      // (only the message committed: one written since - the commit on its way - is not this commit's to empty)
      if (useScm.getState().drafts[projectId]?.message === message) put({ message: null })
      untick(projectId)
      if (push) actions.push(made)
    })
  return { words, put, commit, changeLast: (amend: string | null) => put({ amend }) }
}

export type Draft = ReturnType<typeof useDraft>

/** The big button, as the draft makes it. */
export const mainFor = (git: GitState, draft: Draft): Main => mainOf(git, draft.words.amend)

/** What pressing the big button does, by what is next. */
export function press(main: Main, actions: Actions, draft: Draft) {
  if (isCommit(main)) draft.commit({ amend: main.act === 'amend' })
  else if (main.act === 'rebase') actions.sync('pull', { rebase: true })
  else if (main.act === 'pull' || main.act === 'track') actions.sync(main.act)
  else actions.push()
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

/** Why a commit - or the last one changed, `amend` - cannot be made now with this message. */
export const commitWhy = (git: GitState, draft: Draft, amend = false) => whyNot(git, draft.words.message, amend)

/** Delete what was set aside - asked first: what it holds is gone for good. */
export function dropStash(one: GitStash, actions: Actions, ask: Ask) {
  ask(
    `Delete “${one.message}”? What it holds is nowhere else, and gone for good.`,
    'Delete it',
    () => actions.stashDrop(one.sha),
    'Keep it',
    true,
  )
}
