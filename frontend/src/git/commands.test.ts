import { expect, it, vi } from 'vitest'
import type { GitState } from '../api/types'
import { gitEntry as entry, gitState as state, gitTop as top } from '../test-fixtures'
import { commandsOf, found } from './commands'
import type { Repo } from './repo'

const stash = { index: 0, sha: 'a'.repeat(40), at: 1764300000, message: 'for later' }
/** What the list is drawn from: `actions` and `changes` as the buttons call them. */
const repo = (git: GitState, message = 'Add halve(x)') => {
  const actions = { sync: vi.fn(), stash: vi.fn(), stashApply: vi.fn(), stashDrop: vi.fn(), undoCommit: vi.fn() }
  const rest = [...git.changed, ...git.untracked]
  const draft = { words: { message, amend: false, signoff: false, noHooks: false }, put: vi.fn(), commit: vi.fn() }
  const changes = {
    rest,
    toStage: rest.map(one => one.path),
    stageAll: vi.fn(),
    unstageAll: vi.fn(),
    discardAll: vi.fn(),
  }
  const all = { projectId: 'p1', git, actions, changes, draft, stashes: git.stashes ? [stash] : [], remotes: [] }
  return { ...all, stamp: '', ask: vi.fn(), reload: vi.fn() } as unknown as Repo
}
const off = (git: GitState, message?: string) =>
  Object.fromEntries(
    commandsOf(repo(git, message), top())
      .filter(one => one.why)
      .map(one => [one.name, one.why]),
  )

it('has everything that works here, in groups, each in a sentence - off only where it cannot be done, with the reason', () => {
  const all = commandsOf(repo(state({ stashes: 1, behind: 1, changed: [], staged: [entry('a.py')] })), top())
  const groups = [...new Set(all.map(one => one.group))]
  expect(groups.map(group => [group, all.filter(one => one.group === group).map(one => one.name)])).toEqual([
    ['GitHub', ['Look at GitHub again', 'Pull', 'Pull, then put yours on top', 'Push']],
    ['Commit', ['Commit', 'Commit and push', 'Change the last commit', 'Undo the last commit', 'Say who commits here']],
    ['Changes', ['Tick all', 'Untick all', 'Throw all away', 'Bring back thrown away files']],
    [
      'Set aside',
      [
        'Set my changes aside',
        'Set my changes aside, new files too',
        'Bring back the newest, keep it here',
        'Bring back the newest',
        'Delete the newest set aside',
      ],
    ],
    ['Branches', ['New branch', 'Switch branch', 'Look at another branch']],
    ['Ask the Orchestrator', ['Write the commit message', 'Split into small commits', 'Review before I push']],
    ['This repository', ['Read git again', 'Look at the history', 'Open the Workspace']],
  ])
  for (const one of all) expect(one.say).toMatch(/\S/)
  // (nothing forces a push, in any words)
  expect(all.filter(one => /--force|push -f/.test(one.form ?? ''))).toEqual([])
})

it('says why one is off', () => {
  expect(off(state())).toEqual({
    'Pull, then put yours on top': 'Only one side has new commits: a plain pull or push does it.',
    'Bring back thrown away files': 'Nothing thrown away is kept.',
    'Say who commits here': 'Git commits here as The User <user@example.com>.',
  })
  // (asked where git does not know)
  expect(off(state({ identity: null }))).not.toHaveProperty('Say who commits here')
  // (an agent at work: what moves files waits; a commit and a push do not)
  expect(off(state({ busy: 'Coder is at work', behind: 1, stashes: 1 }))).toMatchObject({
    Pull: 'Coder is at work: this waits for it.',
    'Undo the last commit': 'Coder is at work: this waits for it.',
    'Throw all away': 'Coder is at work: this waits for it.',
    'Set my changes aside': 'Coder is at work: this waits for it.',
    'Bring back the newest': 'Coder is at work: this waits for it.',
  })
  expect(off(state({ busy: 'Coder is at work' }))).not.toHaveProperty('Commit')
  expect(off(state({ busy: 'Coder is at work' }))).not.toHaveProperty('Push')
  const nowhere = { upstream: null, ahead: null, behind: null }
  expect(off(state(nowhere)).Pull).toBe('The branch is on no remote yet.')
  expect(off(state({ ...nowhere, there: 'origin/x' })).Pull).toBe('The branch does not follow origin/x yet.')
  expect(off(state({ ...nowhere, branch: null, detached: true }))).toMatchObject({
    Pull: 'You are on no branch.',
    Push: 'You are on no branch.',
  })
  expect(off(state(), '').Commit).toBe('Write what the commit is about first.')
  const none = off(state({ ...nowhere, remote: null, remotes: false }))
  expect([none['Look at a remote again'], none.Push]).toEqual(Array(2).fill('This repository has no remote.'))
})

it('is found by every word typed, yours or git’s', () => {
  const all = commandsOf(repo(state()), top())
  expect(found(all, 'soft HEAD').map(one => one.name)).toEqual(['Undo the last commit'])
  // (the one with every word in its name before the one that has them in its sentence)
  expect(found(all, 'aside NEW').map(one => one.name)).toEqual([
    'Set my changes aside, new files too',
    'Set my changes aside',
  ])
  // (the one so named first, then the names with it, then the sentences)
  const commit = found(all, 'commit').map(one => one.name)
  expect(commit.slice(0, 3)).toEqual(['Commit', 'Commit and push', 'Change the last commit'])
  expect(commit.indexOf('Push')).toBeGreaterThan(commit.indexOf('Split into small commits'))
  expect(found(all, 'nothing-like-it')).toEqual([])
  expect(found(all, '  ')).toHaveLength(all.length)
})
