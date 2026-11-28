import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { useApp } from '../state/store'
import { FilesWindow } from '../views/FilesWindow'
import { SCM_DIFF, useScm } from './scm'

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
let get: ReturnType<typeof vi.spyOn>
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
  useScm.setState({ diff: null })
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
  const reads = () => get.mock.calls.filter(([path]) => String(path).includes('/changes/diff')).length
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

it('opens wide, over the canvas, as an editor opens a diff in its main area - Shrink puts it back, Expand again', async () => {
  const onExpand = vi.fn()
  render(<FilesWindow {...props({ onExpand })} />)
  const window = screen.getByRole('region', { name: 'Workspace' })
  await screen.findByText(/new line of/)
  expect(window).toHaveClass('view-panel-wide')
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
