import { act, render, renderHook, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Board, Command, Project, ProjectEntry, View } from '../api/types'
import { ChatPanel } from '../chat/ChatPanel'
import { useScm } from '../git/scm'
import { applyEvent, type ConvState } from '../state/applyEvent'
import { resetStoreForTests, useApp } from '../state/store'
import { agent, command, convState, fileChange, run, toolCall, view } from '../test-fixtures'
import { useViews, viewsStamp } from './views'
import { WorkArea } from './WorkArea'

const lead = agent('r1', 'running', { id: 'r1', name: 'Lead' })
const project = { id: 'p', root_path: 'C:/work/koloni' }
/** The chat, and what stands beside it. */
const Page = () => (
  <>
    <ChatPanel />
    <WorkArea />
  </>
)
const entry = (name: string, kind: ProjectEntry['kind'] = 'file'): ProjectEntry => ({ name, kind, size: null })
/** The project on disk, folder by folder ('' the root); the views the server lists. */
const disk: Record<string, ProjectEntry[]> = {
  '': [entry('src', 'dir'), entry('README.md'), entry('hello.py')],
  src: [entry('a.py')],
}
let viewsListed: View[] = []
/** The requests made, by address. */
let asked: string[] = []
beforeEach(() => {
  localStorage.clear()
  resetStoreForTests()
  viewsListed = []
  asked = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      asked.push(url)
      const where = new URL(url, 'http://app')
      const answers: [string, unknown][] = [
        ['/changes', null],
        ['/files', disk[where.searchParams.get('path') ?? ''] ?? []],
        ['/file', { text: "print('hi')\n", size: 10, binary: false, too_large: false }],
        ['/views', viewsListed],
        ['/diff', { diff: '' }],
      ]
      const said = answers.find(([end]) => where.pathname.endsWith(end))
      return new Response(JSON.stringify(said ? said[1] : {}), { status: 200 })
    }),
  )
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const treeOf = () => screen.getByRole('tree', { name: 'Files' })
const treeItems = () =>
  within(treeOf())
    .getAllByRole('treeitem')
    .map(i => i.getAttribute('aria-label') ?? i.textContent)
/** The tabs over the middle: Canvas, Workspace, and the files'. */
const row = () => screen.getByRole('tablist', { name: 'Canvas, Workspace and open files' })
const workspace = () => within(row()).getByRole('tab', { name: /^Workspace/ })
const tabs = () =>
  within(row())
    .getAllByRole('tab')
    .map(t => t.textContent)
    .slice(2) // (Canvas and Workspace)
/** The × on a tab: drawn on it for the mouse, out of what a screen reader reads (Delete closes it from the keyboard). */
const closeOf = (name: string) =>
  userEvent.click(
    screen
      .getAllByRole('tab')
      .find(tab => tab.textContent === name)!
      .querySelector('.view-tab-close')!,
  )

test('Esc goes to the Canvas, the focus on its tab; the files stay on their tabs', async () => {
  opened()
  render(<Page />)
  act(() => useApp.getState().openFiles('hello.py'))
  const hello = within(row()).getByRole('tab', { name: 'hello.py' })
  within(screen.getByRole('region', { name: 'Workspace' }))
    .getByRole('button', { name: 'More' })
    .focus()
  await userEvent.keyboard('{Escape}')
  const canvas = within(row()).getByRole('tab', { name: 'Canvas' })
  expect(canvas).toHaveAttribute('aria-selected', 'true')
  await waitFor(() => expect(canvas).toHaveFocus())
  expect(screen.queryByRole('region', { name: 'Workspace' })).toBeNull()
  await userEvent.click(hello)
  expect(screen.getByRole('region', { name: 'Workspace' })).toBeVisible()
})

test('the views are read again when a change is made or decided', () => {
  const made = convState({ fileChanges: [fileChange('f1', 'r1', { status: 'proposed' })] })
  const decided = convState({ fileChanges: [fileChange('f1', 'r1', { status: 'applied' })] })
  expect(viewsStamp(made)).not.toBe(viewsStamp(convState()))
  expect(viewsStamp(decided)).not.toBe(viewsStamp(made))
})

test('the views are read again when a file is put there with no call of its own: one a command made (R161)', () => {
  const before = convState()
  expect(
    viewsStamp(applyEvent(before, 7, 'view.shown', { id: 'v1', path: 'docs/note.docx', agent_id: 'a1', note: null })),
  ).not.toBe(viewsStamp(before))
})

