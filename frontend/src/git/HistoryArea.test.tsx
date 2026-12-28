import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../api/client'
import type { GitChange, GitCommitRow, GitState } from '../api/types'
import { gitState as state } from '../test-fixtures'
import { dayOf, HistoryArea } from './HistoryArea'
import { lanesOf, refKind } from './lanes'
import type { Repo } from './repo'

const sha = (one: string) => one.repeat(40).slice(0, 40)
/** A history by its commits' names - each its parents' -, newest first. */
const history = (...rows: [string, ...string[]][]) => rows.map(([one, ...parents]) => ({ sha: one, parents }))
// main merged a feature: two lanes that part and join; origin/main a remote's branch, v0.1 a tag.
const commits: GitCommitRow[] = [
  {
    sha: sha('m'),
    parents: [sha('a'), sha('b')],
    at: 1764300000,
    author: 'The User',
    refs: ['HEAD', 'main', 'origin/main'],
    subject: 'Merge feature',
  },
  { sha: sha('a'), parents: [sha('c')], at: null, author: 'The User', refs: [], subject: 'Fix login redirect' },
  { sha: sha('b'), parents: [sha('c')], at: null, author: 'Coder', refs: ['feature'], subject: '<b>Add halve(x)</b>' },
  { sha: sha('c'), parents: [], at: null, author: 'The User', refs: ['tag: v0.1'], subject: 'Set up the project' },
]

/** History alone, on a log that answers `log`; a commit's files, `files`. */
function area(log: GitCommitRow[] | null, over: Partial<GitState> = {}, files: GitChange[] | null = []) {
  const get = vi.spyOn(api, 'get').mockImplementation(async (path: string) => {
    if (path.includes('/git/log')) return log as never
    if (path.includes('/changes/diff')) {
      if (path.includes('big.py')) throw new ApiError(413, 'too large to show: over 256 KB')
      return { diff: `@@ -1 +1 @@\n-old line\n+new line of ${path}` } as never
    }
    return files as never
  })
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined)
  const git = state({ branch: 'main', upstream: 'origin/main', ahead: 0, ...over })
  const repo = (stamp: string) =>
    ({
      projectId: 'p1',
      git,
      stamp,
      remotes: ['origin'],
      actions: { working: false, undoCommit: () => api.post('undo') },
      draft: { put: () => {} },
    }) as unknown as Repo
  const shown = render(<HistoryArea repo={repo('')} />)
  return { get, post, again: (stamp: string) => shown.rerender(<HistoryArea repo={repo(stamp)} />) }
}
const reads = (get: ReturnType<typeof vi.spyOn>, part: string) =>
  get.mock.calls.filter(([path]) => String(path).includes(part)).length
const rowsOf = async () => {
  const list = within(await screen.findByRole('region', { name: 'The last commits' }))
  return list.getAllByRole('listitem')
}

afterEach(() => vi.restoreAllMocks())

