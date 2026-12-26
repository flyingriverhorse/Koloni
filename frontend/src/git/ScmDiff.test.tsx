import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { GitState, GitStatus } from '../api/types'
import { useApp } from '../state/store'
import { convState, fileChange, run } from '../test-fixtures'
import { FilesWindow } from '../views/FilesWindow'
import { SCM_DIFF, keepDiff, useScm } from './scm'
import { SourceControl } from './SourceControl'

type Props = Parameters<typeof FilesWindow>[0]
const props = (more: Partial<Props> = {}): Props => ({
  project: { id: 'p', root_path: 'C:/work/koloni' },
  changes: [],
  views: [],
  fresh: [],
  agents: [],
  open: true,
  at: { key: SCM_DIFF, n: 1 },
  height: 0.45,
  expanded: false,
  onExpand: () => {},
  onClose: () => {},
  onSeen: () => {},
  onDecide: async () => {},
  ...more,
})

const by = { agent: 'Coder', at: '2026-11-27T22:16:00', conversation_id: 'c1' }
/** The Workspace's open files (not its Files / Changes tabs). */
const tabs = () => screen.getByRole('tablist', { name: 'Open files' })
/** The project's git as the top bar read it: what the bar's strip stands on. */
const top: GitStatus = {
  branch: 'feat/halve',
  changed: 1,
  worktrees: [],
  branches: [],
  current: null,
  switch_blocked: null,
  reports: [],
}
let get: ReturnType<typeof vi.spyOn>
/** How many times the diff was read. */
const reads = () => get.mock.calls.filter(([path]) => String(path).includes('/changes/diff')).length
beforeEach(() => {
  localStorage.clear()
  useScm.setState({ diff: { path: 'src/calc.py', side: 'staged', by }, asked: 0 })
  useApp.setState({ gitBranch: 'feat/halve', filesOpen: true })
  get = vi.spyOn(api, 'get').mockImplementation(async (path: string) => {
    if (path.includes('/changes/diff'))
      return { diff: `--- a/x\n+++ b/x\n@@ -1 +1 @@\n-old line\n+new line of ${path}` } as never
    // (the project's folders and what git says changed: nothing, here)
    return null as never
  })
})
afterEach(() => {
  vi.restoreAllMocks()
  useScm.setState({ diff: null, open: false, git: null, gitOf: null })
  useApp.setState({ conv: null })
})

it("shows the bar's diff in the Workspace: the file's side, titled with its path, the side, the branch and who", async () => {
  render(<FilesWindow {...props()} />)
  const window = screen.getByRole('region', { name: 'Workspace' })
  expect(await within(window).findByText(/new line of/)).toBeInTheDocument()
  expect(get).toHaveBeenCalledWith('/projects/p/changes/diff?path=src%2Fcalc.py&side=staged')
  expect(within(window).getByRole('tab', { name: 'calc.py (Staged)' })).toHaveAttribute('aria-selected', 'true')
  expect(within(window).getByText('src/calc.py').closest('p')).toHaveTextContent(
    /^src\/calc\.py · Staged · feat\/halve · Coder · /,
  )
  // Read again with each of the bar's reads (a stage, a commit, Read git again).
  const before = reads()
  act(() => useScm.getState().readAgain())
  await waitFor(() => expect(reads()).toBe(before + 1))
  // Another file of the bar's, on its working tree's side: the same tab, its name and its diff.
  act(() => useScm.setState({ diff: { path: 'README.md', side: 'worktree', by: null } }))
  expect(await within(window).findByRole('tab', { name: 'README.md (Changes)' })).toBeInTheDocument()
  expect(within(tabs()).getAllByRole('tab')).toHaveLength(1)
  await waitFor(() => expect(get).toHaveBeenCalledWith('/projects/p/changes/diff?path=README.md&side=worktree'))
  expect(within(window).getByText('README.md').closest('p')).toHaveTextContent(/^README\.md · Changes · feat\/halve$/)
})

it('closes by its ✕ - the tab goes, and the focus is back on its row in the bar', async () => {
  // (the bar's row, as SourceControl draws it)
  const bar = document.createElement('aside')
  bar.className = 'scm'
  bar.innerHTML = '<button data-diff="staged:src/calc.py">src/calc.py</button>'
  document.body.append(bar)
  render(<FilesWindow {...props()} />)
  await screen.findByText(/new line of/)
  await userEvent.click(screen.getByRole('button', { name: 'Close the diff' }))
  expect(useScm.getState().diff).toBeNull()
  expect(within(tabs()).queryByRole('tab')).toBeNull()
  expect(screen.getByText('Pick a file in the tree.')).toBeInTheDocument()
  await waitFor(() => expect(bar.querySelector('button')).toHaveFocus())
  bar.remove()
})

