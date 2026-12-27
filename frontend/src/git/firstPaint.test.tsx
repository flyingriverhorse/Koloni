import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { GitState, GitStatus } from '../api/types'
import { ScmButton, SourceControl } from './SourceControl'
import { forget, take, useScm } from './scm'

/** The project's git as the top bar reads it: another branch too, which the bar's Branches would offer to switch to. */
const top: GitStatus = {
  branch: 'main',
  changed: 2,
  worktrees: [{ path: 'C:/p', branch: 'main', here: true }],
  branches: [
    {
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
    },
  ],
  current: null,
  switch_blocked: null,
  reports: [],
}

const entry = (path: string, letter: string) => ({ path, letter, was: null, secret: false, by: null })

/** The bar's own read: one file staged, one changed - a commit, a stage and a discard there to press. */
const repo: GitState = {
  branch: 'main',
  detached: false,
  born: true,
  upstream: 'origin/main',
  ahead: 1,
  behind: 0,
  stashes: 0,
  staged: [entry('calc.py', 'M')],
  changed: [entry('README.md', 'M')],
  untracked: [],
  conflicted: [],
  under_way: null,
  identity: { name: 'The User', email: 'user@example.com' },
  remotes: true,
  there: null,
  busy: null,
  discards: [],
}

/** Every request of the page held until the test answers it, by its path. */
function held() {
  const waiting: Record<string, (value: unknown) => void> = {}
  const get = vi
    .spyOn(api, 'get')
    .mockImplementation(path => new Promise(resolve => (waiting[path] = resolve)) as never)
  const post = vi.spyOn(api, 'post').mockResolvedValue({} as never)
  const answer = (path: string, value: unknown) => act(async () => waiting[path](value))
  return { get, post, answer }
}

/** The bar's buttons that can be pressed. */
const live = (bar: HTMLElement) =>
  within(bar)
    .getAllByRole('button')
    .filter(one => !(one as HTMLButtonElement).disabled)
    .map(one => one.getAttribute('aria-label') ?? one.textContent)

/** The bar, and the button of the canvas's row which opens it. */
const Scm = ({ projectId }: { projectId: string }) => (
  <>
    <ScmButton projectId={projectId} />
    <SourceControl projectId={projectId} />
  </>
)
const button = () => screen.queryByRole('button', { name: /^Changes: Source Control/ })

afterEach(() => {
  vi.restoreAllMocks()
  forget()
})

describe('Source Control at the page’s first paint', () => {
  it('a project last read as a git repository: the button and the bar left open are drawn before git answers - nothing in the bar acts until its own read is in', async () => {
    // (read once as a repository, then the page opened again: nothing read yet)
    take('p1', top)
    forget()
    expect(JSON.parse(localStorage.getItem('koloni-scm-repos') ?? '[]')).toEqual(['p1'])
    useScm.getState().setOpen(true)
    const { get, post, answer } = held()
    render(<Scm projectId="p1" />)
    // The button, with no count (none read yet), and the bar's frame, reading.
    expect(button()).toHaveAccessibleName('Changes: Source Control')
    expect(button()).toHaveAttribute('aria-pressed', 'true')
    expect(button()).toHaveTextContent(/^Changes$/)
    const bar = screen.getByRole('complementary', { name: 'Source control' })
    expect(within(bar).getByText('Reading git…')).toHaveClass('muted')
    // Its own read asked at once - not after the top bar's.
    expect(get).toHaveBeenCalledWith('/projects/p1/git/state')
    expect(live(bar)).toEqual(['Close Source Control'])

    // The top bar answers first: the count is in; the bar still has nothing to press - not where the work is either.
    act(() => take('p1', top))
    expect(button()).toHaveAccessibleName('Changes: Source Control, 2 changed')
    expect(within(bar).getByText('Reading git…')).toBeInTheDocument()
    expect(live(bar)).toEqual(['Close Source Control'])
    // A press before the read does nothing: every button, the keyboard's commit - nothing sent, nothing read again.
    const reads = get.mock.calls.length
    for (const one of within(bar).getAllByRole('button'))
      if (one.getAttribute('aria-label') !== 'Close Source Control') fireEvent.click(one)
    fireEvent.keyDown(bar, { key: 'Enter', ctrlKey: true })
    expect(post).not.toHaveBeenCalled()
    expect(get).toHaveBeenCalledTimes(reads)
    expect(within(bar).queryByRole('listitem')).toBeNull()
    expect(within(bar).queryByRole('textbox')).toBeNull()

    // Its own read in: the lists, the commit and what is under them.
    await answer('/projects/p1/git/state', repo)
    expect(within(bar).queryByText('Reading git…')).toBeNull()
    expect(within(bar).getByRole('region', { name: 'Staged changes' })).toHaveTextContent('calc.py')
    expect(within(bar).getByRole('button', { name: 'Stage README.md' })).toBeEnabled()
    expect(within(bar).getByRole('group', { name: 'Branches' })).toBeInTheDocument()
  })

  it('the read says it is no repository: the button goes, and is not drawn again before git answers', async () => {
    take('p1', top)
    forget()
    useScm.getState().setOpen(true)
    held()
    const { unmount } = render(<Scm projectId="p1" />)
    expect(button()).toBeInTheDocument()
    act(() => take('p1', null))
    expect(button()).toBeNull()
    expect(screen.queryByRole('complementary', { name: 'Source control' })).toBeNull()
    expect(JSON.parse(localStorage.getItem('koloni-scm-repos') ?? '[]')).toEqual([])
    unmount()
    render(<Scm projectId="p1" />)
    expect(button()).toBeNull()
  })

  it('another project, never read as one, has no button before git answers', () => {
    take('p1', top)
    forget()
    held()
    render(<Scm projectId="p2" />)
    expect(button()).toBeNull()
  })
})