test('the list of the conversation left, come after the first list of the one opened, is dropped: what is shown there next is new', async () => {
  let late: ((views: View[]) => void) | null = null
  let listed: View[] = []
  const get = vi
    .spyOn(api, 'get')
    .mockImplementation(
      path =>
        (path === '/conversations/old/views' ? new Promise(done => (late = done)) : Promise.resolve(listed)) as never,
    )
  const at = (id: string, over: Partial<ConvState> = {}) =>
    convState({ conversation: { ...convState().conversation, id }, ...over })
  const { result, rerender } = renderHook(({ conv }) => useViews(conv, false), { initialProps: { conv: at('old') } })
  await waitFor(() => expect(late).not.toBeNull())
  rerender({ conv: at('new') })
  await waitFor(() => expect(get).toHaveBeenCalledWith('/conversations/new/views'))
  await act(async () => late!([view('v0', 'old.html')]))
  listed = [view('v1', 'chart.png', { status: 'shown' })]
  rerender({ conv: at('new', { toolCalls: [toolCall('t1', 'r1', 'show', 'succeeded')] }) })
  await waitFor(() => expect(result.current.fresh).toEqual(['v1']), { timeout: 3000 })
})

// --- the tabs beside the chat -----------------------------------------------------------------

const board = (waiting: number): Board => ({
  backlog_waiting: 0,
  limit: null,
  running: 0,
  conflicts: [],
  conversations: [
    { conversation_id: 'c', title: 'One', agents: [], merges_pending: waiting, turn: null, unseen: false },
  ],
})
function opened(more: Parameters<typeof convState>[0] = {}) {
  const conv = convState({ runs: [run('r1', 'running')], agents: [lead], ...more })
  useApp.setState({ conv, projectId: 'p', projects: [{ ...project, name: 'koloni' } as Project] })
  return conv
}

test('Workspace is a tab beside the Canvas - in the chat no button for it -: with the number that waits for you as the Board counts it, glowing while something waits and the Canvas is shown; a plain chat has none', async () => {
  opened()
  render(<Page />)
  // (the Board not read yet: no number, nothing to glow for)
  expect(workspace()).toHaveTextContent(/^Workspace$/)
  expect(workspace()).not.toHaveClass('glow')
  act(() => useApp.setState({ everywhere: board(2) }))
  expect(workspace()).toHaveAccessibleName('Workspace 2 waiting')
  expect(workspace()).toHaveClass('glow')
  expect(screen.queryByRole('button', { name: /^(Workspace|Files|Preview)/ })).toBeNull()
  await userEvent.click(workspace())
  expect(workspace()).not.toHaveClass('glow')
  expect(screen.getByRole('region', { name: 'Workspace' })).toBeVisible()
  act(() => useApp.setState({ projectId: null }))
  expect(screen.queryByRole('tablist', { name: 'Canvas, Workspace and open files' })).toBeNull()
})

test('the tabs from the keyboard: one tab stop; arrows, Home and End go from one to the next, Delete closes a file’s and the focus goes to the one before it', async () => {
  opened()
  render(<Page />)
  for (const file of ['a.py', 'b.py', 'c.py']) act(() => useApp.getState().openFiles(file))
  const tab = (name: string) => within(row()).getByRole('tab', { name })
  tab('c.py').focus()
  await userEvent.keyboard('{ArrowLeft}')
  await waitFor(() => expect(tab('b.py')).toHaveFocus())
  expect(tab('b.py')).toHaveAttribute('aria-selected', 'true')
  expect(
    within(row())
      .getAllByRole('tab')
      .filter(one => one.tabIndex === 0),
  ).toEqual([tab('b.py')])
  await userEvent.keyboard('{Delete}')
  await waitFor(() => expect(tab('a.py')).toHaveFocus())
  expect(tabs()).toEqual(['a.py', 'c.py'])
  await userEvent.keyboard('{Home}')
  await waitFor(() => expect(tab('Canvas')).toHaveFocus())
  // (Canvas and Workspace stay)
  await userEvent.keyboard('{Delete}')
  await userEvent.keyboard('{ArrowLeft}')
  await waitFor(() => expect(tab('c.py')).toHaveFocus())
})

test('Close all from three files on; Hide files, Full width and Show the chat for the one shown - Full width closes Source control’s window too, and Show the chat brings it back', async () => {
  opened()
  render(<Page />)
  const button = (name: string) => screen.queryByRole('button', { name })
  expect([button('Full width'), button('Hide files'), button('Close all')]).toEqual([null, null, null])
  for (const file of ['a.py', 'b.py']) act(() => useApp.getState().openFiles(file))
  expect(button('Close all')).toBeNull()
  act(() => useApp.getState().openFiles('c.py'))
  expect(button('Close all')).not.toBeNull()
  act(() => useScm.setState({ open: true }))
  await userEvent.click(button('Full width')!)
  expect(document.querySelector('.chat')).toHaveClass('chat-closed')
  expect(useScm.getState().open).toBe(false)
  await userEvent.click(button('Show the chat')!)
  expect(document.querySelector('.chat')).not.toHaveClass('chat-closed')
  expect(useScm.getState().open).toBe(true)
  useScm.setState({ open: false })
  await userEvent.click(button('Close all')!)
  expect(tabs()).toEqual([])
  await userEvent.click(workspace())
  await userEvent.click(button('Hide files')!)
  expect(screen.queryByRole('tree')).toBeNull()
  await userEvent.click(button('Show files')!)
  expect(treeOf()).toBeInTheDocument()
})

