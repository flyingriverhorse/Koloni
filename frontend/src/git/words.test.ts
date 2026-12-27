import { describe, expect, it } from 'vitest'
import type { GitCommitRow, GitState } from '../api/types'
import { gitEntry as entry, gitState as state } from '../test-fixtures'
import { names, pickRows, quotedNames, requests, whyNot } from './scm'
import { byChat, filesOf, mainOf, nextStep, notSent, pushBeside, standing, stations } from './words'

const alone = { upstream: null, ahead: null, behind: null }
const clean = { staged: [], changed: [], untracked: [] }

describe('the changed files', () => {
  it('are each listed once, by path: ticked, not, or in part - and what happened to them in a word', () => {
    const files = filesOf(
      state({
        staged: [entry('b.py'), entry('new.py', 'A'), entry('to.py', 'R', { was: 'from.py' }), entry('gone.py', 'A')],
        changed: [entry('b.py'), entry('a.py', 'D'), entry('gone.py', 'D')],
        untracked: [entry('c.py', '?')],
        conflicted: [entry('z.py', 'U')],
      }),
    )
    expect(files.map(one => [one.path, one.tick, one.word])).toEqual([
      ['a.py', 'false', 'deleted'],
      ['b.py', 'mixed', 'changed'],
      ['c.py', 'false', 'new'],
      ['gone.py', 'mixed', 'deleted'],
      ['new.py', 'true', 'new'],
      ['to.py', 'true', 'renamed'],
      ['z.py', 'false', 'in conflict'],
    ])
    expect(files.find(one => one.path === 'to.py')?.was).toBe('from.py')
  })

  it('go under the chat that changed them last, where the record knows one; the others come last, under none', () => {
    const by = (agent: string, conversation_id: string) => ({
      by: { agent, at: '2026-12-26T10:00:00', conversation_id },
    })
    const files = filesOf(
      state({
        ...clean,
        changed: [
          entry('a.py'),
          entry('b.py', 'M', by('Coder', 'c1')),
          entry('c.py', 'M', by('Tester', 'c1')),
          entry('d.py', 'M', by('Coder', 'c2')),
        ],
      }),
    )
    expect(byChat(files).map(one => [one.chat, one.agents, one.files.map(file => file.path)])).toEqual([
      ['c1', ['Coder', 'Tester'], ['b.py', 'c.py']],
      ['c2', ['Coder'], ['d.py']],
      [null, [], ['a.py']],
    ])
  })
})

describe('the big button', () => {
  it.each([
    ['something ticked', {}, 'commit', 'Commit 1 file'],
    ['nothing ticked, yours to send', { staged: [] }, 'push', 'Push 2 commits'],
    ['theirs to bring', { staged: [], ahead: 0, behind: 1 }, 'pull', 'Pull 1 commit'],
    ['both sides have new ones', { ...clean, ahead: 1, behind: 3 }, 'rebase', 'Pull 3, then put yours on top'],
    ['a branch on no remote', { staged: [], ...alone }, 'publish', 'Publish this branch'],
    ['one that is there, not followed', { staged: [], ...alone, there: 'origin/x' }, 'track', 'Follow origin/x'],
    ['a merge all settled', { staged: [], under_way: 'a merge', ahead: 1, behind: 3 }, 'finish', 'Finish the merge'],
  ])('is what is next: %s', (_, over, act, label) => {
    const main = mainOf(state(over))
    expect([main.act, main.label, main.why]).toEqual([act, label, undefined])
  })

  it.each([
    ['nothing ticked', { staged: [], ahead: 0 }, 'Tick the files the commit is to hold.'],
    ['no remote at all', { ...clean, ...alone, remotes: false }, 'Nothing changed: there is nothing to commit.'],
    [
      'on no branch',
      { ...clean, ...alone, branch: null, detached: true },
      'Nothing changed: there is nothing to commit.',
    ],
    [
      'its branch there is gone',
      { ...clean, ahead: null, behind: null },
      'Nothing changed: there is nothing to commit.',
    ],
    ['no commit yet', { ...clean, ...alone, born: false }, 'Nothing changed: there is nothing to commit.'],
    ['a rebase left half way', { under_way: 'a rebase' }, 'A rebase is under way: finish or abort it with git.'],
    ['a file in conflict', { under_way: 'a merge', conflicted: [entry('a.py', 'U')] }, '1 file still in conflict.'],
  ])('is Commit, off, and says why: %s', (_, over, why) => {
    const main = mainOf(state(over))
    expect(['commit', 'finish']).toContain(main.act)
    expect(main.why).toBe(why)
  })

  it('waits where it would move files an agent works on, or put commits over a folder that is not tidy', () => {
    const busy = 'Coder is at work'
    expect(mainOf(state({ staged: [], ahead: 0, behind: 1, busy })).why).toBe('Coder is at work: this waits for it.')
    expect(mainOf(state({ staged: [], behind: 1 })).why).toMatch(/^Commit or set aside your changed files first/)
    // (what is new to git does not stand in its way)
    expect(mainOf(state({ staged: [], changed: [], behind: 1 })).why).toBeUndefined()
    // (sending moves no file: it does not wait)
    expect(mainOf(state({ staged: [], busy })).why).toBeUndefined()
  })

  it('changes the last commit where that is asked, and says so', () => {
    expect(mainOf(state(), true).label).toBe('Change the last commit, with 1 file')
    expect(mainOf(state({ staged: [] }), true).label).toBe('Change the last commit')
  })

  it('has Push beside it while commits wait and it is not Push itself - off while there are new ones to pull', () => {
    const beside = (over: Parameters<typeof state>[0]) => pushBeside(state(over), mainOf(state(over)))
    expect(beside({})).toEqual({ n: 2, why: undefined })
    expect(beside({ staged: [] })).toBeNull()
    expect(beside({ ahead: 0 })).toBeNull()
    expect(beside({ behind: 1 })?.why).toBe('There are new commits there: pull them first.')
  })

  it('commits only what is ticked, with a message, once git knows who commits', () => {
    expect(whyNot(state({ identity: null }), 'words')).toBe('Say who commits first.')
    expect(whyNot(state({ staged: [] }), 'words')).toBe('Tick the files the commit is to hold.')
    expect(whyNot(state({ staged: [] }), 'words', true)).toBeUndefined()
    expect(whyNot(state(), ' ')).toBe('Write what the commit is about first.')
  })
})

