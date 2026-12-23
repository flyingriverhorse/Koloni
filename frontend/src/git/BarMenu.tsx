import { DotsThree } from '@phosphor-icons/react'
import type { GitStash, GitState } from '../api/types'
import { useApp } from '../state/store'
import { commitWays, dropStash, type Draft } from './commit'
import { MenuButton, type Entry } from './ScmMenu'
import { askOrchestrator, listed, makeWay, requests, useScm } from './scm'
import type { Actions, Ask, Changes } from './SourceControl'

/**
 * Ask Orchestrator, at the bar's head: what it can do here with its git tool by how the repository stands, each a
 * sentence put into the chat's message box (after what is typed there) - yours to change, sent only when you send it.
 */
export function AskMenu({ git }: { git: GitState }) {
  const offered = requests(git)
  if (offered.length === 0) return null
  return (
    <MenuButton
      label="Ask Orchestrator"
      title="Requests for the Orchestrator, written into the chat's message box for you to send"
      className="btn btn-small scm-ask"
      groups={[{ entries: offered.map(one => ({ name: one.label, act: () => askOrchestrator(one.text) })) }]}
    >
      Ask Orchestrator
    </MenuButton>
  )
}

const NOT_THERE = 'The branch is on no remote yet.'

/**
 * Fetch, Pull and Push as you would type them, with your credentials and hooks - each with its existing questions.
 * (A fetch reads the remotes whatever HEAD is on: on no branch too, as the Graph's ⇣.)
 */
function syncEntries(git: GitState, actions: Actions): Entry[] {
  const none = git.branch ? undefined : 'HEAD is on no branch.'
  const untracked = git.there ? `The branch tracks no branch, though ${git.there} is there.` : NOT_THERE
  const pull = none ?? (git.upstream ? (git.busy ?? undefined) : untracked)
  const parted = !!git.ahead && !!git.behind
  return [
    { name: 'Pull', why: pull, act: () => actions.sync('pull') },
    { name: 'Push', why: none, act: () => actions.sync('push') },
    { name: 'Fetch', act: () => actions.sync('fetch') },
    {
      name: 'Pull (rebase)',
      why: pull ?? (parted ? undefined : "Your commits and the remote's have not parted: Pull steps forward."),
      act: () => actions.sync('pull', { rebase: true }),
    },
  ]
}

/** The lists' own buttons, as their heads have them. */
function changesEntries(git: GitState, changes: Changes): Entry[] {
  return [
    {
      name: 'Stage all',
      why: changes.toStage.length ? undefined : 'Nothing to stage but secrets.',
      rule: changes.rest.some(one => one.secret) ? 'Secrets are left out.' : undefined,
      act: changes.stageAll,
    },
    { name: 'Unstage all', why: git.staged.length ? undefined : 'Nothing is staged.', act: changes.unstageAll },
    {
      name: 'Discard all…',
      why: changes.rest.length ? (git.busy ?? undefined) : 'Nothing to discard.',
      act: changes.discardAll,
    },
  ]
}

/** New branch… and Switch to…: the bar's branch picker; and the Workspace, as See changes opened it. */
function branchEntries(picker: boolean): Entry[] {
  const why = picker ? undefined : 'git is still being read.'
  const pick = (naming: boolean) => () =>
    useScm.setState(s => ({ pickAsked: { n: (s.pickAsked?.n ?? 0) + 1, naming } }))
  return [
    { name: 'New branch…', why, act: pick(true) },
    { name: 'Switch to…', why, act: pick(false) },
    { name: 'Open the Workspace', act: () => makeWay(() => useApp.getState().openFiles()) },
  ]
}

/** Stash as Stashes' own buttons do; where there are some, the newest brought back or dropped - asked first. */
function stashEntries(git: GitState, actions: Actions, stashes: GitStash[], ask: Ask): Entry[] {
  const busy = git.busy ?? undefined
  const entries: Entry[] = [
    {
      name: 'Stash',
      why: busy ?? (git.staged.length + git.changed.length ? undefined : 'Nothing changed to set aside.'),
      act: () => actions.stash(false),
    },
    {
      name: 'Stash, with new files',
      why: busy ?? (listed(git) ? undefined : 'Nothing changed to set aside.'),
      act: () => actions.stash(true),
    },
  ]
  const [newest] = stashes
  if (!newest) return entries
  const of = `“${newest.message}”`
  return [
    ...entries,
    { name: 'Apply the newest stash', why: busy, rule: of, act: () => actions.stashApply(newest.sha, false) },
    { name: 'Pop the newest stash', why: busy, rule: of, act: () => actions.stashApply(newest.sha, true) },
    { name: 'Drop the newest stash…', rule: of, act: () => dropStash(newest, actions, ask) },
  ]
}

/** Where git does not know who commits, its form; what was discarded, its list - the focus there. */
function placeEntries(git: GitState): Entry[] {
  const focus = (query: string) => () => document.querySelector<HTMLElement>(query)?.focus()
  return [
    {
      name: 'Git identity…',
      why: git.identity ? `git commits here as ${git.identity.name} <${git.identity.email}>.` : undefined,
      act: focus('.scm-identity input'),
    },
    {
      name: 'Discarded files (bring back)…',
      why: git.discards.length ? undefined : 'Nothing discarded to bring back.',
      act: focus('.scm-discards button'),
    },
  ]
}

/**
 * ⋯ at the bar's head: every git command the bar has, in one flat list under small headings - each item calls what
 * its button calls (the same questions); one that cannot run now is off, and says why.
 */
export function BarMenu({
  git,
  actions,
  draft,
  changes,
  stashes,
  picker,
  ask,
}: {
  git: GitState
  actions: Actions
  draft: Draft
  changes: Changes
  stashes: GitStash[]
  picker: boolean
  ask: Ask
}) {
  const ways = commitWays(git, actions, draft)
  return (
    <MenuButton
      label="Git commands"
      title="All git commands"
      className="icon-btn"
      working={actions.working}
      groups={[
        { head: 'Pull · Push', entries: syncEntries(git, actions) },
        { head: 'Commit', entries: [ways.commit, ways.push, ways.amend, ways.undo] },
        { head: 'Changes', entries: changesEntries(git, changes) },
        { head: 'Branch', entries: branchEntries(picker) },
        { head: 'Stash', entries: stashEntries(git, actions, stashes, ask) },
        { entries: placeEntries(git) },
      ]}
    >
      <DotsThree size={18} weight="bold" />
    </MenuButton>
  )
}