describe('the lanes', () => {
  it('part at a merge and join where the branch began; a history in a line is one lane', () => {
    expect(lanesOf(commits)).toEqual([
      {
        at: 0,
        up: [],
        by: [],
        down: [
          [0, 0],
          [0, 1],
        ],
      },
      { at: 0, up: [0], by: [1], down: [[0, 0]] },
      { at: 1, up: [1], by: [0], down: [[1, 0]] },
      { at: 0, up: [0], by: [], down: [] },
    ])
    const line = history(['x', 'y'], ['y', 'z'], ['z'])
    expect(lanesOf(line).map(row => row.at)).toEqual([0, 0, 0])
    expect(lanesOf(line).flatMap(row => [...row.by, ...row.down.map(([, to]) => to)])).toEqual([0, 0])
    expect(refKind('origin/main', ['origin'])).toBe('remote')
    expect(refKind('feat/halve', ['origin'])).toBe('local')
    expect(refKind('tag: v0.1', ['origin'])).toBe('tag')
  })

  it('draw no line to a parent listed before its child - git by date may list it so: none runs to the bottom', () => {
    // M merged B; C, the parent of A and of B, listed before B (B's clock was wrong)
    const skewed = lanesOf(history(['M', 'A', 'B'], ['A', 'C'], ['C', 'R'], ['B', 'C'], ['R']))
    expect(skewed[3]).toEqual({ at: 1, up: [1], by: [0], down: [] })
    expect(skewed[4]).toEqual({ at: 0, up: [0], by: [], down: [] })
  })

  it.each([
    ['two roots', history(['M', 'A', 'X'], ['A'], ['X'])],
    ['a lane freed in the middle', history(['M1', 'A', 'B'], ['M2', 'C', 'D'], ['A', 'C'], ['B', 'C'], ['C'], ['D'])],
    ['a first parent waited for already', history(['M', 'A', 'B'], ['B', 'A'], ['A'])],
    ['a parent before its second child', history(['M', 'A', 'B'], ['A', 'C'], ['C', 'R'], ['B', 'C'], ['R'])],
  ])('leave no line past the last commit where every parent is listed: %s', (_, commits) => {
    const last = lanesOf(commits).at(-1)
    expect([last?.by, last?.down]).toEqual([[], []])
  })

  it('leave a lane open past the last commit only for a parent not read', () => {
    // (the log is read to 30 commits: Z and D are past them)
    const capped = lanesOf(history(['A', 'B'], ['B', 'C', 'Z'], ['C', 'D']))
    expect(capped.at(-1)).toEqual({ at: 0, up: [0], by: [1], down: [[0, 0]] })
  })
})