it("closes as the bar says it has nothing left on that side, and as the Workspace closes; its tab's own × too", async () => {
  const { rerender } = render(<FilesWindow {...props()} />)
  await screen.findByText(/new line of/)
  act(() => useScm.setState({ diff: null }))
  expect(within(tabs()).queryByRole('tab')).toBeNull()
  // Opened again, then the Workspace closed (its ✕, Esc): the diff is closed with it.
  act(() => useScm.setState({ diff: { path: 'src/calc.py', side: 'staged', by } }))
  rerender(<FilesWindow {...props({ at: { key: SCM_DIFF, n: 2 } })} />)
  await screen.findByRole('tab', { name: 'calc.py (Staged)' })
  act(() => useApp.setState({ filesOpen: false }))
  rerender(<FilesWindow {...props({ at: { key: SCM_DIFF, n: 2 }, open: false })} />)
  expect(useScm.getState().diff).toBeNull()
  // The tab's × (Delete, from the keyboard) closes it too.
  act(() => useScm.setState({ diff: { path: 'src/calc.py', side: 'staged', by } }))
  act(() => useApp.setState({ filesOpen: true }))
  rerender(<FilesWindow {...props({ at: { key: SCM_DIFF, n: 3 } })} />)
  const tab = await screen.findByRole('tab', { name: 'calc.py (Staged)' })
  tab.focus()
  await userEvent.keyboard('{Delete}')
  expect(useScm.getState().diff).toBeNull()
  expect(within(tabs()).queryByRole('tab')).toBeNull()
})

it.each([
  ['open', true],
  ['closed', false],
])('reads its diff again as git moves under it - a turn ends, a change is applied - the bar %s', async (_, open) => {
  useScm.setState({ open, git: top, gitOf: 'p' })
  useApp.setState({ conv: convState({ runs: [run('r1')] }) })
  render(
    <>
      <SourceControl projectId="p" />
      <FilesWindow {...props()} />
    </>,
  )
  await screen.findByText(/new line of/)
  expect(screen.queryAllByRole('complementary', { name: 'Source control' })).toHaveLength(open ? 1 : 0)
  const before = reads()
  act(() =>
    useApp.setState({ conv: convState({ runs: [run('r1', 'completed', { ended_at: '2026-11-28T00:00:01Z' })] }) }),
  )
  await waitFor(() => expect(reads()).toBeGreaterThan(before))
  const after = reads()
  act(() =>
    useApp.setState({
      conv: convState({
        runs: [run('r1', 'completed', { ended_at: '2026-11-28T00:00:01Z' })],
        fileChanges: [fileChange('f1', 'r1', { path: 'src/calc.py', status: 'applied' })],
      }),
    }),
  )
  await waitFor(() => expect(reads()).toBeGreaterThan(after))
})

it('is closed where the Workspace is made anew without it - back from a branch looked at, another chat: no row stays marked', async () => {
  const { rerender } = render(<FilesWindow key="the chat" {...props()} />)
  await screen.findByText(/new line of/)
  expect(useScm.getState().diff).not.toBeNull()
  // (Look, then Back to the project: a Workspace of the project anew, asked for nothing of the bar's)
  rerender(<FilesWindow key="back from a branch" {...props({ at: { key: null, n: 2 } })} />)
  expect(useScm.getState().diff).toBeNull()
  expect(within(tabs()).queryByRole('tab')).toBeNull()
})

it('opens wide, over the canvas, as an editor opens a diff in its main area - Shrink puts it back, Expand again', async () => {
  const onExpand = vi.fn()
  const { rerender } = render(<FilesWindow {...props({ onExpand })} />)
  const window = screen.getByRole('region', { name: 'Workspace' })
  await screen.findByText(/new line of/)
  expect(window).toHaveClass('view-panel-wide')
  // (beside the open chat, its message box in sight: theme/scm.css's view-panel-scm - not the Expand's whole stage)
  expect(window).toHaveClass('view-panel-scm')
  rerender(<FilesWindow {...props({ onExpand, expanded: true })} />)
  expect(window).toHaveClass('view-panel-wide')
  expect(window).not.toHaveClass('view-panel-scm')
  rerender(<FilesWindow {...props({ onExpand })} />)
  await userEvent.click(screen.getByRole('button', { name: 'Shrink workspace' }))
  expect(window).not.toHaveClass('view-panel-wide')
  await userEvent.click(screen.getByRole('button', { name: 'Expand workspace' }))
  expect(window).toHaveClass('view-panel-wide')
  // (the window's own Expand is the chat's to keep: not asked for this)
  expect(onExpand).not.toHaveBeenCalled()
  // Another tab of it: as the window was.
  act(() => useScm.setState({ diff: null }))
  expect(window).not.toHaveClass('view-panel-wide')
})

