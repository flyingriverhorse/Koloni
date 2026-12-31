import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { Board, FolderBrowse, ListedConversation, Project } from '../api/types'
import { boardTurn, convState } from '../test-fixtures'
import { OpenChats } from './OpenChats'
import { ADD_W, MORE_W, OPEN_W, TAB_W } from './openTabs'

type BoardConversation = Board['conversations'][number]
const listed = (id: string, title: string, project_id: string | null = null): ListedConversation => ({
  ...convState().conversation,
  id,
  title,
  project_id,
  kept: false,
  reports: 0,
  backlog_task: null,
  answered: false,
})
const onBoard = (id: string, over: Partial<BoardConversation> = {}): BoardConversation => ({
  conversation_id: id,
  title: id,
  agents: [],
  merges_pending: 0,
  unseen: false,
  turn: null,
  ...over,
})
const folder = (id: string, name: string) =>
  ({ id, name, root_path: `C:\\work\\${name}`, created_at: '2026-10-01T00:00:00Z' }) as Project
const projects = [folder('p', 'greeter'), folder('q', 'docs')]
const conversations = [
  listed('a', 'Fix the greeting', 'p'),
  listed('b', 'Write the docs'),
  listed('c', 'Tidy the tests', 'q'),
]
const board = {
  conversations: [
    onBoard('a', { turn: boardTurn('r', 'completed', 't') }),
    onBoard('b', { merges_pending: 1 }),
    onBoard('c', { turn: boardTurn('s', 'running', null) }),
  ],
  backlog_waiting: 0,
} as unknown as Board

type Props = Parameters<typeof OpenChats>[0]
const own = () => ({
  project: projects[0],
  conversation: null,
  onFolders: vi.fn(),
  onDefault: vi.fn(),
  onMove: vi.fn(),
  onPart: vi.fn(),
  onNew: vi.fn(async () => {}),
})
function tabs(over: Partial<Props> = {}) {
  const on = {
    onOpen: vi.fn(),
    onOpenChat: vi.fn(),
    onClose: vi.fn(),
    onOpenFolder: vi.fn(async (path: string) => folder('new', path.split('\\').at(-1)!)),
    onBrowse: vi.fn(async (path: string | null): Promise<FolderBrowse> => ({
      path: path ?? 'C:\\work',
      blocked: null,
      parts: [
        { name: 'C:\\', path: 'C:' },
        { name: 'work', path: 'C:\\work' },
      ],
      shortcuts: [],
      entries: [],
      more: false,
    })),
  }
  const its = own()
  const row = (more: Partial<Props>) => (
    <div className="app">
      <OpenChats
        tabs={['p', 'none', 'q']}
        conversations={conversations}
        projects={projects}
        board={board}
        openTab="p"
        chatId="a"
        title="Fix the greeting"
        own={its}
        {...on}
        {...over}
        {...more}
      />
    </div>
  )
  const { rerender } = render(row({}))
  return { ...on, own: its, again: (more: Partial<Props>) => rerender(row(more)) }
}
const tabList = () => screen.getByRole('tablist', { name: 'Open projects' })

afterEach(() => vi.unstubAllGlobals())

test('each tab is a project: its folder\'s name, or "No folder", and how its chats stand; one where a chat waits for you says so in words', () => {
  tabs()
  const [p, none, q] = within(tabList()).getAllByRole('tab')
  expect(p).toHaveAccessibleName('greeter')
  expect(p).toHaveTextContent(/^greeter$/)
  expect(p).toHaveAttribute('aria-selected', 'true')
  expect(none).toHaveAccessibleName('No folder, waits for you')
  expect(none).toHaveTextContent(/^No folderwaits$/)
  expect(q).toHaveAccessibleName('docs, working')
})

test('a project with a chat at Full access says so on its tab and in its panel', async () => {
  const open = { ...conversations[0], permission_mode: 'full_access' as const }
  tabs({ conversations: [open, ...conversations.slice(1)] })
  const tab = screen.getByRole('tab', { selected: true })
  expect(tab).toHaveAccessibleName('greeter, this chat at Full access')
  expect(tab).toHaveTextContent(/^greeterFull access$/)
  await userEvent.click(tab)
  expect(screen.getByRole('dialog', { name: 'This project' })).toHaveTextContent(
    'A chat of it runs commands without asking.',
  )
})

