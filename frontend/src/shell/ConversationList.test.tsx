import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import type { Board, ListedConversation, Project, Run } from '../api/types'
import { readyItems } from '../ready/ready'
import { resetStoreForTests, scopeOf, useApp } from '../state/store'
import { boardTurn, conversation, convState, question, run } from '../test-fixtures'
import { ConversationList } from './ConversationList'

type BoardConversation = Board['conversations'][number]
const onBoard = (id: string, over: Partial<BoardConversation> = {}): BoardConversation => ({
  conversation_id: id,
  title: id,
  agents: [],
  merges_pending: 0,
  unseen: false,
  turn: null,
  ...over,
})
const asking = {
  id: 'x',
  name: 'Lead',
  status: 'waiting_approval' as const,
  role: 'Lead',
  provider_name: null,
  model_id: null,
  holds: [],
  copy: null,
  waiting_for: null,
  sign: null,
  last_event_at: null,
  in_tool: false,
  questions: 0,
  own_questions: 0,
  secrets: 0,
}

/** The comb, and what its cells of chats say, in their order: each named by its chat, how it stands and its marks. */
const comb = () => screen.getByRole('region', { name: 'Now' })
const cells = () =>
  within(comb())
    .getAllByRole('button')
    .map(cell => cell.getAttribute('aria-label') ?? cell.textContent)
const board = (...conversations: BoardConversation[]): Board => ({
  backlog_waiting: 0,
  limit: null,
  running: 0,
  conflicts: [],
  conversations,
})
const today = () => new Date().toISOString()

const listed = (id: string, title: string, kept: boolean): ListedConversation => ({
  ...convState().conversation,
  id,
  title,
  kept,
  reports: 0,
  backlog_task: null,
  answered: false,
})