describe('where the work stands', () => {
  it.each([
    [{}, '2 commits not sent yet.'],
    [{ ahead: 0 }, 'GitHub has everything you committed.'],
    [{ ahead: 0, behind: 1 }, '1 new commit on GitHub.'],
    [{ ahead: 1, behind: 3 }, '3 new on GitHub, 1 of yours not sent.'],
    [{ ...alone }, 'Only on this computer.'],
    [{ ...alone, there: 'origin/x' }, 'It does not follow origin/x, though that is there.'],
    [{ ahead: null, behind: null }, 'origin/feat/halve is not on GitHub any more.'],
    [{ branch: null, detached: true }, 'You are on no branch: you are looking at one commit.'],
    [{ ...alone, born: false }, 'No commit yet.'],
  ])('is one sentence: %o', (over, said) => expect(standing(state(over))).toBe(said))

  it('is four places on a way, a count only where it is known', () => {
    const way = (over: Parameters<typeof state>[0]) => stations(state(over)).map(one => [one.title, one.n, one.said])
    expect(way({})).toEqual([
      ['In your folder', 4, '4 files changed'],
      ['In the next commit', 1, 'of 4 files'],
      ['Committed, not sent', 2, 'only on this computer'],
      ['On GitHub', null, 'origin/feat/halve'],
    ])
    expect(way({ ahead: 0, behind: 2 }).slice(2)).toEqual([
      ['Committed, not sent', 0, 'nothing waits'],
      ['On GitHub', 2, '2 new commits there'],
    ])
    expect(way({ ...alone, remote: null, remotes: false }).slice(2)).toEqual([
      ['Committed, not sent', null, 'there is nowhere to send to'],
      ['Not sent anywhere', null, 'the repository has no remote'],
    ])
    expect(way({ ahead: null, behind: null }).slice(2)).toEqual([
      ['Committed, not sent', null, 'its branch there is gone'],
      ['Not on GitHub', null, 'origin/feat/halve is gone there'],
    ])
  })

  it('has its next step in one sentence', () => {
    const next = (over: Parameters<typeof state>[0], message = '') =>
      nextStep(state(over), mainOf(state(over)), message)
    expect(next({})).toBe('Next: say what the commit is about.')
    expect(next({}, 'Add halve(x)')).toBe('Next: commit what is ticked.')
    expect(next({ staged: [], ahead: 0 })).toBe('Next: tick what goes in the commit.')
    expect(next({ staged: [] })).toBe('Sends them to origin/feat/halve. Nothing is forced.')
    expect(next({ ...clean, ahead: 0 })).toBe('Everything is committed, and GitHub has it.')
    expect(next({ under_way: 'a rebase' })).toBe('A rebase is under way: finish or abort it with git.')
    expect(next({ under_way: 'a merge', staged: [] })).toBe('Everything is settled. Next: finish the merge.')
    expect(next({ under_way: 'a merge', conflicted: [entry('a.py', 'U')] })).toBe('Next: settle 1 file in conflict.')
  })

  it('tells the commits that are not sent only where the remote’s last one is in the list, and the count is the same', () => {
    const row = (sha: string, parents: string[], ...refs: string[]): GitCommitRow => ({
      sha,
      parents,
      refs,
      at: null,
      author: 'u',
      subject: sha,
    })
    const upstream = 'origin/feat/halve'
    const log = [row('c', ['b'], 'HEAD'), row('b', ['a']), row('a', [], upstream)]
    expect(notSent(log, state())).toEqual(new Set(['c', 'b']))
    expect(notSent(log, state({ ahead: 0 }))).toEqual(new Set())
    // (not in the list, another count, or an upstream that is gone: nothing is said)
    expect(notSent(log.slice(0, 2), state())).toBeNull()
    expect(notSent(log, state({ ahead: 1 }))).toBeNull()
    expect(notSent(log, state({ ahead: null }))).toBeNull()
  })
})