test('a file asked for from outside has the middle to itself; one picked in the list keeps the list beside it', async () => {
  opened()
  render(<Page />)
  act(() => useApp.getState().openFiles('hello.py'))
  expect(screen.queryByRole('tree')).toBeNull()
  await userEvent.click(workspace())
  await userEvent.click(await within(treeOf()).findByRole('treeitem', { name: 'README.md' }))
  expect(within(row()).getByRole('tab', { name: 'README.md' })).toHaveAttribute('aria-selected', 'true')
  expect(treeOf()).toBeInTheDocument()
  expect(tabs()).toEqual(['hello.py', 'README.md'])
})

/** An agent shows a file: the views listed again with it on top. */
function shows(conv: ReturnType<typeof opened>, path: string, n: number, status: View['status'] = 'shown') {
  viewsListed = [view(`v${n}`, path, { status }), ...viewsListed]
  const show = toolCall(`t${n}`, 'r1', 'show', 'succeeded')
  act(() => useApp.setState({ conv: { ...conv, toolCalls: [...(useApp.getState().conv?.toolCalls ?? []), show] } }))
}

test('what an agent shows opens on its tab in front of the Canvas, the focus left in the message box; with a file in front the next only comes on a tab, marked till opened; what it only wrote is new in the Workspace', async () => {
  const conv = opened()
  render(<Page />)
  await waitFor(() => expect(asked).toContain('/api/conversations/c/views'), { timeout: 3000 })
  const box = screen.getByLabelText('Message')
  box.focus()
  shows(conv, 'one.html', 1)
  await waitFor(() => expect(screen.getByRole('region', { name: 'Workspace' })).toBeVisible(), { timeout: 3000 })
  expect(screen.getByRole('tab', { name: 'one.html' })).toHaveAttribute('aria-selected', 'true')
  expect(box).toHaveFocus()
  // a file in front: the next is on a tab, marked, till it is opened
  shows(conv, 'two.html', 2)
  const marked = await screen.findByRole('tab', { name: 'two.html new' }, { timeout: 3000 })
  expect(screen.getByRole('tab', { name: 'one.html' })).toHaveAttribute('aria-selected', 'true')
  expect(workspace()).toHaveAccessibleName('Workspace')
  await userEvent.click(marked)
  await waitFor(() => expect(marked).toHaveAccessibleName('two.html'))
  // the Workspace in front: it comes to the front
  await userEvent.click(workspace())
  shows(conv, 'three.html', 3)
  await waitFor(
    () => expect(screen.getByRole('tab', { name: 'three.html' })).toHaveAttribute('aria-selected', 'true'),
    { timeout: 3000 },
  )
  // written, not shown: no tab, new in the Workspace and dotted in its list
  shows(conv, 'four.html', 4, 'applied')
  await waitFor(() => expect(workspace()).toHaveAccessibleName('Workspace new'), { timeout: 3000 })
  expect(tabs()).toEqual(['one.html', 'two.html', 'three.html'])
  await userEvent.click(workspace())
  expect(await within(treeOf()).findByRole('treeitem', { name: /^four\.html new/ })).toBeInTheDocument()
}, 15_000) // (the list is read a second after each file shown)

test('on a phone the first tab is the chat, always open; what an agent shows comes on a tab beside it, marked, not over what you write', async () => {
  vi.stubGlobal('matchMedia', (query: string) => ({ matches: query === '(max-width: 800px)' }))
  const conv = opened()
  act(() => useApp.setState({ chatOpen: false }))
  render(<Page />)
  await waitFor(() => expect(asked).toContain('/api/conversations/c/views'), { timeout: 3000 })
  expect(document.querySelector('.chat')).not.toHaveClass('chat-closed')
  shows(conv, 'one.html', 1)
  expect(await screen.findByRole('tab', { name: 'one.html new' }, { timeout: 3000 })).toBeInTheDocument()
  expect(within(row()).getByRole('tab', { name: 'Chat' })).toHaveAttribute('aria-selected', 'true')
})