test('a tab does not read as the open chat’s own level where only others run at Full access: it says how many', () => {
  const full = (chat: ListedConversation) => ({ ...chat, permission_mode: 'full_access' as const })
  const other = full(listed('d', 'Ship it', 'p'))
  const on = tabs({ conversations: [conversations[0], other, conversations[1], full(conversations[2])] })
  const [open, , docs] = within(tabList()).getAllByRole('tab')
  expect(open).toHaveTextContent(/^greeter1 chat at Full access$/)
  expect(open).toHaveAccessibleName('greeter, 1 chat at Full access')
  expect(docs).toHaveTextContent(/^docs1 chat at Full access$/)
  expect(docs).toHaveAccessibleName('docs, working, 1 chat at Full access')
  on.again({ conversations: [conversations[0], other, full(listed('e', 'Sign it', 'p'))] })
  expect(open).toHaveTextContent(/^greeter2 chats at Full access$/)
  // the open one too: its own level is what counts
  on.again({ conversations: [full(conversations[0]), other] })
  expect(open).toHaveTextContent(/^greeterFull access$/)
})

test("a click goes to a tab's project; the open one's opens its panel, whose Close this tab closes no chat", async () => {
  const on = tabs()
  await userEvent.click(screen.getByRole('tab', { name: /^No folder/ }))
  expect(on.onOpen).toHaveBeenCalledWith('none')
  // the open one is not read again
  const open = screen.getByRole('tab', { name: 'greeter' })
  await userEvent.click(open)
  expect(on.onOpen).toHaveBeenCalledTimes(1)
  expect(open).toHaveAttribute('aria-expanded', 'true')
  const panel = screen.getByRole('dialog', { name: 'This project' })
  expect(panel).toHaveTextContent('Its chats and files stay.')
  await userEvent.click(within(panel).getByRole('button', { name: 'Close this tab' }))
  expect(on.onClose).toHaveBeenCalledWith('p')
  expect(screen.queryByRole('dialog')).toBeNull()
  // (the focus on the neighbour that opens in its place)
  await waitFor(() => expect(screen.getByRole('tab', { name: /^No folder/ })).toHaveFocus())
})

test('the tabs are one tab stop: the arrows, Home and End move along them, Enter opens one, Delete closes it; the chat’s name comes next', async () => {
  const on = tabs()
  await userEvent.tab()
  const [p, none, q] = screen.getAllByRole('tab')
  expect(p).toHaveFocus()
  await userEvent.keyboard('{ArrowRight}')
  expect(none).toHaveFocus()
  // (the focus only: opening one reads a chat and draws its canvas)
  expect(on.onOpen).not.toHaveBeenCalled()
  await userEvent.keyboard('{End}')
  expect(q).toHaveFocus()
  await userEvent.keyboard('{ArrowRight}')
  expect(p).toHaveFocus()
  await userEvent.keyboard('{ArrowLeft}{Home}{ArrowRight}{Enter}')
  expect(on.onOpen).toHaveBeenCalledWith('none')
  await userEvent.keyboard('{Delete}')
  expect(on.onClose).toHaveBeenCalledWith('none')
  // (not the open one's: the focus goes to the open one)
  await waitFor(() => expect(p).toHaveFocus())
  await userEvent.tab()
  expect(screen.getByRole('button', { name: 'Chat: Fix the greeting' })).toHaveFocus()
})

test('the last tab closes as any other, by Delete and from its panel; then "+" stands alone, with the focus, and opens a project', async () => {
  // (a chat open whose tab is not remembered has it all the same)
  const on = tabs({ tabs: [] })
  const last = screen.getByRole('tab', { name: 'greeter', selected: true })
  on.onClose.mockImplementationOnce(() => {})
  on.onClose.mockImplementationOnce(() => on.again({ tabs: [], openTab: null, chatId: null }))
  last.focus()
  await userEvent.keyboard('{Delete}')
  expect(on.onClose).toHaveBeenLastCalledWith('p')
  await userEvent.click(last)
  await userEvent.click(screen.getByRole('button', { name: 'Close this tab' }))
  expect(on.onClose).toHaveBeenCalledTimes(2)
  expect(screen.queryByRole('tablist')).toBeNull()
  const add = screen.getByRole('button', { name: 'Open a project' })
  await waitFor(() => expect(add).toHaveFocus())
  expect(screen.getAllByRole('button')).toEqual([add])
  await userEvent.click(add)
  const offered = screen.getByRole('dialog', { name: 'Open a project' })
  await userEvent.click(within(offered).getByRole('button', { name: /^greeter/ }))
  expect(on.onOpen).toHaveBeenCalledWith('p')
})

test('× closes a tab that is not open, no chat with it; the open one has none', async () => {
  const on = tabs()
  expect(within(tabList()).queryByRole('button', { name: 'Close greeter' })).toBeNull()
  await userEvent.click(within(tabList()).getByRole('button', { name: 'Close docs' }))
  expect(on.onClose).toHaveBeenCalledWith('q')
  expect(on.onOpen).not.toHaveBeenCalled()
})