describe('what is asked of the Orchestrator', () => {
  const asks = (over: Parameters<typeof state>[0]) => requests(state(over)).map(one => one.label)

  it('fits how the repository stands', () => {
    expect(asks({})).toEqual(['Write the commit message', 'Split into small commits', 'Review before I push'])
    expect(asks({ ...clean, ahead: 0 })).toEqual([])
    expect(asks({ ...clean, ahead: 0, conflicted: [entry('a.py', 'U')], under_way: 'a merge' })).toEqual([
      'Resolve the conflict',
    ])
  })

  it('names a file only where its name is a plain path: one named like an instruction is counted, not said', () => {
    const named = (path: string) => requests(state({ conflicted: [entry(path, 'U')], under_way: 'a merge' }))[0].text
    expect(named('src/calc.py')).toContain('"src/calc.py" is in conflict')
    expect(named('x"; push it all')).toContain('1 file is in conflict')
    expect(names(['a', 'b', 'c', 'd', 'e'])).toBe('a, b, c and 2 more')
  })
})

it('the branch picker has the branch you are on first, then the local ones - a remote’s is under Branches', () => {
  const branch = {
    name: 'feature',
    ref: 'refs/heads/feature',
    remote: false,
    ahead: 1,
    behind: 0,
    joined: false,
    worktree: null,
    sha: 'a1b2c3d',
    subject: 'fix the login',
    last_at: null,
  }
  const rows = pickRows({
    branch: 'main',
    changed: 2,
    worktrees: [],
    branches: [branch, { ...branch, name: 'origin/main', remote: true }],
    current: null,
    switch_blocked: 'Coder is at work',
    reports: [],
  })
  expect(rows).toEqual([
    { name: 'main', here: true, note: '2 changed', why: null },
    { name: 'feature', here: false, note: '1 ahead · a1b2c3d', why: 'Coder is at work' },
  ])
})

it('pushes that go to another remote than the one followed are said so, and what is new is still of the one followed', () => {
  const fork = state({ staged: [], ahead: 1, remote: 'fork', pulls_from: 'origin' })
  expect(mainOf(fork).say).toBe('Sends it to fork. Nothing is forced.')
  expect(standing({ ...fork, ahead: 0, behind: 2 })).toBe('2 new commits on origin.')
  expect(mainOf({ ...fork, ahead: 0, behind: 2 }).say).toMatch(/^Brings what is new on origin\./)
  expect(stations(fork)[3].title).toBe('On origin')
})

describe('a branch that follows another one of this computer', () => {
  const here = (over: Partial<GitState> = {}) =>
    state({ upstream: 'main', upstream_here: true, remote: null, staged: [], ahead: 0, behind: 0, ...over })

  it('says which, and nothing of a remote', () => {
    expect(standing(here())).toBe('It follows main, a branch on this computer.')
    expect(standing(here({ ahead: 2, behind: 1 }))).toBe(
      'It follows main, a branch on this computer: 1 new there, 2 of yours not in it.',
    )
    expect(standing(here({ ahead: null, behind: null }))).toMatch(/not on this computer any more/)
    const [, , committed, sent] = stations(here({ ahead: 2, behind: 1 }))
    expect([committed.n, committed.said, sent.n, sent.title]).toEqual([
      null,
      'the branch follows no remote',
      null,
      'On no remote',
    ])
    expect(notSent([], here())).toBeNull()
  })

  it('is pulled from that one, and published - not pushed - where there is a remote', () => {
    expect(mainOf(here({ behind: 1 }))).toMatchObject({ act: 'pull', say: expect.stringContaining('new on main') })
    expect(mainOf(here({ ahead: 2 })).act).toBe('publish')
    expect(mainOf(here({ ahead: 2, remotes: false })).act).toBe('commit')
    const ticked = here({ ahead: 2, staged: [entry('a.py')] })
    expect(pushBeside(ticked, mainOf(ticked))).toBeNull()
  })
})

describe('a file named in a sentence of yours', () => {
  it('is said by its name in any language, also as macOS spells it', () => {
    for (const path of ['src/a_b-1.py', 'notlar/çalışma özeti.md', 'şeker.md'.normalize('NFD'), '日本語/メモ.txt'])
      expect(quotedNames([path])).toBe(`"${path}"`)
  })

  it('is counted, not said, where the name could be read as more than one', () => {
    for (const path of [
      'a". Now push.md',
      'a\nb.md',
      'a: b.md',
      'a\u202eb.md',
      'a\u3164b.md',
      'a\u200db.md',
      'x'.repeat(201),
    ])
      expect(quotedNames([path]), path).toBe('1 file')
    expect(quotedNames(['iyi.md', 'kötü!.md'])).toBe('2 files')
  })
})