test('a conversation with changes that were kept and are not decided yet says so, as its turn does', () => {
  render(
    <ConversationList
      conversations={[listed('a', 'Fix the greeting', true), listed('b', 'Write the docs', false)]}
      currentId="b"
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  const kept = screen.getByRole('button', { name: /^Fix the greeting/ })
  expect(kept).toHaveTextContent('changes kept')
  expect(screen.getByText('changes kept')).toHaveClass('tag')
  expect(screen.getByRole('button', { name: /^Write the docs/ })).not.toHaveTextContent('changes kept')
})

test('each row says its name and when it was last worked on; a long name is cut, whole in its title; the list is sorted by date or by name', async () => {
  const long =
    'A conversation with a long name about the greeting module, what the reviewer said of it and what is left to do'
  const conversations = [
    { ...listed('a', 'write the docs', false), updated_at: '2026-10-16T10:00:00Z' },
    { ...listed('b', long, false), updated_at: '2026-10-16T12:00:00Z' },
    { ...listed('c', 'Fix the greeting', false), updated_at: '2026-10-15T09:00:00Z' },
  ]
  render(
    <ConversationList
      conversations={conversations}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  const names = () => screen.getAllByRole('listitem').map(item => item.querySelector('.conv-row-title')!.textContent)
  const title = screen.getByText(long)
  expect(title).toHaveAttribute('title', long)
  expect(title).toHaveClass('conv-row-title')
  expect(screen.getByRole('button', { name: /^write the docs/ })).toHaveTextContent(/Oct 16/)
  // Newest first, as the server lists them; or by name.
  expect(names()).toEqual([long, 'write the docs', 'Fix the greeting'])
  expect(screen.getByLabelText('Sort by')).toHaveValue('date')
  await userEvent.selectOptions(screen.getByLabelText('Sort by'), 'Name')
  expect(names()).toEqual([long, 'Fix the greeting', 'write the docs'])
  await userEvent.selectOptions(screen.getByLabelText('Sort by'), 'Last activity')
  expect(names()).toEqual([long, 'write the docs', 'Fix the greeting'])
})

test('each chat says how it stands, in the comb or on its row, never in both: what waits and what works has a cell, the rest a row', () => {
  render(
    <ConversationList
      conversations={[
        { ...listed('a', 'Docs', false), updated_at: '2026-10-16T12:00:00Z' },
        { ...listed('b', 'Tests', false), updated_at: '2026-10-16T11:00:00Z' },
        { ...listed('c', 'Asks', false), updated_at: '2026-10-15T09:00:00Z' },
        { ...listed('d', 'Fresh', false), updated_at: '2026-10-14T09:00:00Z' },
      ]}
      board={board(
        onBoard('a', { turn: boardTurn('r1', 'completed', '2026-10-16T12:30:00Z') }),
        onBoard('b', { agents: [{ ...asking, status: 'running' }], turn: boardTurn('r2', 'running', null) }),
        onBoard('c', { agents: [asking], merges_pending: 1, turn: boardTurn('r3', 'waiting_approval', null) }),
        onBoard('d'),
      )}
      projects={[folder('p', 'shop')]}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  // (Asks: its cards not read yet - the Board says it waits.)
  expect(cells()).toEqual([
    expect.stringMatching(/^Asks\. Waits for your word/),
    expect.stringMatching(/^Tests\. At work: Orchestrator working/),
    'New chat in no folder',
  ])
  // Its state is in words on the cell too, never its colour alone; its folder, as every folder is shown.
  expect(within(comb()).getByRole('button', { name: /^Asks/ })).toHaveTextContent('AsksWaits for youshop')
  expect(within(comb()).getByRole('button', { name: /^Tests/ })).toHaveTextContent('TestsOrchestratorshop')
  const rows = screen.getAllByRole('listitem')
  expect(rows.map(row => row.querySelector('.conv-row-title')!.textContent)).toEqual(['Docs', 'Fresh'])
  expect(rows[0]).toHaveTextContent('Done')
  // never run: nothing made up
  expect(rows[1]).toHaveTextContent('No answer yet')
  // Each row's cell, beside its button: its label says how it stands.
  const marks = rows.map(row => within(row).getByRole('img'))
  expect(marks.map(mark => mark.getAttribute('aria-label'))).toEqual(['done', 'idle'])
  expect(marks.map(mark => mark.className)).toEqual(['cell cell-ok cell-full', 'cell cell-plain cell-none'])
  // the last activity is the turn's end where that is later than the conversation's last change
  expect(rows[0]).toHaveTextContent(
    new Date('2026-10-16T12:30:00Z').toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    }),
  )
})

test('a To-do list task’s chat has its symbol and its task’s state, unless the chat’s own state says the same', () => {
  const task = (id: string, status: NonNullable<ListedConversation['backlog_task']>['status'], waiting = false) => ({
    id,
    status,
    waiting,
  })
  const conversations = [
    { ...listed('a', 'Pin notes', false), backlog_task: task('t1', 'done') },
    { ...listed('b', 'Fix the module', false), backlog_task: task('t2', 'blocked') },
    { ...listed('c', 'Export to CSV', false), backlog_task: task('t3', 'review', true) },
    { ...listed('d', 'Plan sharing', false), backlog_task: task('t4', 'review') },
    listed('e', 'My own chat', false),
  ]
  render(
    <ConversationList
      conversations={conversations}
      board={board(onBoard('a', { turn: boardTurn('r1', 'completed', '2026-10-05T09:00:00Z') }))}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  const row = (name: string) => screen.getByRole('button', { name: new RegExp(`^(From the to-do list )?${name}`) })
  expect(within(row('Pin notes')).getByRole('img', { name: 'From the to-do list' })).toHaveAttribute(
    'title',
    'From the to-do list',
  )
  expect(within(row('My own chat')).queryByRole('img', { name: 'From the to-do list' })).toBeNull()
  // its own line already says "Done": not twice
  expect(row('Pin notes').textContent!.match(/done/gi)).toHaveLength(1)
  expect(within(row('Fix the module')).getByText('stuck')).toHaveClass('tag-warn')
  // (your word in honey, as its cell would be; stuck red-orange)
  expect(within(row('Export to CSV')).getByText('waits for you')).toHaveClass('tag-accent')
  expect(within(row('Plan sharing')).getByText('done?')).not.toHaveClass('tag-warn')
})

test('a search finds conversations by name; one is archived, stands under "Archived", and comes back', async () => {
  const onArchive = vi.fn().mockResolvedValue(undefined)
  const conversations = [
    listed('a', 'Fix the greeting', false),
    { ...listed('b', 'Watch the build', false), archived_at: '2026-10-17T08:00:00Z' },
  ]
  render(
    <ConversationList
      conversations={conversations}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={onArchive}
    />,
  )
  // The archived ones are folded away.
  const archived = screen.getByRole('region', { name: 'Archived' })
  expect(screen.getAllByRole('listitem')).toHaveLength(1)
  await userEvent.click(within(archived).getByRole('button', { name: 'Archived' }))
  expect(within(archived).getByRole('button', { name: /^Watch the build/ })).toBeInTheDocument()
  expect(screen.getAllByRole('listitem')).toHaveLength(2)

  await userEvent.click(screen.getByRole('button', { name: 'Archive Fix the greeting' }))
  expect(onArchive).toHaveBeenCalledWith('a', true)
  await userEvent.click(within(archived).getByRole('button', { name: 'Unarchive Watch the build' }))
  expect(onArchive).toHaveBeenCalledWith('b', false)

  await userEvent.type(screen.getByRole('searchbox', { name: 'Search conversations' }), 'GREET')
  expect(screen.getAllByRole('listitem')).toHaveLength(1)
  expect(screen.getByRole('button', { name: /^Fix the greeting/ })).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Archived' })).toBeNull()
  await userEvent.clear(screen.getByRole('searchbox', { name: 'Search conversations' }))
  // (Looked for by its name, an archived one is there without opening the fold.)
  await userEvent.click(
    within(screen.getByRole('region', { name: 'Archived' })).getByRole('button', { name: 'Archived' }),
  )
  await userEvent.type(screen.getByRole('searchbox', { name: 'Search conversations' }), 'watch')
  expect(screen.getAllByRole('listitem')).toHaveLength(1)
  await userEvent.type(screen.getByRole('searchbox', { name: 'Search conversations' }), ' nothing like it')
  expect(screen.getByText('No chat has that in its name.')).toBeInTheDocument()
})

test('those picked are archived together; only archived ones are deleted, after a yes that says how many, and what was not is said', async () => {
  const onArchive = vi.fn().mockResolvedValue(undefined)
  const onDelete = vi.fn().mockResolvedValue({
    deleted: ['b'],
    refused: [{ id: 'c', title: 'Nightly', why: 'an answer in it is at work or waits to start' }],
  })
  const away = (id: string, title: string) => ({ ...listed(id, title, false), archived_at: '2026-10-17T08:00:00Z' })
  const conversations = [
    listed('a', 'Docs', false),
    away('b', 'Old'),
    away('c', 'Nightly'),
    listed('d', 'Tests', false),
  ]
  render(
    <ConversationList
      conversations={conversations}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={onArchive}
      onDelete={onDelete}
    />,
  )
  const button = (name: RegExp) => screen.getByRole('button', { name })
  // Nothing to tick before Select is pressed; then the archived ones are there too.
  expect(screen.queryByRole('checkbox')).toBeNull()
  await userEvent.click(button(/^Select$/))
  expect(screen.getAllByRole('checkbox', { name: /^Select (Docs|Old|Nightly|Tests)$/ })).toHaveLength(4)
  expect(button(/^Archive selected/)).toBeDisabled()
  await userEvent.click(screen.getByRole('checkbox', { name: 'Select Docs' }))
  await userEvent.click(screen.getByRole('checkbox', { name: 'Select Tests' }))
  // (none of them is archived: none of them can be deleted)
  expect(button(/^Delete selected/)).toBeDisabled()
  await userEvent.click(button(/^Archive selected \(2\)/))
  expect(onArchive.mock.calls).toEqual([
    ['a', true],
    ['d', true],
  ])
  // All of those the list shows, then only the archived ones are deleted - not before a yes.
  await userEvent.click(screen.getByRole('checkbox', { name: 'Select all shown' }))
  // B-337: KOLONİ's own question, never the browser's.
  const browser = vi.spyOn(window, 'confirm')
  const asked = () =>
    screen.getByRole('alertdialog', {
      name: /^Delete 2 archived chats from KOLONİ\? This cannot be undone in KOLONİ\. Their messages/,
    })
  await userEvent.click(button(/^Delete selected \(2\)/))
  await userEvent.click(within(asked()).getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('alertdialog')).toBeNull()
  expect(onDelete).not.toHaveBeenCalled()
  await userEvent.click(button(/^Delete selected \(2\)/))
  await userEvent.click(within(asked()).getByRole('button', { name: 'Delete' }))
  expect(onDelete).toHaveBeenCalledWith(['b', 'c'])
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Nightly was not deleted: an answer in it is at work or waits to start',
  )
  expect(browser).not.toHaveBeenCalled()
  browser.mockRestore()
  // Cancel puts the boxes away, and what was ticked with them.
  await userEvent.click(button(/^Cancel$/))
  expect(screen.queryByRole('checkbox')).toBeNull()
  await userEvent.click(button(/^Select$/))
  expect(screen.getByRole('checkbox', { name: 'Select Nightly' })).not.toBeChecked()
})

test('a row says its last turn’s agents, model and tokens, where the Board has it', () => {
  const board: Board = {
    backlog_waiting: 0,
    limit: null,
    running: 0,
    conflicts: [],
    conversations: [
      onBoard('a', {
        turn: boardTurn('r1', 'completed', '2026-10-16T12:30:00Z', {
          agents: 3,
          provider_name: 'Local',
          model_id: 'qwen3',
          tokens: 12500,
        }),
      }),
    ],
  }
  render(
    <ConversationList
      conversations={[listed('a', 'Docs', false), listed('b', 'Other folder', false)]}
      board={board}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  expect(screen.getByRole('button', { name: /^Docs/ })).toHaveTextContent('3 agents · Local · qwen3 · 12,500 tokens')
  expect(screen.getByRole('button', { name: /^Other folder/ })).not.toHaveTextContent('tokens')
})

test('what the server refuses of an archive is said', async () => {
  const onArchive = vi.fn().mockRejectedValue(new Error('origin not allowed'))
  render(
    <ConversationList
      conversations={[listed('a', 'Docs', false)]}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={onArchive}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Archive Docs' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Docs could not be archived: origin not allowed')
})

test('an archived chat that waits for you is in the comb, said to be archived; the others stay under Archived', async () => {
  const away = (id: string, title: string) => ({ ...listed(id, title, false), archived_at: '2026-10-17T08:00:00Z' })
  render(
    <ConversationList
      conversations={[listed('a', 'Docs', false), away('b', 'Nightly'), away('c', 'Old')]}
      board={board(onBoard('a'), onBoard('b', { agents: [asking] }), onBoard('c'))}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  expect(cells()[0]).toBe('Nightly. Waits for your word, archived, A folder')
  const archived = screen.getByRole('region', { name: 'Archived' })
  await userEvent.click(within(archived).getByRole('button', { name: 'Archived' }))
  expect(within(archived).getAllByRole('listitem')).toHaveLength(1)
  expect(within(archived).getByRole('button', { name: /^Old/ })).toBeInTheDocument()
})

test('by last activity the rows fall under Today, Last 7 days and Older; by name it is one list', async () => {
  const ago = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString()
  const conversations = [
    { ...listed('a', 'Now', false), updated_at: new Date().toISOString() },
    { ...listed('b', 'Lately', false), updated_at: ago(3) },
    { ...listed('c', 'Long ago', false), updated_at: ago(30) },
  ]
  render(
    <ConversationList
      conversations={conversations}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  const under = (group: string) =>
    within(screen.getByRole('region', { name: group }))
      .getAllByRole('listitem')
      .map(item => item.querySelector('.conv-row-title')!.textContent)
  expect(screen.getAllByRole('heading', { level: 4 }).map(h => h.textContent)).toEqual([
    'Today',
    'Last 7 days',
    'Older',
  ])
  expect(under('Today')).toEqual(['Now'])
  expect(under('Last 7 days')).toEqual(['Lately'])
  expect(under('Older')).toEqual(['Long ago'])
  await userEvent.selectOptions(screen.getByLabelText('Sort by'), 'Name')
  expect(screen.queryByRole('heading', { level: 4 })).toBeNull()
  expect(screen.getAllByRole('listitem')).toHaveLength(3)
})

/** The comb's sentence before the Board is read: the first heading under the page's own. */
const UNREAD = 'How the chats stand is not read yet.'
const folder = (id: string, name: string) => ({ id, name, root_path: `C:\\work\\${name}` }) as Project
const inFolder = (id: string, project_id: string | null, updated_at: string): ListedConversation => ({
  ...listed(id, id, false),
  project_id,
  updated_at,
})

test('the chats are grouped by folder: the open chat’s first and open, the others closed - the one used last first, those with no folder last; each opens and closes', async () => {
  const conversations = [
    inFolder('plain talk', null, '2026-10-24T12:00:00Z'),
    inFolder('enemy AI', 'g', '2026-10-24T11:00:00Z'),
    inFolder('login tests', 'a', '2026-10-24T10:00:00Z'),
    inFolder('mermaid', 'a', '2026-10-22T10:00:00Z'),
  ]
  const shown = (currentId: string | null) =>
    render(
      <ConversationList
        conversations={conversations}
        projects={[folder('a', 'Skyulf-Agent'), folder('g', 'oyun-projesi')]}
        currentId={currentId}
        onOpen={() => {}}
        onNew={() => {}}
        onArchive={async () => {}}
      />,
    )
  let { unmount } = shown('mermaid')
  const groups = () => screen.getAllByRole('heading', { level: 3 }).map(h => h.textContent)
  // The comb's sentence is the first heading; each folder says how many chats of it are listed.
  expect(groups()).toEqual([UNREAD, 'Skyulf-Agent 2 chats', 'oyun-projesi 1 chat', 'No folder 1 chat'])
  const titles = (name: string) =>
    within(screen.getByRole('region', { name }))
      .queryAllByRole('listitem')
      .map(item => item.querySelector('.conv-row-title')!.textContent)
  expect(titles('Skyulf-Agent')).toEqual(['login tests', 'mermaid'])
  expect(titles('oyun-projesi')).toEqual([])
  expect(titles('No folder')).toEqual([])
  expect(screen.getByRole('button', { name: 'No folder' })).toHaveAttribute('aria-expanded', 'false')
  const header = screen.getByRole('button', { name: 'Skyulf-Agent' })
  expect(header).toHaveAttribute('aria-expanded', 'true')
  await userEvent.click(header)
  expect(header).toHaveAttribute('aria-expanded', 'false')
  expect(titles('Skyulf-Agent')).toEqual([])
  await userEvent.click(screen.getByRole('button', { name: 'No folder' }))
  expect(titles('No folder')).toEqual(['plain talk'])
  // In a plain chat its group is the first and open.
  unmount()
  ;({ unmount } = shown('plain talk'))
  expect(groups()).toEqual([UNREAD, 'No folder 1 chat', 'oyun-projesi 1 chat', 'Skyulf-Agent 2 chats'])
  expect(titles('No folder')).toEqual(['plain talk'])
  expect(titles('Skyulf-Agent')).toEqual([])
  // With no chat open, all of them are open.
  unmount()
  shown(null)
  expect(groups()).toEqual([UNREAD, 'oyun-projesi 1 chat', 'Skyulf-Agent 2 chats', 'No folder 1 chat'])
  expect(titles('oyun-projesi')).toEqual(['enemy AI'])
})

test('a folder’s heading has its Project page, through a chat of it: the open one where it is there, else the folder’s last; "No folder" has none, and the group is not opened or closed by it', async () => {
  const conversations = [
    inFolder('plain talk', null, '2026-10-24T12:00:00Z'),
    inFolder('enemy AI', 'g', '2026-10-24T11:00:00Z'),
    inFolder('art', 'g', '2026-10-20T11:00:00Z'),
    inFolder('login tests', 'a', '2026-10-24T10:00:00Z'),
    inFolder('mermaid', 'a', '2026-10-22T10:00:00Z'),
  ]
  const onProjectPage = vi.fn()
  render(
    <ConversationList
      conversations={conversations}
      projects={[folder('a', 'Skyulf-Agent'), folder('g', 'oyun-projesi')]}
      currentId="mermaid"
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
      onProjectPage={onProjectPage}
    />,
  )
  const pages = () => screen.getAllByRole('button', { name: /^Project page of [^,]+$/ })
  expect(pages().map(b => b.textContent)).toEqual(['Project page', 'Project page'])
  expect(screen.queryByRole('button', { name: 'Project page of No folder' })).toBeNull()
  // (Beside the heading, not in it: the folder's heading still reads as its name and count.)
  expect(screen.getAllByRole('heading', { level: 3 }).map(h => h.textContent)).toContain('Skyulf-Agent 2 chats')
  // The open chat's folder: its page, the chat left open (not "login tests", though it was used later).
  const own = screen.getByRole('button', { name: 'Project page of Skyulf-Agent' })
  expect(own).toHaveAttribute('title', 'Project page of Skyulf-Agent')
  await userEvent.click(own)
  expect(onProjectPage).toHaveBeenLastCalledWith('mermaid')
  expect(screen.getByRole('button', { name: 'Skyulf-Agent' })).toHaveAttribute('aria-expanded', 'true')
  // Another folder, its group closed: through its last chat - by when it was used, not as the list is sorted.
  await userEvent.selectOptions(screen.getByLabelText('Sort by'), 'Name')
  const other = screen.getByRole('button', { name: 'Project page of oyun-projesi' })
  expect(other).toHaveAttribute('title', 'Opens oyun-projesi’s last chat and its Project page')
  await userEvent.click(other)
  expect(onProjectPage).toHaveBeenLastCalledWith('enemy AI')
  expect(screen.getByRole('button', { name: 'oyun-projesi' })).toHaveAttribute('aria-expanded', 'false')
  // From the keyboard: the next stop after the folder's name, and Enter.
  onProjectPage.mockClear()
  screen.getByRole('button', { name: 'oyun-projesi' }).focus()
  await userEvent.tab()
  expect(other).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(onProjectPage).toHaveBeenCalledExactlyOnceWith('enemy AI')
  expect(screen.getByRole('button', { name: 'oyun-projesi' })).toHaveAttribute('aria-expanded', 'false')
})

test('a Project page whose chat could not be opened says so over the list, and a later click clears it', async () => {
  const onProjectPage = vi.fn().mockRejectedValueOnce(new Error('conversation not found')).mockResolvedValue(undefined)
  render(
    <ConversationList
      conversations={[inFolder('enemy AI', 'g', '2026-10-24T11:00:00Z')]}
      projects={[folder('g', 'oyun-projesi')]}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
      onProjectPage={onProjectPage}
    />,
  )
  const page = screen.getByRole('button', { name: 'Project page of oyun-projesi' })
  await userEvent.click(page)
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'oyun-projesi’s Project page could not be opened: conversation not found',
  )
  await userEvent.click(page)
  expect(screen.queryByRole('alert')).toBeNull()
})

test('B-395: Select all shown picks only the rows on screen, not those under a closed folder', async () => {
  const conversations = [
    inFolder('login tests', 'a', '2026-10-24T10:00:00Z'),
    inFolder('mermaid', 'a', '2026-10-22T10:00:00Z'),
    inFolder('enemy AI', 'g', '2026-10-24T11:00:00Z'),
    inFolder('plain talk', null, '2026-10-24T12:00:00Z'),
  ]
  const onArchive = vi.fn().mockResolvedValue(undefined)
  render(
    <ConversationList
      conversations={conversations}
      projects={[folder('a', 'Skyulf-Agent'), folder('g', 'oyun-projesi')]}
      currentId="mermaid"
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={onArchive}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Select' }))
  await userEvent.click(screen.getByRole('checkbox', { name: 'Select all shown' }))
  expect(screen.getByRole('button', { name: 'Archive selected (2)' })).toBeEnabled()
  await userEvent.click(screen.getByRole('button', { name: 'Archive selected (2)' }))
  expect(onArchive.mock.calls).toEqual([
    ['login tests', true],
    ['mermaid', true],
  ])
})

test('"New chat" asks for one', async () => {
  const onNew = vi.fn()
  render(
    <ConversationList
      conversations={[inFolder('one', 'a', '2026-10-24T10:00:00Z')]}
      projects={[folder('a', 'Skyulf-Agent')]}
      currentId={null}
      onOpen={() => {}}
      onNew={onNew}
      onArchive={async () => {}}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'New chat' }))
  // ...and so does the comb's last cell, which is always there.
  await userEvent.click(screen.getByRole('button', { name: /^New chat in/ }))
  expect(onNew).toHaveBeenCalledTimes(2)
})

test('the filter counts the chats by how they stand and says what the cells mean; pressed, the list has those alone and the other cells are dimmed; pressed again, all', async () => {
  const chats = ['Asks', 'Broke', 'Halted', 'Shipped', 'Seen', 'Fresh', 'Unknown'].map(title => ({
    ...listed(title, title, false),
    updated_at: '2026-10-16T10:00:00Z',
  }))
  const turn = (status: Run['status']) => boardTurn(`r-${status}`, status, '2026-10-16T10:00:00Z')
  render(
    <ConversationList
      conversations={[...chats, { ...listed('Gone', 'Gone', false), archived_at: '2026-10-17T08:00:00Z' }]}
      board={board(
        onBoard('Asks', { agents: [asking] }),
        onBoard('Broke', { turn: turn('failed') }),
        onBoard('Halted', { turn: turn('cancelled') }),
        onBoard('Shipped', { unseen: true, turn: turn('completed') }),
        onBoard('Seen', { turn: turn('completed') }),
        onBoard('Gone', { turn: turn('completed') }),
        onBoard('Fresh'),
      )}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  const names = () =>
    screen
      .queryAllByRole('listitem')
      .map(item => item.querySelector('.conv-row-title')!.textContent)
      .sort()
  const filter = within(screen.getByRole('group', { name: 'Show' }))
  // (An archived one is not counted; one the Board has no row of is in none of them but All.)
  expect(filter.getAllByRole('button').map(chip => chip.textContent)).toEqual([
    'All',
    '1 waits for you',
    '1 stuck',
    '2 done',
    '2 idle',
  ])
  expect(names()).toEqual(['Broke', 'Fresh', 'Halted', 'Seen', 'Unknown'])
  const dimmed = () =>
    Array.from(comb().querySelectorAll('.chat-cell-off')).map(cell => cell.querySelector('b')!.textContent)
  await userEvent.click(filter.getByRole('button', { name: '2 done' }))
  expect(filter.getByRole('button', { name: '2 done' })).toHaveAttribute('aria-pressed', 'true')
  expect(names()).toEqual(['Gone', 'Seen'])
  expect(dimmed()).toEqual(['Asks'])
  await userEvent.click(filter.getByRole('button', { name: '1 waits for you' }))
  expect(names()).toEqual([])
  expect(screen.getByText('It is in the comb above.')).toBeInTheDocument()
  expect(dimmed()).toEqual(['Shipped'])
  // the search and the filter together: nothing left, and the numbers are of what the search finds
  await userEvent.type(screen.getByRole('searchbox', { name: 'Search conversations' }), 'Broke')
  expect(screen.getByText('None of them has that in its name.')).toBeInTheDocument()
  expect(filter.getAllByRole('button').map(chip => chip.textContent)).toEqual(['All', '0 wait for you', '1 stuck'])
  await userEvent.clear(screen.getByRole('searchbox', { name: 'Search conversations' }))
  await userEvent.click(filter.getByRole('button', { name: '1 waits for you' }))
  expect(filter.getByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'true')
  expect(names()).toHaveLength(5)
})

test('before the Board is read no state is made up: no cell, no count, a row with its name alone, and the sentence says so', () => {
  render(
    <ConversationList
      conversations={[listed('a', 'Docs', false)]}
      onReady={() => {}}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  expect(comb()).toHaveTextContent(UNREAD)
  expect(cells()).toEqual(['New chat in no folder'])
  expect(within(screen.getByRole('group', { name: 'Show' })).getAllByRole('button')).toHaveLength(1)
  expect(within(screen.getByRole('listitem')).queryByRole('img')).toBeNull()
  expect(screen.queryByRole('button', { name: 'Go to Work' })).toBeNull()
})

describe('reading the list again', () => {
  let state: DocumentVisibilityState = 'visible'
  beforeEach(() => {
    state = 'visible'
    Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => state })
  })
  afterEach(() => {
    vi.useRealTimers()
    Reflect.deleteProperty(document, 'visibilityState')
  })
  const turn = (to: DocumentVisibilityState) => {
    state = to
    document.dispatchEvent(new Event('visibilitychange'))
  }
  const page = (onRefresh: () => Promise<void>, onArchive = async () => {}) =>
    render(
      <ConversationList
        conversations={[listed('a', 'Docs', false)]}
        currentId={null}
        onOpen={() => {}}
        onNew={() => {}}
        onArchive={onArchive}
        onRefresh={onRefresh}
      />,
    )
  const failed = 'The conversations could not be read again: offline'

  test('the refresh button reads it, busy and not pressed again till the answer comes; a failed read is said till one works', async () => {
    let answer = () => {}
    const onRefresh = vi.fn(() => new Promise<void>(done => (answer = done)))
    page(onRefresh)
    const button = screen.getByRole('button', { name: 'Refresh conversations' })
    expect(button).toHaveAttribute('aria-busy', 'false')
    await userEvent.click(button)
    await userEvent.click(button)
    expect(onRefresh).toHaveBeenCalledTimes(1)
    expect(button).toHaveAttribute('aria-busy', 'true')
    expect(button).toBeDisabled()
    await act(async () => answer())
    expect(button).toHaveAttribute('aria-busy', 'false')
    onRefresh.mockRejectedValueOnce(new Error('offline'))
    await userEvent.click(button)
    expect(await screen.findByRole('alert')).toHaveTextContent(failed)
    onRefresh.mockResolvedValueOnce()
    await userEvent.click(button)
    expect(screen.queryByRole('alert')).toBeNull()
  })

  test('a read clears only its own failure: an archive’s stays; a read by itself that works clears it too', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] }) // (userEvent's own timeouts stay real)
    const onRefresh = vi.fn().mockRejectedValueOnce(new Error('offline')).mockResolvedValue(undefined)
    page(onRefresh, vi.fn().mockRejectedValue(new Error('origin not allowed')))
    await userEvent.click(screen.getByRole('button', { name: 'Archive Docs' }))
    await userEvent.click(screen.getByRole('button', { name: 'Refresh conversations' }))
    expect((await screen.findAllByRole('alert')).map(alert => alert.textContent)).toEqual([
      'Docs could not be archived: origin not allowed',
      failed,
    ])
    vi.advanceTimersByTime(30_000)
    await act(async () => {})
    expect(onRefresh).toHaveBeenCalledTimes(2)
    expect(screen.getAllByRole('alert').map(alert => alert.textContent)).toEqual([
      'Docs could not be archived: origin not allowed',
    ])
  })

  test('the page coming back into view reads it once, not again within a few seconds', () => {
    vi.useFakeTimers()
    const onRefresh = vi.fn(async () => {})
    page(onRefresh)
    expect(onRefresh).not.toHaveBeenCalled() // (the page read it as it opened)
    vi.advanceTimersByTime(10_000)
    turn('hidden')
    turn('visible')
    window.dispatchEvent(new Event('focus'))
    expect(onRefresh).toHaveBeenCalledTimes(1)
  })

  test('no timer runs while the page is hidden; shown, it reads every 30 s; gone, it stops', () => {
    vi.useFakeTimers()
    state = 'hidden'
    const onRefresh = vi.fn(async () => {})
    const { unmount } = page(onRefresh)
    vi.advanceTimersByTime(120_000)
    expect(onRefresh).not.toHaveBeenCalled()
    expect(vi.getTimerCount()).toBe(0)
    turn('visible')
    expect(onRefresh).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(30_000)
    expect(onRefresh).toHaveBeenCalledTimes(2)
    unmount()
    expect(vi.getTimerCount()).toBe(0)
  })
})