it('opens with its files folded - the code has the window - a button away; a window opened another way has them in sight', async () => {
  const { rerender } = render(<FilesWindow key="the bar's diff" {...props()} />)
  await screen.findByText(/new line of/)
  expect(screen.queryByRole('tree')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Show files' }))
  expect(screen.getByRole('tree')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Hide files' })).toHaveFocus()
  // The Workspace's own Expand, on the bar's diff: as it was.
  rerender(<FilesWindow key="expanded" {...props({ expanded: true })} />)
  expect(await screen.findByRole('tree')).toBeInTheDocument()
  // Opened on nothing of the bar's: as it was.
  rerender(<FilesWindow key="another way" {...props({ at: { key: null, n: 2 } })} />)
  expect(screen.getByRole('tree')).toBeInTheDocument()
})

it("is closed as the project changes under it - a chat moved to another: nothing of the old one's is read under the new", async () => {
  useScm.setState({ git: top, gitOf: 'p' })
  // (as the app lays them: the Workspace in the chat, the bar's strip after it - the Workspace made anew on the
  // project, asked for the bar's diff still)
  const both = (id: string) => (
    <>
      <FilesWindow key={id} {...props({ project: { id, root_path: `C:/work/${id}` } })} />
      <SourceControl projectId={id} />
    </>
  )
  const { rerender } = render(both('p'))
  await screen.findByText(/new line of/)
  rerender(both('q'))
  await waitFor(() => expect(useScm.getState().diff).toBeNull())
  expect(get.mock.calls.filter(([path]) => String(path).startsWith('/projects/q/changes/diff'))).toEqual([])
  expect(within(tabs()).queryByRole('tab')).toBeNull()
})

/** A commit of the Graph open in the Workspace, its files as the server lists them (or refuses). */
const SHA = 'ab12cd3'.padEnd(40, '0')
function openCommit(files: { path: string; status: string }[] | null) {
  get.mockImplementation(async (path: string) => {
    if (path.includes('/changes/diff?path=big.py')) throw new Error('too large to show: over 256 KB')
    if (path.includes('/changes/diff')) return { diff: `@@ -1 +1 @@\n-old line\n+new line of ${path}` } as never
    return (path.endsWith(`/changes?ref=${SHA}`) ? files : null) as never
  })
  useScm.setState({ diff: { path: SHA, side: 'commit', subject: 'Add halve(x)', by: null } })
  render(<FilesWindow {...props()} />)
}

it('shows a commit of the Graph: its files, the first one’s diff open, another’s read as it is opened', async () => {
  openCommit([
    { path: 'src/calc.py', status: 'M' },
    { path: 'big.py', status: 'A' },
  ])
  expect(screen.getByRole('tab', { name: 'ab12cd3 (Commit)' })).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByText('ab12cd3').closest('p')).toHaveTextContent(/^ab12cd3 · Add halve\(x\)$/)
  expect(await screen.findByText(/new line of/)).toBeInTheDocument()
  expect(get).toHaveBeenCalledWith(`/projects/p/changes/diff?path=src%2Fcalc.py&ref=${SHA}`)
  expect(reads()).toBe(1)
  // (Asked about, its lines are said to be of this file in this commit: not of the file as it is now.)
  const asked = screen.getByText(/new line of/).closest('[data-ask]')
  expect(asked).toHaveAttribute('data-ask', 'src/calc.py')
  expect(asked).toHaveAttribute('data-ask-commit', 'ab12cd3')
  expect(asked!.parentElement!.closest('[data-ask]')).toHaveAttribute('data-ask-commit', 'ab12cd3')
  await userEvent.click(screen.getByText('big.py'))
  expect(await screen.findByText('too large to show: over 256 KB')).toBeInTheDocument()
  // A read of git leaves it open: a commit has no side to run out of.
  act(() => keepDiff({ staged: [], changed: [], untracked: [] } as unknown as GitState))
  expect(useScm.getState().diff?.path).toBe(SHA)
})

it.each([
  ['no file to show', [], /No file to show/],
  ['a part not in this copy', null, /git could not compare this commit/],
])('says so of a commit with %s', async (_, files, said) => {
  openCommit(files)
  expect(await screen.findByText(said)).toBeInTheDocument()
})

it('lists the first 200 files of a commit, and says how many more it has', async () => {
  openCommit(Array.from({ length: 203 }, (_, n) => ({ path: `f${n}.py`, status: 'A' })))
  expect(await screen.findByText('and 3 more files, not listed here')).toBeInTheDocument()
  expect(screen.getAllByRole('group')).toHaveLength(200)
})