test('the chat’s other folders are counted on the open tab, and in its name', () => {
  const lists = { also_in: ['D:\\docs'], read_in: ['C:\\api', 'D:\\docs'] }
  tabs({ own: { ...own(), conversation: { ...convState().conversation, ...lists } } })
  const open = screen.getByRole('tab', { selected: true })
  expect(open).toHaveAccessibleName('greeter, and 2 more folders in this chat')
  expect(open).toHaveTextContent('greeter+2')
})

test('another chat opened from elsewhere closes the project’s panel and the chat’s; what was refused there goes with it', async () => {
  const onMove = vi.fn(async () => Promise.reject(new ApiError(409, 'this chat changed files')))
  const { again } = tabs({ own: { ...own(), onMove } })
  const project = () => screen.getByRole('tab', { selected: true })
  await userEvent.click(project())
  await userEvent.click(screen.getByRole('button', { name: 'Change main folder' }))
  await userEvent.click(screen.getByRole('button', { name: /^docsC:/ }))
  expect(await screen.findByRole('alert')).toHaveTextContent('this chat changed files')
  again({ chatId: 'x' })
  expect(screen.queryByRole('dialog')).toBeNull()
  await userEvent.click(project())
  expect(screen.queryByRole('alert')).toBeNull()
  await userEvent.keyboard('{Escape}')
  await userEvent.click(screen.getByRole('button', { name: /^Chat: / }))
  again({ chatId: 'y' })
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('a new chat refused is said in the chat’s panel; a chat not read yet is not said to have no answer', async () => {
  tabs({
    board: null,
    own: { ...own(), onNew: vi.fn(async () => Promise.reject(new ApiError(422, 'the folder is gone'))) },
  })
  await userEvent.click(screen.getByRole('button', { name: /^Chat: / }))
  const panel = screen.getByRole('dialog', { name: 'Chats of this project' })
  expect(panel).not.toHaveTextContent('no answer yet')
  await userEvent.click(within(panel).getByRole('button', { name: 'New chat' }))
  expect(await within(panel).findByRole('alert')).toHaveTextContent('the folder is gone')
})

test('the chat’s name opens the project’s latest chats, five at most, with how each stands, and New chat; Escape gives the focus back', async () => {
  const many = ['d', 'e', 'f', 'g', 'h'].map(id => listed(id, `Chat ${id}`, 'p'))
  const away = { ...listed('z', 'Put away', 'p'), archived_at: '2026-10-24T10:00:00Z' }
  const waiting = { ...board, conversations: [...board.conversations, onBoard('d', { merges_pending: 1 })] }
  const on = tabs({ conversations: [away, ...conversations, ...many], board: waiting })
  const name = screen.getByRole('button', { name: 'Chat: Fix the greeting' })
  await userEvent.click(name)
  const panel = screen.getByRole('dialog', { name: 'Chats of this project' })
  expect(
    within(panel)
      .getAllByRole('listitem')
      .map(li => li.textContent),
  ).toEqual([
    'Fix the greetingopen now, done',
    'Chat dwaits for you',
    'Chat eno answer yet',
    'Chat fno answer yet',
    'Chat gno answer yet',
  ])
  await userEvent.keyboard('{Escape}')
  expect(name).toHaveFocus()
  await userEvent.click(name)
  await userEvent.click(screen.getByRole('button', { name: /^Chat d/ }))
  expect(on.onOpenChat).toHaveBeenCalledExactlyOnceWith('d')
  await userEvent.click(name)
  await userEvent.click(screen.getByRole('button', { name: 'New chat' }))
  expect(on.own.onNew).toHaveBeenCalledWith('p')
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('"+" lists only projects that are not open, a folder of the computer and a chat without one', async () => {
  const on = tabs({ tabs: ['p'] })
  const add = screen.getByRole('button', { name: 'Open another project' })
  await userEvent.click(add)
  const panel = () => screen.getByRole('dialog', { name: 'Open another project' })
  const offered = () =>
    within(panel())
      .getAllByRole('button')
      .map(b => b.textContent)
  expect(offered()).toEqual([
    expect.stringMatching(/^docsC:\\work\\docs · /),
    'Choose a folder on this computerAny folder can be a project',
    'Chat without a folderOnly talk: no files, no commands',
  ])
  await userEvent.click(within(panel()).getByRole('button', { name: /^docs/ }))
  expect(on.onOpen).toHaveBeenLastCalledWith('q')
  expect(screen.queryByRole('dialog')).toBeNull()
  await userEvent.click(add)
  await userEvent.click(within(panel()).getByRole('button', { name: /^Chat without a folder/ }))
  expect(on.onOpen).toHaveBeenLastCalledWith('none')
  cleanup()
  // Every one open: the folder of the computer alone.
  tabs()
  await userEvent.click(screen.getByRole('button', { name: 'Open another project' }))
  expect(offered()).toEqual([expect.stringMatching(/^Choose a folder/)])
})

test('a folder chosen on the computer is made a project and gone to; the browser cancelled gives the focus back to "+"', async () => {
  const on = tabs()
  const add = screen.getByRole('button', { name: 'Open another project' })
  const choose = async () => {
    await userEvent.click(add)
    await userEvent.click(screen.getByRole('button', { name: /^Choose a folder/ }))
    return screen.findByRole('dialog', { name: 'Open a folder' })
  }
  await userEvent.click(within(await choose()).getByRole('button', { name: 'Cancel' }))
  await waitFor(() => expect(add).toHaveFocus())
  const browser = await choose()
  // beside the open tab's folder
  expect(on.onBrowse).toHaveBeenCalledWith('C:\\work')
  await userEvent.click(within(browser).getByRole('button', { name: 'Open "work"' }))
  expect(on.onOpenFolder).toHaveBeenCalledWith('C:\\work')
  expect(on.onOpen).toHaveBeenLastCalledWith('new')
  expect(screen.queryByRole('dialog')).toBeNull()
})

/** The row's width, as a test sets it. */
function measured() {
  let resized: (width: number) => void = () => {}
  vi.stubGlobal(
    'ResizeObserver',
    class {
      constructor(on: (entries: { contentRect: { width: number } }[]) => void) {
        resized = width => on([{ contentRect: { width } }])
      }
      observe() {}
      disconnect() {}
    },
  )
  return (width: number) => act(() => resized(width))
}

test('the last of "+N" closed there closes its panel, the focus on the open tab: the next Escape is not swallowed', async () => {
  const resize = measured()
  const { again } = tabs({ tabs: ['p', 'q'] })
  resize(OPEN_W + ADD_W + MORE_W)
  await userEvent.click(screen.getByRole('button', { name: '1 more open project' }))
  await userEvent.click(screen.getByRole('button', { name: 'Close docs' }))
  again({ tabs: ['p'] })
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.getByRole('tab')).toHaveFocus()
  const onKey = vi.fn()
  window.addEventListener('keydown', onKey)
  await userEvent.keyboard('{Escape}')
  window.removeEventListener('keydown', onKey)
  expect(onKey).toHaveBeenCalled()
})

test('the tabs with no room are in a "+N" list, which says how many of them wait; each opens and closes there', async () => {
  const resize = measured()
  const on = tabs({ openTab: 'q' })
  resize(OPEN_W + ADD_W + MORE_W)
  expect(screen.getAllByRole('tab')).toHaveLength(1)
  expect(screen.getByRole('tab')).toHaveAccessibleName('docs, working')
  const more = screen.getByRole('button', { name: '2 more open projects, 1 waiting' })
  expect(more).toHaveTextContent('+21 waits')
  expect(screen.getByRole('button', { name: 'Open another project' })).toBeInTheDocument()
  await userEvent.click(more)
  const list = screen.getByRole('dialog', { name: 'More open projects' })
  await userEvent.click(within(list).getByRole('button', { name: 'Close greeter' }))
  expect(on.onClose).toHaveBeenCalledWith('p')
  expect(list).toHaveFocus()
  await userEvent.click(within(list).getByRole('button', { name: 'No folder, waits for you' }))
  expect(on.onOpen).toHaveBeenCalledWith('none')
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  // Room for one more: the other stays in the list, and says it waits only where it does.
  resize(OPEN_W + ADD_W + MORE_W + TAB_W)
  expect(screen.getByRole('button', { name: '1 more open project, 1 waiting' })).toBeInTheDocument()
})

test('"Close the others" closes every tab but the one in front, in the bar and in the list, and leaves the focus on it', async () => {
  const resize = measured()
  const on = tabs()
  resize(OPEN_W + ADD_W + MORE_W + TAB_W)
  await userEvent.click(screen.getByRole('button', { name: /^1 more open project/ }))
  const close = screen.getByRole('button', { name: 'Close the others' })
  expect(close).toHaveAttribute('title', 'Close every tab but this one, their chats stay')
  await userEvent.click(close)
  expect(on.onClose.mock.calls).toEqual([['none'], ['q']])
  on.again({ tabs: ['p'] })
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.getByRole('tab')).toHaveFocus()
})

test('with no tab in front "Close the others" closes them all', async () => {
  const resize = measured()
  const on = tabs({ openTab: null })
  resize(ADD_W + MORE_W)
  await userEvent.click(screen.getByRole('button', { name: /^3 more open projects/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Close the others' }))
  expect(on.onClose.mock.calls).toEqual([['p'], ['none'], ['q']])
})
