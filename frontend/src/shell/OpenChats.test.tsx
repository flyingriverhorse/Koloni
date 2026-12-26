import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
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
  wrote: false,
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
function tabs(over: Partial<Props> = {}) {
  const on = {
    onOpen: vi.fn(),
    onOpenChat: vi.fn(),
    onClose: vi.fn(),
    onOpenFolder: vi.fn(async (path: string) => folder('new', path.split('\\').at(-1)!)),
    onBrowse: vi.fn(async (path: string | null): Promise<FolderBrowse> => ({
      path: path ?? 'C:\\work',
      parts: [
        { name: 'C:\\', path: 'C:' },
        { name: 'work', path: 'C:\\work' },
      ],
      shortcuts: [],
      entries: [],
      more: false,
    })),
  }
  const own = {
    project: projects[0],
    conversation: null,
    onFolders: vi.fn(),
    onDefault: vi.fn(),
    onMove: vi.fn(),
    onPart: vi.fn(),
    onNew: vi.fn(async () => {}),
  }
  render(
    <div className="app">
      <OpenChats
        tabs={['p', 'none', 'q']}
        conversations={conversations}
        projects={projects}
        board={board}
        openTab="p"
        chatId="a"
        title="Fix the greeting"
        own={own}
        {...on}
        {...over}
      />
    </div>,
  )
  return { ...on, own }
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
  expect(none.parentElement).toHaveClass('open-chat-waits')
  expect(p.parentElement).not.toHaveClass('open-chat-waits')
})

test('a project with a chat at Full access says so on its tab and in its panel', async () => {
  const open = { ...conversations[0], permission_mode: 'full_access' as const }
  tabs({ conversations: [open, ...conversations.slice(1)] })
  const tab = screen.getByRole('tab', { selected: true })
  expect(tab).toHaveAccessibleName('greeter, a chat at Full access')
  expect(tab).toHaveTextContent('Full access')
  await userEvent.click(tab)
  expect(screen.getByRole('dialog', { name: 'This project' })).toHaveTextContent(
    'A chat of it runs commands without asking.',
  )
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

test('the only tab cannot be closed: its chat is on the canvas; one closed while its chat is open is still shown', async () => {
  const on = tabs({ tabs: [] })
  const only = screen.getByRole('tab', { name: 'greeter', selected: true })
  only.focus()
  await userEvent.keyboard('{Delete}')
  expect(on.onClose).not.toHaveBeenCalled()
  await userEvent.click(only)
  expect(screen.getByRole('dialog', { name: 'This project' })).not.toHaveTextContent('Close this tab')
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

test('the tabs with no room are in a "+N" list, which says how many of them wait; each opens and closes there', async () => {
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
  const on = tabs({ openTab: 'q' })
  act(() => resized(OPEN_W + ADD_W + MORE_W))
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
  act(() => resized(OPEN_W + ADD_W + MORE_W + TAB_W))
  expect(screen.getByRole('button', { name: '1 more open project, 1 waiting' })).toBeInTheDocument()
})