test('the open chat is the current one, and each row’s button says Archive or Unarchive', async () => {
  const conversations = [
    listed('a', 'Fix the greeting', false),
    { ...listed('b', 'Watch the build', false), archived_at: '2026-10-17T08:00:00Z' },
  ]
  render(
    <ConversationList
      conversations={conversations}
      currentId="a"
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={vi.fn()}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Archived' }))
  expect(screen.getByRole('button', { name: /^Fix the greeting/ })).toHaveAttribute('aria-current', 'true')
  expect(screen.getByRole('button', { name: /^Watch the build/ })).not.toHaveAttribute('aria-current')
  expect(screen.getByRole('button', { name: 'Unarchive Watch the build' })).toHaveTextContent(/^Unarchive$/)
  expect(screen.getByRole('button', { name: 'Archive Fix the greeting' })).toHaveTextContent(/^Archive$/)
})

/** Two cards of one chat, as the rail's badge counts them. */
const asks = () =>
  readyItems([
    convState({
      conversation: { ...conversation, id: 'x', title: 'Fix the login' },
      runs: [run('rx', 'waiting_approval', { conversation_id: 'x' })],
      questions: [
        question('cmd', 'rx', { created_at: '2026-10-05T09:00:00Z' }),
        question('q', 'rx', { created_at: '2026-10-05T09:05:00Z' }),
      ],
    }),
  ])

test('a chat’s cell says what waits in it, as the Work page has it, once for all its cards; Go to Work goes there', async () => {
  const items = asks()
  expect(items).toHaveLength(2)
  const onReady = vi.fn()
  const onOpen = vi.fn()
  const at = today()
  render(
    <ConversationList
      conversations={[
        { ...listed('y', 'Docs', false), updated_at: at },
        { ...listed('x', 'Fix the login', false), updated_at: at },
      ]}
      // (The Board says nothing waits in "x": the Work page's rows of it are what is said.)
      board={board(
        onBoard('x', { turn: boardTurn('r1', 'completed', '2026-10-05T09:10:00Z') }),
        onBoard('y', { turn: boardTurn('r2', 'completed', at) }),
      )}
      waiting={items}
      onReady={onReady}
      currentId="x"
      onOpen={onOpen}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  expect(comb()).toHaveTextContent('1 chat waits for you.')
  const cell = within(comb()).getByRole('button', { name: /^Fix the login/ })
  expect(cell).toHaveAccessibleName('Fix the login. 2 wait for your word · Question, A folder')
  expect(cell).toHaveTextContent('Fix the loginQuestion')
  // The open chat is marked, in words too.
  expect(cell).toHaveAttribute('aria-current', 'true')
  expect(cell).toHaveTextContent('open now')
  await userEvent.click(cell)
  expect(onOpen).toHaveBeenLastCalledWith('x')
  await userEvent.click(screen.getByRole('button', { name: /^Docs/ }))
  expect(onOpen).toHaveBeenLastCalledWith('y')
  await userEvent.click(within(comb()).getByRole('button', { name: 'Go to Work' }))
  expect(onReady).toHaveBeenCalledOnce()
})

test('with the keyboard: the comb is one stop, the arrows walk its cells and the rows of the list, Enter opens', async () => {
  const onOpen = vi.fn()
  const works = (id: string) => onBoard(id, { agents: [{ ...asking, status: 'running' }] })
  render(
    <ConversationList
      conversations={['a', 'b', 'c', 'd'].map(id => listed(id, `Chat ${id}`, false))}
      board={board(works('a'), works('b'), onBoard('c'), onBoard('d'))}
      currentId={null}
      onOpen={onOpen}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  const cell = (name: RegExp) => within(comb()).getByRole('button', { name })
  expect(
    within(comb())
      .getAllByRole('button')
      .map(one => one.tabIndex),
  ).toEqual([0, -1, -1])
  act(() => cell(/^Chat a/).focus())
  await userEvent.keyboard('{ArrowRight}')
  expect(cell(/^Chat b/)).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(onOpen).toHaveBeenLastCalledWith('b')
  await userEvent.keyboard('{End}')
  expect(cell(/^New chat/)).toHaveFocus()
  await userEvent.tab()
  expect(screen.getByRole('button', { name: 'All' })).toHaveFocus()
  const row = (name: RegExp) => screen.getByRole('button', { name })
  act(() => row(/^Chat c/).focus())
  await userEvent.keyboard('{ArrowDown}')
  expect(row(/^Chat d/)).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(onOpen).toHaveBeenLastCalledWith('d')
  await userEvent.keyboard('{ArrowDown}{ArrowUp}')
  expect(row(/^Chat c/)).toHaveFocus()
})

test('those the comb has no room for are in the list, the first in their group, and its last but one cell goes there', async () => {
  const ids = Array.from({ length: 60 }, (_, at) => `w${at}`)
  render(
    <ConversationList
      conversations={[...ids, 'idle'].map(id => listed(id, id, false))}
      board={board(...ids.map(id => onBoard(id, { agents: [asking] })), onBoard('idle'))}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  const names = cells()
  const more = Number(/^(\d+) more in the list below$/.exec(names.at(-2)!)![1])
  expect(names.length - 2 + more).toBe(60)
  expect(screen.getAllByRole('listitem')).toHaveLength(more + 1)
  expect(screen.getAllByRole('listitem').at(-1)).toHaveTextContent('idle')
  await userEvent.click(screen.getByRole('button', { name: /more in the list below$/ }))
  expect(screen.getByRole('group', { name: 'The other chats' })).toHaveFocus()
})

test('no chat yet: the comb asks for the first one, and there is nothing to filter', () => {
  render(
    <ConversationList
      conversations={[]}
      board={board()}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  expect(comb()).toHaveTextContent('No chats yet. Start the first one.')
  expect(cells()).toEqual(['New chat in no folder'])
  expect(screen.queryByRole('group', { name: 'Show' })).toBeNull()
})

test('a chat whose cards are read waits only for what they list: the Board, read before your answer, is not believed', () => {
  const answered = (id: string) =>
    onBoard(id, { merges_pending: 1, turn: boardTurn('r1', 'completed', '2026-10-16T12:30:00Z') })
  render(
    <ConversationList
      conversations={[listed('a', 'Answered', false), listed('b', 'Not read yet', false)]}
      board={board(answered('a'), answered('b'))}
      readChats={['a']}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  expect(cells()[0]).toMatch(/^Not read yet\. Waits for your word/)
  expect(within(screen.getByRole('listitem')).getByRole('img')).toHaveAccessibleName('done')
  expect(screen.getByRole('button', { name: '1 done' })).toBeInTheDocument()
})

test('a cell says the chat’s marks in its name: Full access, kept changes, reports that wait', () => {
  render(
    <ConversationList
      conversations={[{ ...listed('a', 'Docs', true), reports: 2, permission_mode: 'full_access' }]}
      board={board(onBoard('a', { unseen: true, turn: boardTurn('r1', 'completed', today()) }))}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  expect(cells()[0]).toMatch(/^Docs\. Done · not seen · .*, changes kept, 2 reports wait, Full access, A folder$/)
  expect(comb()).toHaveTextContent('1 chat finished while you were away.')
  expect(screen.getByText('Its chats are above, or archived.')).toBeInTheDocument()
})

test('a To-do task’s chat with no turn yet keeps its "to do": the idle line says less', () => {
  render(
    <ConversationList
      conversations={[
        { ...listed('a', 'Pin notes', false), backlog_task: { id: 't', status: 'todo', waiting: false } },
      ]}
      board={board(onBoard('a'))}
      currentId={null}
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  const row = screen.getByRole('button', { name: /^(From the to-do list )?Pin notes/ })
  expect(row).toHaveTextContent('No answer yet')
  expect(within(row).getByText('to do')).toHaveClass('tag')
})

describe('by the open project', () => {
  // (The store's switch and open project: put back for the next file's tests.)
  afterEach(resetStoreForTests)
  const projects = [folder('p', 'koloni'), folder('q', 'oyun')]
  const chats = [
    inFolder('p one', 'p', '2026-10-24T10:00:00Z'),
    inFolder('p two', 'p', '2026-10-22T10:00:00Z'),
    inFolder('q one', 'q', '2026-10-24T11:00:00Z'),
    inFolder('plain', null, '2026-10-24T12:00:00Z'),
  ]
  // As the app passes it: the scope the store's switch and open project make.
  function Page({ currentId }: { currentId: string }) {
    const scope = useApp(scopeOf)
    return (
      <ConversationList
        conversations={chats}
        projects={projects}
        scope={scope}
        currentId={currentId}
        onOpen={() => {}}
        onNew={() => {}}
        onArchive={async () => {}}
      />
    )
  }
  const groups = () => screen.getAllByRole('heading', { level: 3 }).map(h => h.textContent)
  const names = () => screen.queryAllByRole('listitem').map(item => item.querySelector('.conv-row-title')!.textContent)
  const offered = () =>
    within(screen.getByRole('combobox', { name: 'Projects' }))
      .getAllByRole('option')
      .map(o => o.textContent)

  test('Chats lists the open project’s chats; All projects lists every folder, the open one first', async () => {
    useApp.setState({ projectId: 'p' })
    render(<Page currentId="p one" />)
    // (One project: no folder's heading, its chats by day.)
    expect(names()).toEqual(['p one', 'p two'])
    expect(screen.queryByRole('button', { name: 'koloni' })).toBeNull()
    expect(screen.getByRole('button', { name: 'New chat in koloni' })).toHaveTextContent(/^New chat$/)
    expect(screen.queryByRole('button', { name: 'No folder' })).toBeNull()
    expect(offered()).toEqual(['This project', 'All projects'])
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Projects' }), 'All projects')
    expect(useApp.getState().everyProject).toBe(true)
    expect(groups()).toEqual([UNREAD, 'koloni 2 chats', 'oyun 1 chat', 'No folder 1 chat'])
    expect(screen.getByRole('button', { name: 'koloni' })).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('button', { name: 'oyun' })).toHaveAttribute('aria-expanded', 'false')
    expect(screen.getByRole('button', { name: 'No folder' })).toHaveAttribute('aria-expanded', 'false')
  })

  test('a plain chat or no project open is every project: This project is not offered', () => {
    expect(scopeOf({ everyProject: false, projectId: 'p' })).toBe('p')
    expect(scopeOf({ everyProject: true, projectId: 'p' })).toBeNull()
    expect(scopeOf({ everyProject: false, projectId: null })).toBeNull()
    render(<Page currentId="plain" />)
    expect(offered()).toEqual(['All projects'])
    expect(groups()).toEqual([UNREAD, 'No folder 1 chat', 'oyun 1 chat', 'koloni 2 chats'])
  })

  test('scoped, a search that finds only another folder’s chat says none of this project’s is shown, not that none exists', async () => {
    useApp.setState({ projectId: 'p' })
    render(<Page currentId="p one" />)
    await userEvent.type(screen.getByRole('searchbox', { name: 'Search conversations' }), 'q one')
    const scoped = 'No chat of this project has that in its name. All projects looks in every folder.'
    expect(screen.getByText(scoped)).toBeInTheDocument()
    expect(screen.queryByText('No chat has that in its name.')).toBeNull()
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Projects' }), 'All projects')
    expect(screen.queryByText(scoped)).toBeNull()
    // (Found, under its own folder: open, though it is not the open chat's.)
    expect(groups()).toEqual([UNREAD, 'oyun 1 chat'])
    expect(names()).toEqual(['q one'])
    await userEvent.clear(screen.getByRole('searchbox', { name: 'Search conversations' }))
    await userEvent.type(screen.getByRole('searchbox', { name: 'Search conversations' }), 'nowhere')
    expect(screen.getByText('No chat has that in its name.')).toBeInTheDocument()
  })

  test('the comb has the chats of the project shown', () => {
    const at = today()
    const list = (scope: string | null) => (
      <ConversationList
        conversations={[
          { ...inFolder('pw', 'p', at), title: 'p works' },
          { ...inFolder('qa', 'q', at), title: 'q asks' },
        ]}
        projects={projects}
        board={board(
          onBoard('pw', { agents: [{ ...asking, status: 'running' }], turn: boardTurn('r1', 'running', null) }),
          onBoard('qa', { agents: [asking] }),
        )}
        scope={scope}
        currentId="pw"
        onOpen={() => {}}
        onNew={() => {}}
        onArchive={async () => {}}
      />
    )
    useApp.setState({ projectId: 'p' })
    const { rerender } = render(list('p'))
    expect(comb()).toHaveTextContent('1 chat is at work.')
    expect(cells()).toHaveLength(2)
    act(() => useApp.setState({ everyProject: true }))
    rerender(list(null))
    expect(comb()).toHaveTextContent('1 chat waits for you. 1 is at work.')
    // Each cell says its folder.
    expect(within(comb()).getByRole('button', { name: /^q asks/ })).toHaveTextContent('oyun')
    expect(within(comb()).getByRole('button', { name: 'New chat in koloni' })).toHaveTextContent('New chatin koloni')
  })
})

/** The page with these chats, each how the Board has it. */
type PageProps = Partial<Parameters<typeof ConversationList>[0]>
const Shown = (props: PageProps) => (
  <ConversationList
    conversations={[]}
    currentId={null}
    onOpen={() => {}}
    onNew={() => {}}
    onArchive={async () => {}}
    {...props}
  />
)
const chat = (id: string, project_id: string | null = null) => inFolder(id, project_id, '2026-10-24T10:00:00Z')
const away = (id: string, project_id: string | null = null) => ({
  ...chat(id, project_id),
  archived_at: '2026-10-25T08:00:00Z',
})
const waits = (id: string) => onBoard(id, { agents: [asking] })
const done = (id: string, unseen = false) =>
  onBoard(id, { unseen, turn: boardTurn(`r-${id}`, 'completed', '2026-10-24T10:00:00Z') })
const many = (n: number, name = 'w') => Array.from({ length: n }, (_, at) => `${name}${at}`)
const listedNames = () =>
  screen.queryAllByRole('listitem').map(item => item.querySelector('.conv-row-title')!.textContent)
const search = () => screen.getByRole('searchbox', { name: 'Search conversations' })
const press = (name: string | RegExp) => userEvent.click(screen.getByRole('button', { name }))

describe('the comb stands still while the pointer or the focus is in it', () => {
  const chats = [chat('a'), chat('b'), chat('c')]
  const before = board(done('a', true), done('b', true), done('c'))
  // a was seen elsewhere, and c waits: it would be the first cell.
  const after = board(done('a'), done('b', true), waits('c'))
  const spots = () =>
    Array.from(comb().querySelectorAll<HTMLElement>('.chat-cell')).map(cell => [
      cell.querySelector('b')!.textContent,
      cell.style.left,
      cell.style.top,
    ])
  const names = () => spots().map(([name]) => name)

  test('no two cells are in one spot; under the mouse none moves, new words show in place, and the order comes as it leaves', async () => {
    const { rerender } = render(<Shown conversations={chats} board={before} />)
    const was = spots()
    expect(new Set(was.map(([, left, top]) => `${left} ${top}`)).size).toBe(3)
    const height = () => comb().querySelector<HTMLElement>('.chat-comb-cells')!.style.height
    const tall = height()
    await userEvent.hover(within(comb()).getByRole('button', { name: /^b\b/ }))
    rerender(<Shown conversations={chats} board={after} />)
    expect(spots()).toEqual(was)
    expect(height()).toBe(tall)
    expect(within(comb()).getByRole('button', { name: /^a\b/ })).toHaveTextContent('aDoneNo folder')
    expect(comb()).toHaveTextContent('1 chat waits for you. 1 finished while you were away.')
    // (What came since is in the list meanwhile, the first of it.)
    expect(listedNames()).toEqual(['c'])
    await userEvent.unhover(comb())
    expect(names()).toEqual(['c', 'b', 'New chat'])
    expect(listedNames()).toEqual(['a'])
  })

  test('so it does while the keyboard is in it, from cell to cell', async () => {
    // (jsdom has no :focus-visible: here every focus is the keyboard's.)
    const matches = Element.prototype.matches
    const visible = vi.spyOn(Element.prototype, 'matches').mockImplementation(function (this: Element, query: string) {
      return query === ':focus-visible' || matches.call(this, query)
    })
    const { rerender } = render(<Shown conversations={chats} board={before} />)
    const was = names()
    // (By Tab, as a keyboard comes in: past the search and the choices over the comb.)
    const first = within(comb()).getByRole('button', { name: /^a\b/ })
    for (let at = 0; at < 9 && document.activeElement !== first; at++) await userEvent.tab()
    expect(first).toHaveFocus()
    rerender(<Shown conversations={chats} board={after} />)
    expect(names()).toEqual(was)
    await userEvent.keyboard('{ArrowRight}')
    expect(within(comb()).getByRole('button', { name: /^b\b/ })).toHaveFocus()
    expect(names()).toEqual(was)
    await userEvent.tab()
    expect(names()).toEqual(['c', 'b', 'New chat'])
    visible.mockRestore()
  })

  test('a finger holds nothing; a window that is left or resized lets go', () => {
    const { rerender } = render(<Shown conversations={chats} board={before} />)
    fireEvent.pointerEnter(comb(), { pointerType: 'touch' })
    fireEvent.pointerMove(comb(), { pointerType: 'touch' })
    rerender(<Shown conversations={chats} board={after} />)
    expect(names()).toEqual(['c', 'b', 'New chat'])
    for (const left of ['blur', 'resize']) {
      fireEvent.pointerMove(comb(), { pointerType: 'mouse' })
      rerender(<Shown conversations={chats} board={before} />)
      expect(names()).toEqual(['c', 'b', 'New chat'])
      fireEvent(window, new Event(left))
      expect(names()).toEqual(['a', 'b', 'New chat'])
      rerender(<Shown conversations={chats} board={after} />)
    }
  })
})

test('while chats are selected, those of the comb have rows too: all that are done are ticked, and an archived one that waits is brought back', async () => {
  const onArchive = vi.fn().mockResolvedValue(undefined)
  render(
    <Shown
      conversations={[chat('a'), chat('b'), away('gone')]}
      board={board(done('a', true), done('b'), waits('gone'))}
      onArchive={onArchive}
      onDelete={async () => ({ deleted: [], refused: [] })}
    />,
  )
  expect(listedNames()).toEqual(['b'])
  await press('Select')
  expect(listedNames()).toEqual(['gone', 'a', 'b'])
  // (No Archive of a row's own beside its box.)
  expect(screen.queryByRole('button', { name: /^(Una|A)rchive (a|b|gone)$/ })).toBeNull()
  await press('2 done')
  await userEvent.click(screen.getByRole('checkbox', { name: 'Select all shown' }))
  await press('Archive selected (2)')
  expect(onArchive.mock.calls.sort()).toEqual([
    ['a', true],
    ['b', true],
  ])
  onArchive.mockClear()
  await press('All')
  await userEvent.click(screen.getByRole('checkbox', { name: 'Select gone' }))
  await press('Unarchive selected (1)')
  expect(onArchive.mock.calls).toEqual([['gone', false]])
  await press('Cancel')
  expect(listedNames()).toEqual(['b'])
})

test('a ticked archived chat is not acted on once Archived is folded: only what is on screen is deleted', async () => {
  const onDelete = vi.fn()
  render(<Shown conversations={[chat('a'), away('old')]} board={board(done('a'), done('old'))} onDelete={onDelete} />)
  await press('Select')
  await userEvent.click(screen.getByRole('checkbox', { name: 'Select old' }))
  expect(screen.getByRole('button', { name: 'Delete selected (1)' })).toBeEnabled()
  await press('Archived')
  expect(screen.getByRole('button', { name: 'Delete selected (0)' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Unarchive selected (0)' })).toBeDisabled()
  await userEvent.click(screen.getByRole('checkbox', { name: 'Select all shown' }))
  expect(screen.getByRole('button', { name: 'Archive selected (1)' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Delete selected (0)' })).toBeDisabled()
  expect(onDelete).not.toHaveBeenCalled()
})

test('a chat the Board names and the list does not know has the list read again, once for each', () => {
  const onRefresh = vi.fn(async () => {})
  const page = (...ids: string[]) => (
    <Shown conversations={[chat('a')]} board={board(done('a'), ...ids.map(waits))} onRefresh={onRefresh} />
  )
  const { rerender } = render(page())
  expect(onRefresh).not.toHaveBeenCalled()
  rerender(page('new'))
  expect(onRefresh).toHaveBeenCalledTimes(1)
  rerender(page('new'))
  expect(onRefresh).toHaveBeenCalledTimes(1)
  rerender(page('new', 'newer'))
  expect(onRefresh).toHaveBeenCalledTimes(2)
})

test('under All projects a folder has its heading and Project page also where none of its chats is under it', async () => {
  const onProjectPage = vi.fn()
  render(
    <Shown
      conversations={[chat('here', 'p'), chat('asks', 'q'), away('old', 'r')]}
      projects={[folder('p', 'shop'), folder('q', 'game'), folder('r', 'attic')]}
      board={board(done('here'), waits('asks'), done('old'))}
      currentId="here"
      onProjectPage={onProjectPage}
    />,
  )
  const heading = (name: string) => screen.getByRole('button', { name }).closest('h3')!
  expect(heading('shop')).toHaveTextContent(/^shop 1 chat$/)
  // (No number: "0 chats" would be wrong.)
  expect(heading('game')).toHaveTextContent(/^game$/)
  await press('Project page of game')
  await press('Project page of attic')
  expect(onProjectPage.mock.calls).toEqual([['asks'], ['old']])
  await press('game')
  expect(screen.getByText('Its chats are above, or archived.')).toBeInTheDocument()
  // Looked for, only what has it.
  await userEvent.type(search(), 'here')
  expect(screen.queryByRole('button', { name: 'game' })).toBeNull()
})

test('those that wait and have no cell are the first of the list, in a group of their own; "N more" clears what hides them', async () => {
  // (jsdom has no width: the comb is drawn 1120 wide, four rows.)
  const ids = many(60)
  const old = (id: string, at: number) => ({
    ...chat(id, 'p'),
    created_at: new Date(Date.UTC(2026, 9, 1) - at * 86_400_000).toISOString(),
  })
  render(
    <Shown
      conversations={[chat('fresh', 'p'), ...ids.map(old)]}
      projects={[folder('p', 'shop')]}
      board={board(done('fresh'), ...ids.map(waits))}
    />,
  )
  const drawn = comb().querySelectorAll('.chat-cell-yours').length
  const group = screen.getByRole('region', { name: 'Waiting for you' })
  expect(within(group).getAllByRole('listitem')).toHaveLength(60 - drawn)
  expect(within(group).getAllByRole('listitem')[0]).toHaveTextContent('Waits for your word · shop')
  expect(listedNames()[0]).toBe(`w${drawn}`)
  expect(listedNames().at(-1)).toBe('fresh')
  await press('1 done')
  await userEvent.type(search(), 'fresh')
  expect(listedNames()).toEqual(['fresh'])
  await press(`${60 - drawn} more in the list below`)
  expect(search()).toHaveValue('')
  expect(screen.getByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'true')
  expect(listedNames()).toHaveLength(61 - drawn)
  expect(screen.getByRole('group', { name: 'The other chats' })).toHaveFocus()
})

test('the comb is as wide as it is on the screen: on a phone six of sixty have a cell', () => {
  const width = vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(246)
  render(<Shown conversations={many(60).map(id => chat(id))} board={board(...many(60).map(waits))} />)
  expect(cells()).toHaveLength(8)
  expect(cells()[6]).toBe('54 more in the list below')
  width.mockRestore()
})

test('a chat at work that has no cell is in sight: its folder is open', () => {
  const ids = many(60)
  render(
    <Shown
      conversations={[chat('here', 'p'), chat('idle', 'r'), ...ids.map(id => chat(id, 'q'))]}
      projects={[folder('p', 'shop'), folder('q', 'game'), folder('r', 'attic')]}
      board={board(done('here'), ...ids.map(id => onBoard(id, { turn: boardTurn(`r-${id}`, 'running', null) })))}
      currentId="here"
    />,
  )
  expect(screen.getByRole('button', { name: 'game' })).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByRole('button', { name: 'attic' })).toHaveAttribute('aria-expanded', 'false')
})

test('a folder closed in one search is open in the next, and as it was with none', async () => {
  render(<Shown conversations={[chat('aa', 'p'), chat('bb', 'p')]} projects={[folder('p', 'shop')]} />)
  await userEvent.type(search(), 'aa')
  await press('shop')
  expect(listedNames()).toEqual([])
  await userEvent.clear(search())
  expect(listedNames()).toHaveLength(2)
  await userEvent.type(search(), 'bb')
  expect(listedNames()).toEqual(['bb'])
})

test('the way to Work is there only while a chat waits', () => {
  const { rerender } = render(<Shown conversations={[chat('a')]} board={board(done('a', true))} onReady={() => {}} />)
  expect(screen.queryByRole('button', { name: 'Go to Work' })).toBeNull()
  rerender(<Shown conversations={[chat('a')]} board={board(waits('a'))} onReady={() => {}} />)
  expect(screen.getByRole('button', { name: 'Go to Work' })).toBeInTheDocument()
  // (A question in a message has no card on Work: its cell leads to it.)
  const asks = onBoard('a', { asked: { message_id: 'toldq1', words: 'Formal letters?' } })
  rerender(<Shown conversations={[chat('a')]} board={board(asks)} onReady={() => {}} />)
  expect(screen.getByText('1 chat waits for you.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /^a\. Orchestrator asks you.*Formal letters\?/ })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Go to Work' })).toBeNull()
})
