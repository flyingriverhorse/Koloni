import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { GitCommitRow } from '../api/types'
import { when } from '../canvas/turns'
import { useApp } from '../state/store'
import { Graph } from './Graph'
import { lanesOf, refKind } from './lanes'
import { SCM_DIFF, useScm } from './scm'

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

/** The Graph alone, on a log that answers `log`. */
function graph(log: GitCommitRow[] | null, stamp = '') {
  const get = vi.spyOn(api, 'get').mockResolvedValue(log as never)
  const props = { projectId: 'p1', remotes: ['origin'], working: false, onFetch: () => {} }
  const shown = render(<Graph {...props} stamp={stamp} />)
  return { get, again: (next: string) => shown.rerender(<Graph {...props} stamp={next} />) }
}
const reads = (get: ReturnType<typeof vi.spyOn>) =>
  get.mock.calls.filter(([path]) => String(path).includes('/git/log')).length

afterEach(() => vi.restoreAllMocks())

describe("the Graph's lanes", () => {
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

describe('the Graph in the bar', () => {
  it('is open from the start and read once: each commit its subject, author and refs - coloured by kind - the dots drawn aside', async () => {
    const { get, again } = graph(commits)
    const group = screen.getByRole('group', { name: 'Graph' })
    expect(group).toHaveAttribute('open')
    const list = await screen.findByRole('list', { name: 'The last commits' })
    expect(get).toHaveBeenCalledWith('/projects/p1/git/log?most=30')
    expect(reads(get)).toBe(1)
    const rows = within(list).getAllByRole('listitem')
    expect(rows.map(row => row.querySelector('.scm-subject')?.textContent)).toEqual([
      'Merge feature',
      'Fix login redirect',
      '<b>Add halve(x)</b>',
      'Set up the project',
    ])
    // (HEAD is the first row: no chip of its own)
    expect(Array.from(rows[0].querySelectorAll('.scm-ref')).map(one => [one.className, one.textContent])).toEqual([
      ['scm-ref scm-ref-local', 'branch main'],
      ['scm-ref scm-ref-remote', 'remote branch origin/main'],
    ])
    expect(rows[3].querySelector('.scm-ref')).toHaveClass('scm-ref-tag')
    expect(rows[3].querySelector('.scm-ref')).toHaveTextContent('tag v0.1')
    expect(rows[2]).toHaveTextContent('Coder')
    // (a commit's own words are text, whatever they look like; its drawing is not read out)
    expect(rows[2].querySelector('b')).toBeNull()
    for (const row of rows) expect(row.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
    expect(rows[0].querySelectorAll('svg path')).toHaveLength(2)
    expect(rows[0].querySelector('svg')).toHaveAttribute('height', '24')
    // Its short id and when: in its title, and said to a screen reader; none where git gave no time.
    const at = when(new Date(1764300000 * 1000).toISOString())
    expect(rows[0]).toHaveAttribute('title', `mmmmmmm · The User · ${at}`)
    expect(Array.from(rows[0].querySelectorAll('.visually-hidden')).map(one => one.textContent)).toEqual([
      'mmmmmmm ',
      ` · ${at}`,
      'branch ',
      'remote branch ',
    ])
    expect(rows[1]).toHaveAttribute('title', 'aaaaaaa · The User')
    // Read again with the bar's reads; folded, not - and opened again, read anew.
    again('a click in the bar')
    await vi.waitFor(() => expect(reads(get)).toBe(2))
    await userEvent.click(group.querySelector('summary') as HTMLElement)
    expect(group).not.toHaveAttribute('open')
    again('another click')
    await userEvent.click(group.querySelector('summary') as HTMLElement)
    await vi.waitFor(() => expect(reads(get)).toBe(3))
  })

  it('opens a commit in the Workspace as its row is pressed, by keyboard too: the row marked while it is open there', async () => {
    graph(commits)
    const row = await screen.findByRole('button', { name: 'Fix login redirect' })
    row.focus()
    await userEvent.keyboard('{Enter}')
    expect(useScm.getState().diff).toEqual({ path: sha('a'), side: 'commit', subject: 'Fix login redirect', by: null })
    expect(useApp.getState()).toMatchObject({ filesOpen: true, filesRef: null, filesAt: { key: SCM_DIFF } })
    expect(row).toHaveAttribute('aria-current', 'true')
    useScm.setState({ diff: null })
    useApp.setState({ filesOpen: false })
  })

  it('says "No commit yet." only where git said so - where it did not answer, that, as the bar says it', async () => {
    graph([])
    expect(await screen.findByText('No commit yet.')).toBeInTheDocument()
    cleanup()
    vi.restoreAllMocks()
    // (null: the look ran out, or git failed)
    graph(null)
    expect(await screen.findByText('git did not answer: there is nothing to show here.')).toBeInTheDocument()
    expect(screen.queryByText('No commit yet.')).toBeNull()
  })

  it('draws three lanes at most: a commit past them is a hollow dot beyond them, no line drawn from or into it', async () => {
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
    graph(four)
    const rows = within(await screen.findByRole('list', { name: 'The last commits' })).getAllByRole('listitem')
    const dot = (n: number) => rows[n].querySelector('circle') as SVGCircleElement
    // (the third lane's x - 8 + 2 × 12; the fourth's dot a column beyond, hollow)
    expect([dot(3).getAttribute('cx'), dot(4).getAttribute('cx')]).toEqual(['32', '44'])
    expect(dot(3)).not.toHaveClass('scm-beyond')
    expect(dot(4)).toHaveClass('scm-beyond')
    // (the merge's lines into the three lanes, none into a fourth; the fourth's row: lane 0 passing by, alone)
    expect(rows[0].querySelectorAll('path')).toHaveLength(3)
    expect(rows[4].querySelectorAll('path')).toHaveLength(1)
    expect(rows[0].querySelector('svg')).toHaveAttribute('width', '52')
  })
})