test('a change that waits for you, new on the list, does not open Workspace a second time: its run’s stop brings it up once', async () => {
  const conv = opened()
  render(<Page />)
  await waitFor(() => expect(asked).toContain('/api/conversations/c/views'), { timeout: 3000 })
  viewsListed = [view('v1', 'AGENTS.md', { status: 'proposed' }), ...viewsListed]
  const show = toolCall('t1', 'r1', 'show', 'succeeded')
  act(() => useApp.setState({ conv: { ...conv, toolCalls: [...conv.toolCalls, show] } }))
  await waitFor(() => expect(asked.filter(one => one === '/api/conversations/c/views').length).toBe(2), {
    timeout: 3000,
  })
  expect(screen.queryByRole('region', { name: 'Workspace' })).toBeNull()
})

test('a file whose change waits for you says so on its tab, till it is the one shown', async () => {
  opened({ fileChanges: [fileChange('f1', 'r1', { path: 'a.py', status: 'proposed' })] })
  render(<Page />)
  act(() => useApp.getState().bringFile('a.py', false))
  expect(within(row()).getByRole('tab', { name: 'Canvas' })).toHaveAttribute('aria-selected', 'true')
  await userEvent.click(within(row()).getByRole('tab', { name: 'a.py waits for you' }))
  expect(within(row()).getByRole('tab', { name: 'a.py' })).toHaveAttribute('aria-selected', 'true')
})

test('"View diff" and a change that waits open Workspace at that file', async () => {
  opened({
    fileChanges: [fileChange('f1', 'r1', { path: 'src\\a.py', status: 'applied', diff: '@@ -1 +1 @@\n-x\n+y\n' })],
  })
  render(<Page />)
  act(() => useApp.getState().openChange('f1'))
  expect(screen.getByRole('region', { name: 'Workspace' })).toBeVisible()
  expect(screen.getByRole('tab', { name: 'a.py' })).toHaveAttribute('aria-selected', 'true')
  // closed and asked again, it opens on it again
  await closeOf('a.py')
  expect(screen.queryByRole('region', { name: 'Workspace' })).toBeNull()
  act(() => useApp.getState().openChange('f1'))
  expect(screen.getByRole('region', { name: 'Workspace' })).toBeVisible()
})

const server = (id: string, over: Partial<Command> = {}) =>
  command(id, 'r1', {
    command: 'npm run dev',
    keep_running: true,
    status: 'running',
    exit_code: null,
    ended_at: null,
    preview_url: 'http://localhost:5173/',
    ...over,
  })
test('no Preview button: a server opens Workspace by itself once its address is known, under Previews', async () => {
  const conv = opened()
  render(<Page />)
  expect(screen.queryByRole('button', { name: /^Preview/ })).not.toBeInTheDocument()
  // (what is there when the list is first read is not new)
  await waitFor(() => expect(asked).toContain('/api/conversations/c/views'), { timeout: 3000 })
  // starting, with no address yet: nothing to show - it is new on the tab
  act(() => useApp.setState({ conv: { ...conv, commands: [server('k1', { preview_url: null })] } }))
  expect(await screen.findByRole('tab', { name: 'Workspace new' })).toBeInTheDocument()
  expect(document.getElementById('files-window')).not.toBeVisible()
  act(() => useApp.setState({ conv: { ...conv, commands: [server('k1')] } }))
  await waitFor(() => expect(screen.getByRole('region', { name: 'Workspace' })).toBeVisible())
  expect(tabs()).toEqual(['localhost:5173'])
  await userEvent.click(workspace())
  expect(treeItems()[0]).toBe('Previews')
})

test('K-dallar: the project switched to another branch, the Workspace reads its folders again - not what it read on the one before', async () => {
  opened()
  render(<Page />)
  act(() => useApp.setState({ gitBranch: 'main' }))
  act(() => useApp.getState().openFiles())
  await waitFor(() => expect(asked.filter(one => one === '/api/projects/p/files?path=')).toHaveLength(1))
  // (as the git map says it: a branch read after another one)
  act(() => useApp.setState(s => ({ gitBranch: 'feature', gitSwitches: s.gitSwitches + 1 })))
  await waitFor(() => expect(asked.filter(one => one === '/api/projects/p/files?path=')).toHaveLength(2))
})

test('the project’s branch first read as the page loads keeps the file picked before it in the Workspace', async () => {
  // (Seen 20 Nov: a file picked right after the page loaded was let go.)
  opened()
  render(<Page />)
  act(() => useApp.getState().openFiles())
  await userEvent.click(await within(treeOf()).findByRole('treeitem', { name: 'hello.py' }))
  act(() => useApp.setState({ gitBranch: 'main' })) // (git answered: no switch)
  expect(screen.getByRole('heading', { name: 'hello.py' })).toBeInTheDocument()
  expect(within(treeOf()).getByRole('treeitem', { name: 'hello.py' })).toHaveAttribute('aria-selected', 'true')
})
