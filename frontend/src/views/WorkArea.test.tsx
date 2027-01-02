import { act, render, renderHook, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Board, Command, Project, ProjectEntry, View } from '../api/types'
import { ChatPanel } from '../chat/ChatPanel'
import { PlanCard } from '../chat/PlanCard'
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
const entry = (name: string, kind: ProjectEntry['kind'] = 'file'): ProjectEntry => ({
  name,
  kind,
  size: null,
  secret: false,
})
/** The project on disk, folder by folder ('' the root); the views the server lists. */
const disk: Record<string, ProjectEntry[]> = {
  '': [entry('src', 'dir'), entry('README.md'), entry('hello.py')],
  src: [entry('a.py')],
}
let viewsListed: View[] = []
/** What an address that ends so answers instead. */
let answers: Record<string, { said: unknown; status: number }> = {}
const answer = (end: string, said: unknown, status = 200) => (answers[end] = { said, status })
/** The requests made, by address. */
let asked: string[] = []
beforeEach(() => {
  localStorage.clear()
  resetStoreForTests()
  viewsListed = []
  answers = {}
  asked = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      asked.push(url)
      const where = new URL(url, 'http://app')
      const own = Object.entries(answers).find(([end]) => where.pathname.endsWith(end))?.[1]
      if (own) return new Response(JSON.stringify(own.said), { status: own.status })
      const usual: [string, unknown][] = [
        ['/changes', null],
        ['/files', disk[where.searchParams.get('path') ?? ''] ?? []],
        ['/file', { text: "print('hi')\n", size: 10, binary: false, too_large: false }],
        ['/views', viewsListed],
        ['/diff', { diff: '' }],
      ]
      const said = usual.find(([end]) => where.pathname.endsWith(end))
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

const proposal = (design = false) =>
  run('r1', 'completed', {
    plan_turn: true,
    plan: { design, text: '# Aim\n\n1. Read it\n2. Write it', status: 'proposed', model_id: 'm', strongest: false },
  })

test('Open wide reads the plan as Markdown, follows boxes and edits, and makes no request', async () => {
  const plan = proposal()
  opened({ runs: [plan] })
  render(
    <>
      <PlanCard run={plan} onDecide={vi.fn()} />
      <WorkArea />
    </>,
  )
  await waitFor(() => expect(asked.some(url => url.endsWith('/views'))).toBe(true))
  asked = []
  await userEvent.click(screen.getByRole('button', { name: 'Open wide' }))
  const tab = within(row()).getByRole('tab', { name: 'Plan' })
  expect(tab).toHaveAttribute('aria-selected', 'true')
  await waitFor(() => expect(tab).toHaveFocus())
  const wide = within(screen.getByRole('region', { name: 'Workspace' }))
  expect(wide.getByText('A draft. Approve or change it on its card in the chat.')).toBeVisible()
  expect(wide.getByRole('heading', { name: 'Aim' })).toBeVisible()
  expect(wide.getByText('Read it')).toBeVisible()
  await userEvent.click(screen.getByRole('checkbox', { name: 'Read it' }))
  expect(wide.queryByText(/Read it/)).toBeNull()
  expect(wide.getByText('Write it')).toBeVisible()
  await userEvent.type(screen.getByRole('textbox', { name: 'Add to the plan' }), 'Check it')
  expect(wide.getByText('Check it')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const edit = screen.getByRole('textbox', { name: 'Plan' })
  await userEvent.clear(edit)
  expect(wide.queryByText('Write it')).toBeNull()
  await userEvent.type(edit, '# Revised')
  expect(wide.getByRole('heading', { name: 'Revised' })).toBeVisible()
  expect(asked).toEqual([])
})

test('a cleared edit stays empty on the card and in its tab when I come back', async () => {
  const plan = proposal()
  opened({ runs: [plan] })
  const card = <PlanCard run={plan} onDecide={vi.fn()} />
  const { rerender } = render(card)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.clear(screen.getByRole('textbox', { name: 'Plan' }))
  rerender(null)
  rerender(
    <>
      {card}
      <WorkArea />
    </>,
  )
  expect(screen.getByRole('textbox', { name: 'Plan' })).toHaveValue('')
  expect(screen.getByRole('button', { name: 'Approve edited plan' })).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Open wide' }))
  expect(screen.getByRole('group', { name: 'Plan' })).not.toHaveTextContent('Read it')
})

test('a stale card can still be read without a project, and Escape goes back', async () => {
  const plan = proposal()
  const conv = convState({ runs: [plan, run('next')] })
  useApp.setState({ conv: { ...conv, conversation: { ...conv.conversation, project_id: null } }, projectId: null })
  render(
    <>
      <PlanCard run={plan} stale onDecide={vi.fn()} />
      <WorkArea />
    </>,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Open wide' }))
  const wide = screen.getByRole('group', { name: 'Plan' })
  expect(wide).toHaveTextContent('Read it')
  expect(within(wide).getByRole('status')).toHaveTextContent(
    'You can approve it once the answer being written now is over',
  )
  expect(wide).not.toHaveTextContent('Approve or change')
  wide.focus()
  await userEvent.keyboard('{Escape}')
  expect(wide).not.toBeInTheDocument()
  await waitFor(() => expect(within(row()).getByRole('tab', { name: 'Canvas' })).toHaveFocus())
})

test.each([
  ['approved', 'Approved.'],
  ['rejected', 'Turned down.'],
] as const)('a design stays readable when %s and disappears with its chat', async (status, line) => {
  const design = proposal(true)
  const conv = opened({ runs: [design] })
  render(
    <>
      <PlanCard run={design} onDecide={vi.fn()} />
      <WorkArea />
    </>,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Open wide' }))
  expect(tabs()).toEqual(['Design'])
  const decided = { ...design, plan: { ...design.plan!, status, text: '# On record' } }
  act(() => useApp.setState({ conv: { ...conv, runs: [decided] } }))
  expect(screen.getByText(line)).toBeVisible()
  expect(screen.getByRole('heading', { name: 'On record' })).toBeVisible()
  act(() => useApp.setState({ conv: convState({ conversation: { ...conv.conversation, id: 'other' } }) }))
  expect(tabs()).toEqual([])
  expect(screen.queryByText('On record')).toBeNull()
  expect(within(row()).getByRole('tab', { name: 'Canvas' })).toHaveAttribute('aria-selected', 'true')
})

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

/** An agent shows a file: the views listed again with it on top. Or only wrote it, or a command of its made it. */
function shows(conv: ReturnType<typeof opened>, path: string, n: number, how: 'show' | 'write' | 'command' = 'show') {
  viewsListed = [view(`v${n}`, path, { status: how === 'write' ? 'applied' : 'shown' }), ...viewsListed]
  const result = how === 'show' ? `shown: ${path} is in the view beside the chat` : null
  const show = { ...toolCall(`t${n}`, 'r1', 'show', 'succeeded'), result }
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
  shows(conv, 'four.html', 4, 'write')
  await waitFor(() => expect(workspace()).toHaveAccessibleName('Workspace new'), { timeout: 3000 })
  expect(tabs()).toEqual(['one.html', 'two.html', 'three.html'])
  await userEvent.click(workspace())
  expect(await within(treeOf()).findByRole('treeitem', { name: /^four\.html new/ })).toBeInTheDocument()
}, 15_000) // (the list is read a second after each file shown)

test('a file that was there before comes on its tab as an agent shows it, and again each time it is shown', async () => {
  viewsListed = [view('v1', 'docs/notes.md', { status: 'applied' })]
  const conv = opened()
  render(<Page />)
  await waitFor(() => expect(asked).toContain('/api/conversations/c/views'), { timeout: 3000 })
  expect(tabs()).toEqual([])
  const said = {
    ...toolCall('t1', 'r1', 'show', 'succeeded'),
    result: 'shown: docs/notes.md is in the view beside the chat',
  }
  const calls = (...ids: string[]) =>
    act(() => useApp.setState({ conv: { ...conv, toolCalls: ids.map(id => ({ ...said, id })) } }))
  calls('t1')
  const tab = await screen.findByRole('tab', { name: 'notes.md' })
  await waitFor(() => expect(tab).toHaveAttribute('aria-selected', 'true'))
  await userEvent.click(screen.getByRole('tab', { name: 'Canvas' }))
  expect(tab).toHaveAttribute('aria-selected', 'false')
  // F999, F1000, F1002: the Canvas they went to stays for this answer, whatever is shown in it and in one an agent's
  // report woke; in the next what is shown comes in front again
  calls('t1', 't2')
  await waitFor(() => expect(tab).toHaveAccessibleName('notes.md new'), { timeout: 3000 })
  const before = asked.length
  conv.runs = [...conv.runs, run('woke', 'running', { woken: true })]
  calls('t1', 't2', 't3')
  await waitFor(() => expect(asked.length).toBeGreaterThan(before), { timeout: 3000 })
  expect(tab).toHaveAttribute('aria-selected', 'false')
  conv.runs = [...conv.runs, run('next')]
  calls('t1', 't2', 't3', 't4')
  await waitFor(() => expect(tab).toHaveAttribute('aria-selected', 'true'))
}, 15_000)

// Only what is put there on purpose comes in front: a half-done .docx of a sub-agent's took the Canvas away, and the line
// being written on it. K346: nor does a picture a checker takes to look.
test.each(['report.docx', '.koloni/browser/shots/a.png', '.koloni/images/a1-t1/a.png'])(
  'what a command made, or an agent took to look (%s), comes on a tab, marked, behind the one in front, till it is shown',
  async path => {
    const conv = opened()
    render(<Page />)
    await waitFor(() => expect(asked).toContain('/api/conversations/c/views'), { timeout: 3000 })
    shows(conv, path, 1, 'command')
    const name = path.split('/').pop()!
    const tab = await screen.findByRole('tab', { name: `${name} new` }, { timeout: 3000 })
    expect(screen.getByRole('tab', { name: 'Canvas' })).toHaveAttribute('aria-selected', 'true')
    const show = { ...toolCall('t9', 'r1', 'show', 'succeeded'), result: `shown: ${path} is in the view` }
    act(() => useApp.setState({ conv: { ...conv, toolCalls: [show] } }))
    await waitFor(() => expect(tab).toHaveAttribute('aria-selected', 'true'))
  },
)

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

test('on a phone the Canvas is a tab of its own between the chat and the Workspace, in a plain chat too; wide again it is the one Canvas', async () => {
  let narrow = true
  const told = new Set<() => void>()
  vi.stubGlobal('matchMedia', (query: string) => ({
    get matches() {
      return narrow && query === '(max-width: 800px)'
    },
    addEventListener: (_: string, one: () => void) => told.add(one),
    removeEventListener: (_: string, one: () => void) => told.delete(one),
  }))
  const names = () =>
    within(row())
      .getAllByRole('tab')
      .map(one => one.textContent)
  const last = () => document.querySelector('.work-row-canvas')
  opened()
  render(<Page />)
  expect(names()).toEqual(['Chat', 'Canvas', 'Workspace'])
  expect(last()).not.toBeVisible()
  await userEvent.click(within(row()).getByRole('tab', { name: 'Canvas' }))
  expect(document.querySelector('.work-row')).toHaveAttribute('data-map')
  expect(last()).toBeVisible()
  // (a turn picked in the Canvas's own list does not take you to the chat)
  act(() => useApp.getState().showTurn('r1'))
  expect(within(row()).getByRole('tab', { name: 'Canvas' })).toHaveAttribute('aria-selected', 'true')
  // (an agent picked in the chat, or a file: the inspector lies over the Canvas, so that comes)
  act(() => useApp.getState().showTab(''))
  act(() => useApp.getState().select('agent:a1'))
  expect(within(row()).getByRole('tab', { name: 'Canvas' })).toHaveAttribute('aria-selected', 'true')
  // (put away, the tab stays)
  await userEvent.click(within(row()).getByRole('tab', { name: 'Chat' }))
  act(() => useApp.getState().select(null))
  expect(within(row()).getByRole('tab', { name: 'Chat' })).toHaveAttribute('aria-selected', 'true')
  await userEvent.click(within(row()).getByRole('tab', { name: 'Canvas' }))
  act(() => {
    narrow = false
    for (const one of told) one()
  })
  expect(names()).toEqual(['Canvas', 'Workspace'])
  expect(document.querySelector('.work-row')).not.toHaveAttribute('data-map')
  expect(within(row()).getByRole('tab', { name: 'Canvas' })).toHaveAttribute('aria-selected', 'true')
  act(() => {
    narrow = true
    useApp.setState({ projectId: null, projects: [] })
    for (const one of told) one()
  })
  expect(names()).toEqual(['Chat', 'Canvas'])
  await userEvent.click(within(row()).getByRole('tab', { name: 'Canvas' }))
  expect(last()).toBeVisible()
})

test('a proposed change alone does not open Workspace', async () => {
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

test('"View diff" opens Workspace at the file', async () => {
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

test('what is shown while the user writes on the Canvas is marked on its tab, and the Canvas stays', async () => {
  const conv = opened()
  render(
    <>
      <form className="drawn-do">
        <input aria-label="Anything to add?" />
      </form>
      <Page />
    </>,
  )
  await waitFor(() => expect(asked).toContain('/api/conversations/c/views'), { timeout: 3000 })
  screen.getByLabelText('Anything to add?').focus()
  act(() => useApp.setState({ conv: { ...conv, commands: [server('k1')] } }))
  expect(await within(row()).findByRole('tab', { name: /^localhost:5173/ })).toHaveAttribute('aria-selected', 'false')
  expect(screen.getByLabelText('Anything to add?')).toHaveFocus()
  // (Nor does it come in front by itself once they are done.)
  act(() => screen.getByLabelText('Anything to add?').blur())
  expect(within(row()).getByRole('tab', { name: 'Canvas' })).toHaveAttribute('aria-selected', 'true')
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

test('a server tab leaves the branch, a file stays on it', async () => {
  opened({ commands: [server('k1')] })
  render(<Page />)
  const tab = (name: RegExp) => within(row()).getByRole('tab', { name })
  act(() => useApp.getState().bringFile('preview:k1', false))
  act(() => useApp.getState().bringFile('README.md', false))
  act(() => useApp.getState().lookAt('refs/heads/other'))
  // (a file with nothing of the kind is looked at on the branch)
  await userEvent.click(tab(/^README\.md/))
  expect(screen.getByRole('button', { name: 'Back to the project' })).toBeInTheDocument()
  await userEvent.click(tab(/^localhost:5173/))
  expect(screen.queryByRole('button', { name: 'Back to the project' })).toBeNull()
  // (nor does a tab that closes leave the branch's words over a server's page)
  act(() => useApp.getState().showTab('zz.py'))
  act(() => useApp.getState().lookAt('refs/heads/other'))
  act(() => useApp.getState().showTab('README.md'))
  await closeOf('README.md')
  expect(within(row()).getByRole('tab', { name: /^localhost:5173/ })).toHaveAttribute('aria-selected', 'true')
  expect(screen.queryByRole('button', { name: 'Back to the project' })).toBeNull()
})

test('a file of a change you said no to, that you edited since, is not said to be the agent’s', async () => {
  opened({
    fileChanges: [fileChange('f1', 'r1', { status: 'rejected', path: 'src/a.py', diff: '@@ -1 +1 @@\n-a\n+b' })],
  })
  answer('/changes', [{ path: 'src/a.py', status: 'M' }])
  render(<Page />)
  act(() => useApp.getState().openFiles('src/a.py'))
  const space = screen.getByRole('region', { name: 'Workspace' })
  await waitFor(() => expect(asked.some(one => one.includes('/changes/diff'))).toBe(true))
  await waitFor(() => expect(space.querySelector('.viewer')).toHaveTextContent('changed, 0 added, 0 removed'))
  expect(space.querySelector('.viewer')).not.toHaveTextContent(/by Orchestrator|Rejected/)
  // (one that met your edit is no more the agent's text, but still says so)
  const met = fileChange('f1', 'r1', { status: 'conflict', path: 'src/a.py', diff: '@@ -1 +1 @@\n-a\n+b' })
  act(() => useApp.setState(s => ({ conv: { ...s.conv!, fileChanges: [met] } })))
  await waitFor(() => expect(space.querySelector('.viewer')).toHaveTextContent('Conflict — file changed on disk'))
  expect(space.querySelector('.viewer')).not.toHaveTextContent('by Orchestrator')
})

test('git that could not be read is said, not that nothing changed; asked again it is shown', async () => {
  opened()
  answer('/changes', { detail: 'git took too long' }, 504)
  render(<Page />)
  act(() => useApp.getState().openFiles())
  expect(await screen.findByRole('heading', { name: 'What changed could not be read' })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Nothing changed' })).toBeNull()
  answer('/changes', [{ path: 'hello.py', status: 'M' }])
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByRole('heading', { name: 'What changed' })).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'hello.py' })).toBeInTheDocument()
})

test('what an agent changed that git does not list stands under What changed, said to be so', async () => {
  opened({
    fileChanges: [
      fileChange('f1', 'r1', { status: 'applied', path: 'out/x.txt' }),
      fileChange('f2', 'r1', { status: 'rejected', path: 'no.txt' }),
    ],
  })
  answer('/changes', [])
  render(<Page />)
  act(() => useApp.getState().openFiles())
  expect(await screen.findByRole('region', { name: 'out/x.txt' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Changed by this chat’s agents, not listed by git' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Git lists no changes' })).toBeInTheDocument()
  expect(screen.queryByText(/Nothing changed|The folder is as/)).toBeNull()
  expect(screen.queryByRole('region', { name: 'no.txt' })).toBeNull()
})

test('on a phone another chat opened shows the chat; on a wide page, and as the page first loads, the tab stays', async () => {
  let narrow = false
  vi.stubGlobal('matchMedia', () => ({ matches: narrow, addEventListener() {}, removeEventListener() {} }))
  vi.stubGlobal(
    'EventSource',
    class {
      addEventListener() {}
      close() {}
    },
  )
  const opens = async (id: string) => {
    const conversation = { ...convState().conversation, id, project_id: 'p' }
    const lists = ['messages', 'runs', 'tool_calls', 'file_changes', 'commands', 'agents', 'channel_messages']
    const more = ['questions', 'discussions', 'discussion_posts', 'board_posts']
    const none = Object.fromEntries([...lists, ...more].map(list => [list, []]))
    answer(`/conversations/${id}`, { ...none, conversation, last_event_id: 0 })
    for (const list of ['/conversations', '/projects']) answer(list, [])
    await act(() => useApp.getState().openConversation(id))
    return useApp.getState().middles.p.at
  }
  opened()
  useApp.getState().openFiles('hello.py')
  useApp.setState({ ready: true })
  expect(await opens('c2')).toBe('hello.py')
  narrow = true
  expect(await opens('c2')).toBe('hello.py')
  expect(await opens('c3')).toBe('')
  useApp.getState().openFiles('hello.py')
  useApp.setState({ ready: false })
  expect(await opens('c4')).toBe('hello.py')
})