describe('History', () => {
  it('has each commit’s words, author and refs - the branch you are on filled -, and is read again with git', async () => {
    const { get, again } = area(commits)
    const rows = await rowsOf()
    expect(get).toHaveBeenCalledWith('/projects/p1/git/log?most=30')
    expect(rows.map(row => row.querySelector('b')?.textContent)).toEqual([
      'Merge feature',
      'Fix login redirect',
      '<b>Add halve(x)</b>', // (a commit's own words are text, whatever they look like)
      'Set up the project',
    ])
    expect(Array.from(rows[0].querySelectorAll('.scm-ref')).map(one => [one.className, one.textContent])).toEqual([
      ['scm-ref scm-ref-local scm-ref-here', 'the branch you are on main'],
      ['scm-ref scm-ref-remote', 'remote branch origin/main'],
    ])
    expect(rows[3].querySelector('.scm-ref')).toHaveTextContent('tag v0.1')
    expect(rows[2]).toHaveTextContent('Coder')
    for (const row of rows) expect(row.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
    expect(reads(get, '/git/log')).toBe(1)
    again('a commit made')
    await vi.waitFor(() => expect(reads(get, '/git/log')).toBe(2))
  })

  it('marks what is not sent yet, in words and by a hollow mark - and offers the last commit’s undo only then', async () => {
    const waiting = commits.map((one, n) => ({ ...one, refs: n ? one.refs : ['HEAD', 'main'] }))
    waiting[1] = { ...waiting[1], refs: ['origin/main'] }
    // (the merge and what it brought are not on the remote: two)
    const { post } = area(waiting, { ahead: 2 })
    const rows = await rowsOf()
    expect(rows.map(row => row.textContent?.includes('not sent yet'))).toEqual([true, false, true, false])
    expect(rows.map(row => row.querySelectorAll('.scm-hollow').length)).toEqual([1, 0, 1, 0])
    await userEvent.click(screen.getByRole('button', { name: 'Undo this commit' }))
    expect(post).toHaveBeenCalledWith('undo')
    await userEvent.click(within(rows[1]).getByRole('button'))
    expect(screen.queryByRole('button', { name: 'Undo this commit' })).toBeNull()
    cleanup()
    vi.restoreAllMocks()
    area(commits)
    await rowsOf()
    expect(screen.queryByRole('button', { name: 'Undo this commit' })).toBeNull()
  })

  it('shows the chosen commit’s files, the first one’s lines open, another’s read as it is opened', async () => {
    const { get } = area(commits, {}, [
      { path: 'src/calc.py', status: 'M' },
      { path: 'big.py', status: 'A' },
    ])
    const rows = await rowsOf()
    await userEvent.click(within(rows[1]).getByRole('button'))
    expect(within(rows[1]).getByRole('button')).toHaveAttribute('aria-current', 'true')
    const card = within(screen.getByRole('region', { name: 'The chosen commit' }))
    expect(card.getByRole('heading', { name: 'Fix login redirect' })).toBeInTheDocument()
    // (The line's whole text: the highlighter may cut it into coloured parts.)
    const line = await card.findByText(/new line of/)
    expect(line).toHaveTextContent(new RegExp(`new line of .*path=src%2Fcalc.py&ref=${sha('a')}`))
    // (Asked about, its lines are said to be of this file in this commit: not of the file as it is now.)
    const asked = line.closest('[data-ask]')
    expect(asked).toHaveAttribute('data-ask', 'src/calc.py')
    expect(asked).toHaveAttribute('data-ask-commit', sha('a').slice(0, 7))
    expect(asked?.parentElement?.closest('[data-ask=""]')).toHaveAttribute('data-ask-commit', sha('a').slice(0, 7))
    expect(reads(get, 'big.py')).toBe(0)
    await userEvent.click(card.getByText('big.py'))
    expect(await card.findByText('too large to show: over 256 KB')).toBeInTheDocument()
  })

  it.each([
    ['no file to show', [], /No file to show/],
    ['a part not in this copy', null, /git could not compare this commit/],
  ])('says so of a commit with %s', async (_, files, said) => {
    area(commits, {}, files)
    expect(await screen.findByText(said)).toBeInTheDocument()
  })

  it('lists the first 200 files of a commit, and says how many more it has', async () => {
    area(
      commits,
      {},
      Array.from({ length: 203 }, (_, n) => ({ path: `f${n}.py`, status: 'A' })),
    )
    expect(await screen.findByText('and 3 more files, not listed here')).toBeInTheDocument()
    expect(screen.getAllByRole('group')).toHaveLength(200)
  })

  it('says "No commit yet" only where git said so - where it did not answer, that', async () => {
    area([])
    expect(await screen.findByText('No commit yet')).toBeInTheDocument()
    cleanup()
    vi.restoreAllMocks()
    // (null: the look ran out, or git failed)
    area(null)
    expect(await screen.findByText('git did not answer: there is nothing to show here.')).toBeInTheDocument()
  })

  it('draws three lanes at most: a commit past them is hollow, beyond them, no line drawn from or into it', async () => {
    // (an octopus merge of four: four lanes open under it)
    const four: GitCommitRow[] = [
      { sha: sha('o'), parents: ['a', 'b', 'c', 'd'].map(sha), at: null, author: 'u', refs: [], subject: 'o' },
      ...['a', 'b', 'c', 'd'].map(one => ({
        sha: sha(one),
        parents: [sha('r')],
        at: null,
        author: 'u',
        refs: [],
        subject: one,
      })),
      { sha: sha('r'), parents: [], at: null, author: 'u', refs: [], subject: 'r' },
    ]
    expect(lanesOf(four).map(row => row.at)).toEqual([0, 0, 1, 2, 3, 0])
    area(four)
    const rows = await rowsOf()
    const node = (n: number) => rows[n].querySelector('.scm-node')!
    // (the third lane's x: 16 + 2 × 22; the fourth's a column beyond, hollow)
    expect([node(3), node(4)].map(one => one.getAttribute('d')?.split(' ')[0])).toEqual(['M60', 'M82'])
    expect(node(3)).not.toHaveClass('scm-hollow')
    expect(node(4)).toHaveClass('scm-hollow')
    // (each row's node, and: the merge's lines into the three lanes, none into a fourth; lane 0 alone passing the fourth's)
    expect(rows[0].querySelectorAll('path')).toHaveLength(4)
    expect(rows[4].querySelectorAll('path')).toHaveLength(2)
  })

  it('has its days in words', () => {
    const at = (...day: [number, number, number, number]) => new Date(...day).getTime() / 1000
    const now = new Date(2026, 11, 26, 9)
    expect(dayOf(at(2026, 11, 26, 1), now)).toBe('Today')
    expect(dayOf(at(2026, 11, 25, 23), now)).toBe('Yesterday')
    expect(dayOf(at(2026, 11, 24, 12), now)).not.toMatch(/2026/)
    expect(dayOf(at(2025, 11, 26, 12), now)).toMatch(/2025/)
  })
})
