import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { BacklogDrafter, BacklogTask, Board, NewBacklogTask, Provider, Story, TodoTreeIn } from '../api/types'
import { waitingTotal } from '../board/waiting'
import { BacklogPage, HIVE_KEEPER_DOES, PLAN_ASK } from './BacklogPage'

const task = (over: Partial<BacklogTask>): BacklogTask => ({
  id: over.title ?? 't',
  title: 't',
  detail: null,
  criteria: null,
  priority: 'normal',
  status: 'todo',
  position: 0,
  conversation_id: null,
  created_by: 'user',
  pending: null,
  assessment: null,
  not_in: false,
  after: [],
  waiting: false,
  kind: 'task',
  created_at: '2026-10-05T10:00:00Z',
  ...over,
})

const page = () => ({
  error: null,
  providers: [] as Provider[],
  onAdd: vi.fn(async () => {}),
  onChange: vi.fn(async () => {}),
  onDelete: vi.fn(async (_id: string) => {}),
  onDecide: vi.fn(async (_id: string, _decision: 'approve' | 'reject') => {}),
  onOpen: vi.fn(),
})

/** What waits for your word over the list: each decision's row. */
const waits = () => within(screen.getByRole('region', { name: /^Waiting for your word/ })).getAllByRole('group')

/** The form a task is added in. */
const addForm = () => within(screen.getByRole('form', { name: 'Add a task' }))

/** A task's row in the list, and its panel, opened from it. */
const row = (title: string) => screen.getByRole('listitem', { name: title })
async function open(title: string) {
  await userEvent.click(within(row(title)).getAllByRole('button')[0])
  return screen.getByRole('complementary', { name: title })
}
/** A story's panel, opened from its name. */
async function openStory(name: string) {
  await userEvent.click(screen.getByRole('button', { name: new RegExp(`^${name}(: \\d+ of \\d+ done)?$`) }))
  return screen.getByRole('complementary', { name })
}
const press = (within_: HTMLElement, name: string) => userEvent.click(within(within_).getByRole('button', { name }))
const PO = { chat: null, why: null, lead: null, lead_why: null, seen: false, injection: [] as string[] }
/** Done by an agent, with its evidence. */
const agentDid = (over: Partial<BacklogTask>): Partial<BacklogTask> => ({
  status: 'done',
  po: { ...PO, done: { by: 'the Orchestrator', evidence: 'all 42 tests pass at ab12c3' } },
  ...over,
})

const note = (text: string) => ({
  kind: 'decision',
  text,
  by: 'Orchestrator',
  at: '2026-11-24T10:00:00Z',
  injection: [],
})
const STORIES: Story[] = [
  {
    id: 's1',
    goal_id: 'g1',
    title: 'Şifre sıfırlama',
    position: 0,
    state: 'running',
    notes: ['a', 'b', 'c', 'd'].map(note),
    created_by: 'user',
    closed_at: null,
  },
  {
    id: 's2',
    goal_id: 'g1',
    title: 'Login düzelt',
    position: 1,
    state: 'done',
    notes: [],
    created_by: 'user',
    closed_at: '2026-11-24T09:00:00Z',
  },
]
const TREE_TASKS = [
  task({ id: 't1', title: 'E-posta gönderimi', story_id: 's1', status: 'doing', conversation_id: 'c1' }),
  task({ id: 't2', title: 'Mobilde buton kayık', story_id: 's2', kind: 'bug', status: 'done', position: 1 }),
  task({ id: 't3', title: 'Footer’daki yıl yanlış', position: 2 }),
]

test('moves stay within a priority, by the places the server renumbers; dragged, a task takes the place, priority and story of the one it is dropped on', async () => {
  const props = page()
  const backlog = [
    task({ title: 'crash', priority: 'high', position: 2 }),
    task({ title: 'login', position: 0 }),
    task({ title: 'logout', position: 1 }),
    task({ title: 'mail', position: 3, story_id: 's1' }),
    task({ title: 'closed one', position: 4, story_id: 's2' }),
  ]
  render(<BacklogPage {...props} backlog={backlog} stories={STORIES} />)
  const crash = await open('crash')
  expect(within(crash).getByRole('button', { name: 'Move up' })).toHaveAttribute('aria-disabled', 'true')
  await press(crash, 'Move down') // the next is another priority
  expect(props.onChange).not.toHaveBeenCalled()
  const down = within(await open('login')).getByRole('button', { name: 'Move down' })
  await userEvent.click(down)
  expect(props.onChange).toHaveBeenLastCalledWith('login', { position: 2 })
  expect(down).toHaveFocus() // the keyboard stays on it
  await press(await open('logout'), 'Move up')
  expect(props.onChange).toHaveBeenLastCalledWith('logout', { position: 0 })

  const drag = async (from: string, to: Element) => {
    fireEvent.dragStart(row(from), { dataTransfer: {} })
    fireEvent.dragOver(to)
    fireEvent.drop(to)
    await act(async () => {}) // (one ask of a task at a time)
  }
  await drag('logout', row('crash'))
  expect(props.onChange).toHaveBeenLastCalledWith('logout', { position: 2, priority: 'high' })
  await drag('login', row('logout'))
  expect(props.onChange).toHaveBeenLastCalledWith('login', { position: 2, priority: 'normal' })
  await drag('login', row('mail'))
  expect(props.onChange).toHaveBeenLastCalledWith('login', { position: 3, priority: 'normal', story_id: 's1' })
  // Onto a story, not on a task of it: into that story. Into its own, or a closed one: nothing.
  const card = (name: string) => screen.getByRole('button', { name }).closest('li')!
  await drag('mail', card('Without a story: 0 of 3 done'))
  expect(props.onChange).toHaveBeenLastCalledWith('mail', { story_id: null })
  props.onChange.mockClear()
  await drag('login', card('Without a story: 0 of 3 done'))
  await drag('login', card('Login düzelt: 0 of 1 done'))
  await drag('login', row('closed one'))
  expect(props.onChange).not.toHaveBeenCalled()
})

test('a task dropped, or done, that the server refuses says why on its row', async () => {
  const props = page()
  props.onChange.mockRejectedValue(new Error('It changed meanwhile.'))
  render(<BacklogPage {...props} backlog={[task(agentDid({ title: 'one' }))]} />)
  await press(row('one'), 'Done · one')
  expect(within(row('one')).getByRole('alert')).toHaveTextContent('It changed meanwhile.')
})

test('what waits for your word is over the list: one row each - new task, change - with its buttons; a task’s panel points there', async () => {
  const props = page()
  const form = task({ title: 'form', status: 'review', pending: { priority: 'high', status: 'done' } })
  const proposal = task({ title: 'remember me', status: 'proposed', created_by: 'agent', criteria: 'stays signed in' })
  render(<BacklogPage {...props} backlog={[form, proposal]} />)
  expect(waits().map(one => one.getAttribute('aria-label'))).toEqual([
    'Proposed task: remember me',
    'Proposed change: form',
  ])
  expect(screen.queryByRole('listitem', { name: 'remember me' })).toBeNull() // (not on the list until it is approved)
  const proposed = screen.getByRole('group', { name: 'Proposed task: remember me' })
  expect(proposed).toHaveTextContent('new task')
  expect(proposed).toHaveTextContent('Proposed by an agent · Done when: stays signed in')
  await press(proposed, 'Add to To-do')
  expect(props.onDecide).toHaveBeenCalledWith('remember me', 'approve')
  const change = screen.getByRole('group', { name: 'Proposed change: form' })
  expect(change).toHaveTextContent('Priority normal → high')
  expect(change).toHaveTextContent('Status done? → done') // in the page's words
  await press(change, 'Reject')
  expect(props.onDecide).toHaveBeenCalledWith('form', 'reject')
  expect(await open('form')).toHaveTextContent('A change to it waits under Waiting for your word.')
})

test('a proposed change that changed just now is not decided by a press meant for the one before', async () => {
  const props = page()
  const form = (title: string) => task({ title: 'form', pending: { title } })
  const { rerender } = render(<BacklogPage {...props} backlog={[form('Login form')]} />)
  rerender(<BacklogPage {...props} backlog={[form('Delete the login form')]} />)
  const change = screen.getByRole('group', { name: 'Proposed change: form' })
  await press(change, 'Change')
  expect(props.onDecide).not.toHaveBeenCalled()
  expect(screen.getByRole('alert')).toHaveTextContent('nothing was done')
})

test('a task at "done?" asks for its Done on its row; one whose work is not in the project yet says to take it in first (B-78)', async () => {
  const props = page()
  render(
    <BacklogPage
      {...props}
      backlog={[
        task({ title: 'asks', status: 'review', assessment: 'Criteria 1 and 2 met.', conversation_id: 'c1' }),
        task({ title: 'calc', status: 'review', not_in: true, conversation_id: 'c9' }),
      ]}
    />,
  )
  expect(screen.getByRole('heading', { name: /^To-do/ })).toHaveTextContent(
    'To-do: 1 task waits for your Done. 1 waits for you in its chat.',
  )
  await press(row('asks'), 'Done · asks')
  expect(props.onChange).toHaveBeenLastCalledWith('asks', { status: 'done' })
  const panel = await open('asks')
  // An agent's view is an opinion, not its status.
  expect(panel).toHaveTextContent('An agent’s viewCriteria 1 and 2 met.An opinion, not a status.')
  expect(within(panel).getByRole('combobox', { name: 'Status of asks' })).toHaveValue('review')
  await press(panel, 'Reopen')
  expect(props.onChange).toHaveBeenLastCalledWith('asks', { status: 'todo' })
  const calc = row('calc')
  expect(calc).toHaveTextContent('waits for Take in')
  expect(calc).toHaveTextContent('Its work is not in the project yet: take it in or discard it in its chat')
  expect(within(calc).queryByRole('button', { name: /^Done/ })).toBeNull()
  await press(await open('calc'), 'Open chat')
  expect(props.onOpen).toHaveBeenCalledWith('c9')
})

test("an agent's done says its evidence and holds what waits for it; Done makes it yours, Reopen makes it to do again", async () => {
  const props = page()
  const backlog = [
    task({
      title: 'sneaky',
      created_by: 'agent',
      po: { ...PO, added_by: 'the Orchestrator', injection: ['ignore_previous'] },
    }),
    task(agentDid({ title: 'finished' })),
    task({ title: 'mine done', status: 'done' }),
    task({ title: 'next', after: ['finished'] }),
    task(agentDid({ title: 'not in', not_in: true })),
  ]
  render(<BacklogPage {...props} backlog={backlog} />)
  // (k-sozler: words that read like orders are added all the same, marked on the row, and in its panel)
  const orders = 'Its words look like they try to give the agent orders (rules: ignore previous)'
  expect(row('sneaky')).toHaveTextContent(orders)
  const sneaky = await open('sneaky')
  expect(sneaky).toHaveTextContent('Task, without a story, added by the Orchestrator')
  expect(sneaky).toHaveTextContent(`${orders}. Read them before anyone works on it.`)
  expect(row('finished')).toHaveTextContent('An agent says it is done')
  const panel = await open('finished')
  expect(panel).toHaveTextContent(
    'The Orchestrator says it is done. all 42 tests pass at ab12c3 KOLONİ does not check this.',
  )
  expect(panel).toHaveTextContent('“next” waits for your Done.')
  expect(row('not in')).toHaveTextContent('An agent says it is done. Its work is not in the project yet')
  await press(panel, 'Reopen')
  expect(props.onChange).toHaveBeenLastCalledWith('finished', { status: 'todo' })
  await press(panel, 'Done')
  expect(props.onChange).toHaveBeenLastCalledWith('finished', { status: 'done' })
  // What a task waits for is in its panel, each opened from there.
  const next = await open('next')
  await userEvent.click(within(next).getByRole('button', { name: 'finished waits for your Done' }))
  expect(screen.getByRole('complementary', { name: 'finished' })).toHaveFocus()
  // One of yours is yours: no Done, under Done alone.
  expect(screen.queryByRole('listitem', { name: 'mine done' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Done 1' }))
  expect(within(row('mine done')).queryByRole('button', { name: /^Done/ })).toBeNull()
})

test('a task done stays in its place till another filter is picked, and the focus is not lost with its button', async () => {
  const props = page()
  const before = [task(agentDid({ title: 'one' })), task({ title: 'two', position: 1 })]
  const { rerender } = render(<BacklogPage {...props} backlog={before} />)
  // (As the app does it: the list is read again before the change is through.)
  props.onChange.mockImplementationOnce(async () =>
    rerender(<BacklogPage {...props} backlog={[task({ title: 'one', status: 'done' }), before[1]]} />),
  )
  await press(row('one'), 'Done · one')
  expect(row('one')).toHaveTextContent('done')
  expect(screen.getByRole('button', { name: 'Open 1', pressed: true })).toBeInTheDocument()
  expect(within(row('one')).getByRole('button')).toHaveFocus()
  await userEvent.click(screen.getByRole('button', { name: 'All 2' }))
  await userEvent.click(screen.getByRole('button', { name: 'Open 1' }))
  expect(screen.queryByRole('listitem', { name: 'one' })).toBeNull()
})

test('a task is deleted from its panel only once the user says so again; gone, the panel is back to adding', async () => {
  const props = page()
  const { rerender } = render(<BacklogPage {...props} backlog={[task({ title: 'old' })]} />)
  const panel = await open('old')
  await press(panel, 'Delete')
  expect(props.onDelete).not.toHaveBeenCalled()
  expect(within(panel).getByRole('button', { name: 'Delete “old”' })).toHaveFocus()
  await press(panel, 'Keep it')
  expect(within(panel).getByRole('button', { name: 'Delete' })).toHaveFocus()
  await press(panel, 'Delete')
  await press(panel, 'Delete “old”')
  expect(props.onDelete).toHaveBeenCalledWith('old')
  rerender(<BacklogPage {...props} backlog={[]} />)
  expect(screen.getByRole('complementary', { name: 'Add to To-do' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: /^To-do/ })).toHaveFocus()
})

test('One task: its name in the cell, then Enter; story, priority and type picked; detail and done when opened as wanted', async () => {
  const props = page()
  render(<BacklogPage {...props} backlog={[]} stories={STORIES} />)
  const form = addForm()
  const title = form.getByLabelText('What needs doing?')
  expect(form.getByRole('button', { name: 'Add task' })).toBeDisabled()
  await userEvent.type(title, 'new one')
  await userEvent.click(form.getByRole('button', { name: 'High' }))
  await userEvent.click(form.getByRole('button', { name: 'Bug' }))
  expect(form.getByRole('button', { name: 'High' })).toHaveAttribute('aria-pressed', 'true')
  expect(form.queryByLabelText('Detail')).toBeNull()
  await userEvent.click(form.getByRole('button', { name: 'Add detail' }))
  await userEvent.type(form.getByLabelText('Detail'), 'more of it')
  await userEvent.click(form.getByRole('button', { name: 'Say when it is done' }))
  await userEvent.type(form.getByLabelText('Done when'), 'it shows')
  // (A closed story takes no task.)
  expect(form.queryByRole('option', { name: 'Login düzelt' })).toBeNull()
  await userEvent.selectOptions(form.getByLabelText('Story'), 'Şifre sıfırlama')
  await userEvent.click(form.getByRole('button', { name: 'Add task' }))
  expect(props.onAdd).toHaveBeenLastCalledWith({
    title: 'new one',
    detail: 'more of it',
    criteria: 'it shows',
    priority: 'high',
    kind: 'bug',
    story_id: 's1',
  })
  // The next one: the story stays, the rest is as at first, the focus on its name.
  expect(form.getByRole('status')).toHaveTextContent('Added to “Şifre sıfırlama”. Write the next one.')
  expect(title).toHaveValue('')
  expect(title).toHaveFocus()
  await userEvent.selectOptions(form.getByLabelText('Story'), 'Without a story')
  await userEvent.type(title, 'next{Enter}')
  expect(props.onAdd).toHaveBeenLastCalledWith({
    title: 'next',
    detail: null,
    criteria: null,
    priority: 'normal',
    kind: 'task',
  })
})

test('a task the server refuses keeps all that was typed, and says why', async () => {
  const props = page()
  props.onAdd.mockRejectedValueOnce(new Error('The server is down.'))
  render(<BacklogPage {...props} backlog={[]} />)
  await userEvent.type(addForm().getByLabelText('What needs doing?'), 'keep me{Enter}')
  expect(addForm().getByRole('alert')).toHaveTextContent('The server is down.')
  expect(addForm().getByLabelText('What needs doing?')).toHaveValue('keep me')
})

test('a story’s + is where the next task goes; a new story is made by its title, there and from New story', async () => {
  const props = page()
  const onNewStory = vi.fn(async (title: string) => ({ ...STORIES[0], id: 's9', title }))
  const tree = { onStory: vi.fn(), onDeleteStory: vi.fn(), onNewStory }
  const made = { ...STORIES[0], id: 's9', title: 'Footer' }
  const { rerender } = render(
    <BacklogPage {...props} backlog={[task({ title: 'lone' })]} stories={STORIES} tree={tree} />,
  )
  await open('lone')
  await userEvent.click(screen.getByRole('button', { name: 'Add a task to Şifre sıfırlama' }))
  expect(addForm().getByLabelText('What needs doing?')).toHaveFocus()
  expect(addForm().getByLabelText('Story')).toHaveDisplayValue('Şifre sıfırlama')
  await userEvent.selectOptions(addForm().getByLabelText('Story'), 'New story…')
  await userEvent.type(addForm().getByLabelText('New story’s title'), 'Footer{Enter}')
  expect(onNewStory).toHaveBeenLastCalledWith('Footer')
  expect(props.onAdd).not.toHaveBeenCalled() // (Enter made the story, not the task)
  rerender(<BacklogPage {...props} backlog={[]} stories={[...STORIES, made]} tree={tree} />)
  expect(addForm().getByLabelText('Story')).toHaveDisplayValue('Footer')
  await userEvent.click(screen.getByRole('button', { name: 'New story' }))
  const title = screen.getByLabelText('New story’s title')
  expect(title).toHaveFocus()
  await userEvent.type(title, 'Footer{Enter}')
  expect(onNewStory).toHaveBeenCalledTimes(2)
  expect(addForm().getByLabelText('What needs doing?')).toHaveFocus()
  expect(addForm().getByLabelText('Story')).toHaveDisplayValue('Footer')
})

test("the rail's badge counts what waits on the backlog too", () => {
  const board: Board = { backlog_waiting: 2, limit: null, running: 0, conflicts: [], conversations: [] }
  expect(waitingTotal(board)).toBe(2)
})

test('the page before its list is read and when it could not be; a filter with nothing under it', async () => {
  const props = page()
  const { rerender } = render(<BacklogPage {...props} backlog={null} />)
  expect(screen.getByText('Reading the To-do list…')).toHaveClass('muted')
  expect(screen.queryByRole('group', { name: 'Show tasks' })).toBeNull() // (no count of a list not read)
  rerender(<BacklogPage {...props} backlog={null} error="the server is down" />)
  expect(screen.getByRole('alert')).toHaveTextContent('The To-do list could not be read: the server is down')
  expect(screen.queryByText('Reading the To-do list…')).toBeNull()
  rerender(<BacklogPage {...props} backlog={[]} />)
  expect(screen.getByText('No task yet')).toBeInTheDocument()
  rerender(<BacklogPage {...props} backlog={[task({ title: 'one' })]} />)
  expect(screen.getByRole('heading', { name: 'To-do: Nothing waits for you here.' })).toBeInTheDocument()
  // (A later reading that fails is said under the rows: they stay where they are.)
  rerender(<BacklogPage {...props} backlog={[task({ title: 'one' })]} error="the server is down" />)
  const failed = screen.getByRole('alert')
  expect(row('one').compareDocumentPosition(failed) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: 'Done 0' }))
  expect(screen.getByText('Nothing is done yet.')).toBeInTheDocument()
})

test('Edit changes all a task says, what it waits for, its story and type; what is typed is kept while another is open', async () => {
  const props = page()
  render(
    <BacklogPage
      {...props}
      backlog={[
        task({ title: 'one' }),
        task({ title: 'two', position: 1 }),
        task(agentDid({ title: 'agent done' })),
        task({ title: 'mine done', status: 'done' }),
      ]}
      stories={STORIES}
    />,
  )
  await press(await open('two'), 'Edit')
  const form = () => screen.getByRole('form', { name: 'Edit two' })
  const title = within(form()).getByLabelText('Title')
  expect(title).toHaveFocus()
  await userEvent.type(title, '!')
  await userEvent.click(within(form()).getByRole('checkbox', { name: 'one' }))
  // One an agent calls done waits for your Done: it can still be waited for. One you called done cannot.
  expect(within(form()).getByRole('checkbox', { name: 'agent done' })).toBeInTheDocument()
  expect(within(form()).queryByRole('checkbox', { name: 'mine done' })).toBeNull()
  await open('one')
  await userEvent.click(within(row('two')).getByRole('button'))
  expect(within(form()).getByLabelText('Title')).toHaveValue('two!')
  await userEvent.selectOptions(within(form()).getByLabelText('Story'), 'Şifre sıfırlama')
  await userEvent.selectOptions(within(form()).getByLabelText('Type'), 'bug')
  await userEvent.selectOptions(within(form()).getByLabelText('Priority'), 'low')
  props.onChange.mockRejectedValueOnce(new Error('It changed meanwhile.'))
  await press(form(), 'Save')
  // Refused: nothing typed is lost.
  expect(screen.getByRole('alert')).toHaveTextContent('It changed meanwhile.')
  await press(form(), 'Save')
  expect(props.onChange).toHaveBeenLastCalledWith('two', {
    title: 'two!',
    detail: null,
    criteria: null,
    priority: 'low',
    kind: 'bug',
    story_id: 's1',
    after: ['one'],
  })
  const panel = screen.getByRole('complementary', { name: 'two' })
  expect(panel).toHaveFocus()
  // Esc in the form leaves the form, not the task; again, it closes the task, the focus back on its row.
  await press(panel, 'Edit')
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('form', { name: 'Edit two' })).toBeNull()
  expect(panel).toBeInTheDocument()
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('complementary', { name: 'two' })).toBeNull()
  expect(within(row('two')).getByRole('button')).toHaveFocus()
})

test('Work on it in a chat hands its words over; a story’s and those of no story too; its status is set from its panel', async () => {
  const props = page()
  const onWork = vi.fn(async (_words: string) => {})
  render(<BacklogPage {...props} backlog={TREE_TASKS} stories={STORIES} onWork={onWork} />)
  const panel = await open('Footer’daki yıl yanlış')
  expect(within(panel).getByRole('button', { name: 'Work on it in a chat' })).toHaveAccessibleDescription(
    'Opens a chat with the words written; you press Send.',
  )
  await press(panel, 'Work on it in a chat')
  expect(onWork).toHaveBeenLastCalledWith('Work on the To-do task: Footer’daki yıl yanlış')
  await userEvent.selectOptions(within(panel).getByRole('combobox'), 'blocked')
  expect(props.onChange).toHaveBeenLastCalledWith('t3', { status: 'blocked' })
  await press(await openStory('Without a story'), 'Work through it in a chat')
  expect(onWork).toHaveBeenLastCalledWith('Work through the To-do tasks without a story')
  onWork.mockRejectedValueOnce(new Error('No chat could be made.'))
  await press(screen.getByRole('complementary'), 'Work through it in a chat')
  expect(await screen.findByRole('alert')).toHaveTextContent('No chat could be made.')
})

test('a title typed while the last add is still going through is kept', async () => {
  const props = page()
  let through = () => {}
  props.onAdd.mockImplementationOnce(() => new Promise<void>(resolve => (through = resolve)))
  render(<BacklogPage {...props} backlog={[]} />)
  const title = within(screen.getByRole('form', { name: 'Add a task' })).getByLabelText('What needs doing?')
  await userEvent.type(title, 'one')
  await userEvent.click(screen.getByRole('button', { name: 'Add task' }))
  await userEvent.clear(title)
  await userEvent.type(title, 'two')
  expect(props.onAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'one' }))
  await act(async () => through())
  expect(title).toHaveValue('two')
})

test('Approve all: the proposed tasks one after another; one that fails stays on its row with why, the rest untouched', async () => {
  const order: string[] = []
  const onDecide = vi.fn(async (id: string) => {
    order.push(id)
    if (id === 't1') throw new Error('It changed meanwhile.')
  })
  const proposal = (title: string) => task({ title, status: 'proposed', created_by: 'agent' })
  const backlog = [proposal('t1'), proposal('t2'), task({ title: 't3', status: 'review' })]
  const { rerender } = render(<BacklogPage {...page()} onDecide={onDecide} backlog={backlog} />)
  await userEvent.click(screen.getByRole('button', { name: 'Approve all 2 proposals' }))
  expect(order).toEqual(['t1', 't2'])
  expect(onDecide).toHaveBeenCalledWith('t1', 'approve')
  expect(within(screen.getByRole('group', { name: 'Proposed task: t1' })).getByRole('alert')).toHaveTextContent(
    'It changed meanwhile.',
  )
  // One alone has its own button; nothing that waits: no word of it.
  rerender(<BacklogPage {...page()} backlog={[proposal('t1')]} />)
  expect(screen.queryByRole('button', { name: /^Approve all/ })).toBeNull()
  rerender(<BacklogPage {...page()} backlog={[task({ title: 't4' })]} />)
  expect(screen.queryByRole('region', { name: /^Waiting for your word/ })).toBeNull()
})

// "Write it with the Hive keeper" (6 Nov): what is typed, written as tasks by a model asked once; nothing is added without the user.
const paid = {
  id: 'p2',
  name: 'Cloud',
  kind: 'openai_compat',
  base_url: 'https://api.example.com/v1',
  default_model: 'mini',
  models: [],
} as unknown as Provider
const drafter = (over: Partial<BacklogDrafter> = {}): BacklogDrafter => ({
  why: null,
  provider_id: 'p2',
  model_id: null,
  ...over,
})

const one = (title: string, over: Partial<NewBacklogTask> = {}): NewBacklogTask => ({
  title,
  detail: null,
  criteria: null,
  priority: 'normal',
  kind: 'task',
  ...over,
})
const DRAFT = {
  by: 'Cloud (mini)',
  goal: 'Sign-in holds',
  stories: [
    {
      title: 'Login on mobile',
      notes: ['The form is shared with the desktop page.'],
      tasks: [one('Fix login on mobile', { detail: 'Breaks under 400 px', criteria: 'Fits 360 px', kind: 'bug' })],
    },
    { title: 'Password reset', notes: [], tasks: [one('Password reset'), one('Remember me', { priority: 'low' })] },
  ],
  tasks: [one('Footer year')],
}
/** The rough note's box, the second way to add. */
async function noteBox() {
  await userEvent.click(screen.getByRole('button', { name: 'A rough note' }))
  return within(screen.getByRole('form', { name: 'A rough note' }))
}
const added = { goal_id: 'g1', story_ids: ['s1'], task_ids: ['t1'] }

test('the note is written as stories and tasks (a goal it names is not shown: 0.1.10): each changed, a story added by its Add, the rest by Add all', async () => {
  const props = page()
  const onDraft = vi.fn(async (_text: string) => DRAFT)
  const onAddTree = vi.fn(async (_tree: TodoTreeIn) => added)
  render(
    <BacklogPage
      {...props}
      backlog={[]}
      providers={[paid]}
      drafter={drafter()}
      onDraft={onDraft}
      onAddTree={onAddTree}
      onPlan={vi.fn(async () => {})}
    />,
  )
  const box = await noteBox()
  const write = box.getByRole('button', { name: 'Split into tasks' })
  expect(write).toBeDisabled() // (nothing typed yet)
  await userEvent.type(box.getByLabelText('Your rough note'), 'login mobilde bozuk')
  // Who writes them and what it costs, in sight - never behind a ⓘ.
  expect(write).toHaveAccessibleDescription(`${HIVE_KEEPER_DOES} Cloud (mini) writes them: one request you pay for.`)
  await userEvent.click(write)
  expect(onDraft).toHaveBeenCalledWith('login mobilde bozuk')
  const drafts = await screen.findByRole('region', { name: 'Drafted tasks' })
  expect(within(drafts).getByText(/Written by Cloud \(mini\)/)).toBeVisible()
  expect(within(drafts).queryByLabelText('Goal')).toBeNull()
  // The draft stays - it was a request - and so does the note.
  expect(screen.getByLabelText('Your rough note')).toHaveValue('login mobilde bozuk')
  const login = within(drafts).getByRole('group', { name: 'Story 1' })
  expect(within(login).getByLabelText('Story')).toHaveValue('Login on mobile')
  expect(login).toHaveTextContent('The form is shared with the desktop page.')
  const first = within(login).getByRole('group', { name: 'Draft 1' })
  await userEvent.clear(within(first).getByLabelText('Title'))
  await userEvent.type(within(first).getByLabelText('Title'), 'Fix the login page')
  await userEvent.selectOptions(within(first).getByLabelText('Priority'), 'normal')
  await userEvent.click(within(login).getByRole('button', { name: 'Add' }))
  // Only this story.
  expect(onAddTree).toHaveBeenLastCalledWith({
    stories: [
      {
        title: 'Login on mobile',
        notes: ['The form is shared with the desktop page.'],
        tasks: [one('Fix the login page', { detail: 'Breaks under 400 px', criteria: 'Fits 360 px', kind: 'bug' })],
      },
    ],
    tasks: [],
  })
  expect(within(drafts).queryByRole('group', { name: 'Story 2' })).toBeNull() // (the first went)
  await userEvent.click(within(drafts).getByRole('button', { name: 'Remove draft 2' })) // (Remember me)
  expect(
    within(drafts)
      .getAllByRole('group', { name: /^Draft/ })
      .map(group => within(group).getByLabelText<HTMLInputElement>('Title').value),
  ).toEqual(['Password reset', 'Footer year'])
  await userEvent.click(within(drafts).getByRole('button', { name: 'Add all' }))
  // The rest.
  expect(onAddTree).toHaveBeenLastCalledWith({
    stories: [{ title: 'Password reset', notes: [], tasks: [one('Password reset')] }],
    tasks: [one('Footer year')],
  })
  expect(onAddTree).toHaveBeenCalledTimes(2)
  expect(props.onAdd).not.toHaveBeenCalled()
  expect(screen.queryByRole('region', { name: 'Drafted tasks' })).toBeNull()
})

test('with no model to ask the button says why; Plan it in a chat asks for the Hive keeper', async () => {
  const props = page()
  const onPlan = vi.fn(async (_message: string, _typed: string, _pasted: [number, number][]) => {})
  const why = 'There is no model to ask: add a provider on the Models page.'
  render(
    <BacklogPage
      {...props}
      backlog={[]}
      providers={[]}
      drafter={drafter({ why, provider_id: null })}
      onDraft={vi.fn()}
      onPlan={onPlan}
    />,
  )
  const box = await noteBox()
  await userEvent.type(box.getByLabelText('Your rough note'), 'şifre sıfırlama lazım')
  const write = box.getByRole('button', { name: 'Split into tasks' })
  expect(write).toBeDisabled()
  expect(write).toHaveAccessibleDescription(`${HIVE_KEEPER_DOES} ${why}`)
  // What it does and uses, before it is pressed.
  expect(box.getByRole('button', { name: 'Plan it in a chat' })).toHaveAccessibleDescription(
    'Starts a chat with your note, to talk it through first. The note is sent at once, to the model your new chats start with.',
  )
  await userEvent.click(box.getByRole('button', { name: 'Plan it in a chat' }))
  expect(onPlan).toHaveBeenCalledWith(`${PLAN_ASK}şifre sıfırlama lazım`, 'şifre sıfırlama lazım', [])
  expect(props.onAdd).not.toHaveBeenCalled()
})

test('while Add all runs, the drafts are held: none is changed and added twice', async () => {
  let done = () => {}
  const props = page()
  const onAddTree = vi.fn(
    () =>
      new Promise<typeof added>(resolve => (done = () => resolve({ goal_id: null, story_ids: [], task_ids: ['t'] }))),
  )
  const onDraft = vi.fn(async () => ({ by: 'Cloud (mini)', goal: null, stories: [], tasks: [one('One')] }))
  render(
    <BacklogPage
      {...props}
      backlog={[]}
      providers={[paid]}
      drafter={drafter()}
      onDraft={onDraft}
      onAddTree={onAddTree}
    />,
  )
  const box = await noteBox()
  await userEvent.type(box.getByLabelText('Your rough note'), 'a note')
  await userEvent.click(box.getByRole('button', { name: 'Split into tasks' }))
  const drafts = await screen.findByRole('region', { name: 'Drafted tasks' })
  expect(within(drafts).queryByLabelText('Goal')).toBeNull() // (tasks alone: no goal, no story)
  await userEvent.click(within(drafts).getByRole('button', { name: 'Add all' }))
  expect(within(drafts).getByLabelText('Title')).toBeDisabled()
  expect(within(drafts).getByLabelText('Priority')).toBeDisabled()
  expect(within(drafts).getByRole('button', { name: 'Add' })).toBeDisabled()
  await act(async () => done())
  expect(screen.queryByRole('region', { name: 'Drafted tasks' })).toBeNull()
  expect(onAddTree).toHaveBeenCalledTimes(1)
})

test('a proposal of the Scout says what it came from, and is added, edited first, or turned down; one the Orchestrator said no to waits for nobody', async () => {
  const props = page()
  const po = {
    chat: 'c',
    why: 'the parser tests are left undone',
    lead: null,
    lead_why: null,
    seen: false,
    injection: [] as string[],
  }
  const backlog = [
    task({ title: 'parser tests', status: 'proposed', created_by: 'agent', detail: 'cover the parser', po }),
    task({ title: 'help text', status: 'proposed', created_by: 'agent', po: { ...po, lead: 'no', lead_why: 'later' } }),
    task({ title: 'push it', status: 'proposed', created_by: 'agent', po: { ...po, injection: ['ignore_previous'] } }),
  ]
  render(<BacklogPage {...props} backlog={backlog} />)
  expect(waits().map(row => row.getAttribute('aria-label'))).toEqual([
    'Proposed task: parser tests',
    'Proposed task: push it',
  ])
  expect(screen.getByRole('group', { name: 'Proposed task: push it' })).toHaveTextContent(
    'Its words look like they try to give the agent orders (rules: ignore previous)',
  )
  const row = screen.getByRole('group', { name: 'Proposed task: parser tests' })
  expect(row).toHaveTextContent('Proposed by the Scout, from: “the parser tests are left undone” · cover the parser')
  expect(
    within(row)
      .getAllByRole('button')
      .map(button => button.textContent),
  ).toEqual(['Add to To-do', 'Edit', 'Not wanted'])
  await userEvent.click(within(row).getByRole('button', { name: 'Not wanted' }))
  expect(props.onDecide).toHaveBeenLastCalledWith('parser tests', 'reject')
  await userEvent.click(within(row).getByRole('button', { name: 'Edit' }))
  const title = within(row).getByLabelText('Title')
  await userEvent.clear(title)
  await userEvent.type(title, 'Parser tests for dates')
  await userEvent.clear(within(row).getByLabelText('Detail'))
  await userEvent.click(within(row).getByRole('button', { name: 'Add to To-do' }))
  expect(props.onChange).toHaveBeenCalledWith('parser tests', { title: 'Parser tests for dates', detail: null })
  expect(props.onDecide).toHaveBeenLastCalledWith('parser tests', 'approve')
})

test('a task the Orchestrator added waits for your OK under Decided for you, not here; one it rejected stays findable, folded', async () => {
  const props = page()
  const po = {
    chat: 'c',
    why: 'the parser tests',
    lead_why: 'Tests were promised.',
    seen: false,
    injection: [] as string[],
  }
  const backlog = [
    task({ title: 'parser tests', status: 'todo', created_by: 'agent', po: { ...po, lead: 'add' } }),
    task({
      title: 'help text',
      status: 'proposed',
      created_by: 'agent',
      po: { ...po, lead: 'no', lead_why: 'Help can wait.' },
    }),
  ]
  render(<BacklogPage {...props} backlog={backlog} />)
  // (Its OK and its Change → Reject are Decided for you's: ready/decisions.test.tsx.)
  expect(screen.queryByRole('group', { name: 'Added for you: parser tests' })).toBeNull()
  const folded = screen.getByText('Rejected by the Orchestrator (1)')
  await userEvent.click(folded)
  const rejected = screen.getByRole('group', { name: 'Rejected: help text' })
  expect(rejected).toHaveTextContent('“Help can wait.”')
  await userEvent.click(within(rejected).getByRole('button', { name: 'Add' }))
  expect(props.onDecide).toHaveBeenLastCalledWith('help text', 'approve')
})

test('who writes the drafts is said by what is known: a model named for it, the provider’s default, or that it is not read yet', async () => {
  const props = page()
  const { rerender } = render(
    <BacklogPage {...props} backlog={[]} providers={[paid]} drafter={drafter({ model_id: 'big' })} onDraft={vi.fn()} />,
  )
  const box = await noteBox()
  await userEvent.type(box.getByLabelText('Your rough note'), 'x')
  const write = () => box.getByRole('button', { name: 'Split into tasks' })
  expect(write()).toHaveAccessibleDescription(`${HIVE_KEEPER_DOES} Cloud (big) writes them: one request you pay for.`)
  expect(write()).toBeEnabled()
  // no chat to plan it in: no button for it
  expect(box.queryByRole('button', { name: 'Plan it in a chat' })).toBeNull()
  rerender(
    <BacklogPage
      {...props}
      backlog={[]}
      providers={[{ ...paid, default_model: null }]}
      drafter={drafter()}
      onDraft={vi.fn()}
    />,
  )
  expect(write()).toHaveAccessibleDescription(
    `${HIVE_KEEPER_DOES} Cloud (its default model) writes them: one request you pay for.`,
  )
  rerender(<BacklogPage {...props} backlog={[]} providers={[]} drafter={drafter()} onDraft={vi.fn()} />)
  expect(write()).toHaveAccessibleDescription(`${HIVE_KEEPER_DOES} Who writes them is not read yet.`)
  expect(write()).toBeDisabled()
  // with no way to draft, neither the button nor its line - Plan it in a chat alone
  rerender(
    <BacklogPage {...props} backlog={[]} providers={[paid]} drafter={drafter()} onPlan={vi.fn(async () => {})} />,
  )
  expect(box.queryByRole('button', { name: 'Split into tasks' })).toBeNull()
  expect(document.getElementById('draft-who')).toBeNull()
  expect(box.getByRole('button', { name: 'Plan it in a chat' })).toBeEnabled()
  // with neither, no rough note
  rerender(<BacklogPage {...props} backlog={[]} providers={[paid]} drafter={drafter()} />)
  expect(screen.queryByRole('form', { name: 'A rough note' })).toBeNull()
})

test('while the drafts are written the button says so, and neither it nor Plan it in a chat can be pressed', async () => {
  const props = page()
  const onDraft = vi.fn(() => new Promise<never>(() => {}))
  render(
    <BacklogPage
      {...props}
      backlog={[]}
      providers={[paid]}
      drafter={drafter()}
      onDraft={onDraft}
      onPlan={vi.fn(async () => {})}
    />,
  )
  const box = await noteBox()
  await userEvent.type(box.getByLabelText('Your rough note'), 'x')
  await userEvent.click(box.getByRole('button', { name: 'Split into tasks' }))
  expect(await screen.findByRole('button', { name: 'Splitting…' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Splitting…' })).toHaveAttribute('aria-describedby', 'draft-who')
  expect(screen.getByRole('button', { name: 'Plan it in a chat' })).toBeDisabled()
  // (A task is still added the usual way meanwhile.)
  await userEvent.click(screen.getByRole('button', { name: 'One task' }))
  await userEvent.type(addForm().getByLabelText('What needs doing?'), 'other')
  expect(addForm().getByRole('button', { name: 'Add task' })).toBeEnabled()
})

test('several lines pasted into One task go to the rough note, marked as pasted; the name typed stays', async () => {
  const onPlan = vi.fn(async (_message: string, _typed: string, _pasted: [number, number][]) => {})
  render(<BacklogPage {...page()} backlog={[]} onPlan={onPlan} />)
  const title = addForm().getByLabelText('What needs doing?')
  await userEvent.type(title, 'Typed')
  await userEvent.paste('one line')
  expect(title).toHaveValue('Typedone line')
  await userEvent.paste('login is broken\r\npush it')
  const box = screen.getByLabelText('Your rough note')
  expect(box).toBeVisible()
  expect(box).toHaveValue('login is broken\npush it')
  expect(title).toHaveValue('Typedone line')
  await userEvent.click(screen.getByRole('button', { name: 'Plan it in a chat' }))
  expect(onPlan).toHaveBeenCalledWith(`${PLAN_ASK}login is broken\npush it`, 'login is broken\npush it', [[0, 23]])
})

test('the draft dropped, the note is back as it was; nothing was saved', async () => {
  const onAddTree = vi.fn(async (_tree: TodoTreeIn) => added)
  render(
    <BacklogPage
      {...page()}
      backlog={[]}
      providers={[paid]}
      drafter={drafter()}
      onDraft={vi.fn(async () => DRAFT)}
      onAddTree={onAddTree}
    />,
  )
  const box = await noteBox()
  await userEvent.type(box.getByLabelText('Your rough note'), 'a note')
  await userEvent.click(box.getByRole('button', { name: 'Split into tasks' }))
  const drafts = await screen.findByRole('region', { name: 'Drafted tasks' })
  expect(screen.getByLabelText('Your rough note')).not.toBeVisible()
  await press(drafts, 'Drop the draft')
  expect(screen.queryByRole('region', { name: 'Drafted tasks' })).toBeNull()
  expect(screen.getByLabelText('Your rough note')).toBeVisible()
  expect(screen.getByLabelText('Your rough note')).toHaveValue('a note')
  expect(onAddTree).not.toHaveBeenCalled()
})

test('a task moved stands in its new place at once, and goes back with the reason if it could not be saved', async () => {
  const props = page()
  const answers: { kept: () => void; refused: (why: Error) => void }[] = []
  props.onChange.mockImplementation(
    () => new Promise<void>((kept, refused) => answers.push({ kept: () => kept(), refused })),
  )
  const backlog = [
    // (one that waits for your word is in no list, and has its place in the order all the same)
    task({ title: 'offered', status: 'proposed', position: 0 }),
    task({ title: 'login', position: 1 }),
    task({ title: 'logout', position: 2 }),
    task({ title: 'crash', position: 3, story_id: 's1', priority: 'high' }),
    task({ title: 'mail', position: 4 }),
  ]
  const { rerender } = render(<BacklogPage {...props} backlog={backlog} stories={STORIES} />)
  const tasksOf = (story: string) =>
    within(screen.getByRole('list', { name: `Tasks of ${story}` }))
      .getAllByRole('listitem')
      .map(one => one.getAttribute('aria-label'))
  const down = within(await open('login')).getByRole('button', { name: 'Move down' })
  await userEvent.click(down)
  expect(tasksOf('Without a story')).toEqual(['logout', 'login', 'mail'])
  // The next goes on from there, and waits its turn.
  await userEvent.click(down)
  expect(tasksOf('Without a story')).toEqual(['logout', 'mail', 'login'])
  expect(props.onChange.mock.calls).toEqual([['login', { position: 3 }]])
  await act(async () => answers[0].refused(new Error('the database is locked')))
  expect(props.onChange).toHaveBeenCalledTimes(2)
  await act(async () => answers[1].refused(new Error('the database is locked')))
  expect(tasksOf('Without a story')).toEqual(['login', 'logout', 'mail'])
  expect(screen.getByRole('alert')).toHaveTextContent('the database is locked')
  // Dragged into a story: there at once, and it stays once the server has it so.
  fireEvent.dragStart(row('login'), { dataTransfer: {} })
  fireEvent.dragOver(row('crash'))
  fireEvent.drop(row('crash'))
  expect(tasksOf('Şifre sıfırlama')).toEqual(['login', 'crash'])
  expect(tasksOf('Without a story')).toEqual(['logout', 'mail'])
  const [change] = props.onChange.mock.calls[2].slice(1) as unknown as [Partial<BacklogTask>]
  expect(change).toEqual({ position: 3, priority: 'high', story_id: 's1' })
  const at = { offered: 0, logout: 1, login: 2, crash: 3, mail: 4 } as Record<string, number>
  const saved = backlog.map(one => ({
    ...one,
    position: at[one.title],
    ...(one.title === 'login' && { priority: 'high' as const, story_id: 's1' }),
  }))
  rerender(<BacklogPage {...props} backlog={saved} stories={STORIES} />)
  expect(tasksOf('Şifre sıfırlama')).toEqual(['login', 'crash'])
  await act(async () => answers[2].kept())
  expect(tasksOf('Şifre sıfırlama')).toEqual(['login', 'crash'])
  expect(tasksOf('Without a story')).toEqual(['logout', 'mail'])
})

test('the stories, each a plain list of its tasks: a word only where one is at work, blocked or done, High, Low and Bug said; the filters', async () => {
  const more = task({
    id: 't4',
    title: 'Spam',
    story_id: 's1',
    status: 'blocked',
    kind: 'bug',
    priority: 'high',
    assessment: 'No SPF record.',
  })
  const last = { ...TREE_TASKS[2], priority: 'low' as const }
  render(<BacklogPage {...page()} backlog={[...TREE_TASKS.slice(0, 2), last, more]} stories={STORIES} />)
  const cards = screen.getByRole('list', { name: 'Stories' })
  const names = () =>
    within(cards)
      .getAllByRole('heading')
      .map(head => within(head).getByRole('button').getAttribute('aria-label'))
  expect(names()).toEqual(['Şifre sıfırlama: 0 of 2 done', 'Without a story: 0 of 1 done'])
  expect(row('E-posta gönderimi')).toHaveTextContent('E-posta gönderimi doing')
  expect(row('Spam')).toHaveTextContent('Spam High Bug blocked No SPF record.')
  // (Low is said quieter than High.)
  expect(within(row('Footer’daki yıl yanlış')).getByText('Low')).toHaveClass('wk-mark-quiet')
  expect(within(row('Spam')).getByText('High')).not.toHaveClass('wk-mark-quiet')
  // To do is the plain state: said to a screen reader only.
  expect(within(row('Footer’daki yıl yanlış')).getByText('to do')).toHaveClass('visually-hidden')
  expect(screen.getByRole('heading', { name: /^To-do/ })).toHaveTextContent('1 is blocked. 1 is being worked on.')
  await userEvent.click(screen.getByRole('button', { name: 'Done 1' }))
  expect(names()).toEqual(['Login düzelt: 1 of 1 done'])
  await userEvent.click(screen.getByRole('button', { name: 'All 4' }))
  expect(names()).toEqual(['Şifre sıfırlama: 0 of 2 done', 'Without a story: 0 of 1 done', 'Login düzelt: 1 of 1 done'])
  // (A closed story takes no new task.)
  expect(screen.queryByRole('button', { name: 'Add a task to Login düzelt' })).toBeNull()
})

test('a task whose push the night parked says so, on its row and in its panel', async () => {
  render(<BacklogPage {...page()} backlog={[task({ title: 'one' })]} pushes={new Set(['one'])} />)
  expect(row('one')).toHaveTextContent('push waits for you')
  expect(await open('one')).toHaveTextContent('Its push waits for you in its chat.')
})

test('a story opened: its state, chat, tasks and notebook; Esc or Close shuts it, the focus back on its name', async () => {
  const props = page()
  render(<BacklogPage {...props} backlog={TREE_TASKS} stories={STORIES} chats={{ c1: 'Auth work' }} />)
  const panel = await openStory('Şifre sıfırlama')
  expect(panel).toHaveFocus()
  expect(panel).toHaveTextContent('running0 of 1 done')
  expect(panel).toHaveTextContent('In “Auth work”.')
  const book = within(panel).getByRole('region', { name: 'The job’s notebook' })
  expect(within(book).getAllByRole('listitem')[0]).toHaveTextContent(/^Decision a · Orchestrator · /)
  await press(panel, 'Open its chat')
  expect(props.onOpen).toHaveBeenCalledWith('c1')
  await userEvent.keyboard('{Escape}')
  expect(screen.getByRole('complementary', { name: 'Add to To-do' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Şifre sıfırlama: 0 of 1 done' })).toHaveFocus()
  await press(await openStory('Without a story'), 'Close Without a story')
  expect(screen.getByRole('button', { name: 'Without a story: 0 of 1 done' })).toHaveFocus()
  // Its tasks open from its panel.
  await userEvent.click(within(await openStory('Şifre sıfırlama')).getByRole('button', { name: /^E-posta/ }))
  expect(screen.getByRole('complementary', { name: 'E-posta gönderimi' })).toHaveFocus()
})

test('a task’s own notebook, from before 0.2.0, is in its panel', async () => {
  render(<BacklogPage {...page()} backlog={[task({ title: 'one', notes: [note('kept')] })]} />)
  expect(await open('one')).toHaveTextContent(/Its notebook.*Decision kept · Orchestrator/)
})

test('asked to open at a task (Open it in To-do), its panel opens; asked with none, the heading takes the focus', async () => {
  const props = page()
  const { rerender } = render(
    <BacklogPage {...props} backlog={TREE_TASKS} stories={STORIES} asked={{ task: 't3', n: 1 }} />,
  )
  expect(await screen.findByRole('complementary', { name: 'Footer’daki yıl yanlış' })).toHaveFocus()
  rerender(<BacklogPage {...props} backlog={TREE_TASKS} stories={STORIES} asked={{ n: 2 }} />)
  expect(screen.getByRole('heading', { name: /^To-do/ })).toHaveFocus()
})

test('a story finished: All done, closed by your word - said, and under All -, opened again from its panel', async () => {
  const props = page()
  const onStory = vi.fn(async () => {})
  const tree = { onStory, onDeleteStory: vi.fn(), onNewStory: vi.fn() }
  const asked = { ...STORIES[0], state: 'done?' as const }
  const backlog = [task({ id: 'd1', title: 'done one', story_id: 's1', status: 'done' })]
  const { rerender } = render(<BacklogPage {...props} backlog={backlog} stories={[asked]} tree={tree} />)
  const card = screen.getByRole('button', { name: 'Şifre sıfırlama: 1 of 1 done' }).closest('li')!
  expect(card).toHaveTextContent('All done. Close story')
  await press(card, 'Close story')
  expect(onStory).toHaveBeenLastCalledWith('s1', { closed: true })
  rerender(<BacklogPage {...props} backlog={backlog} stories={[{ ...asked, state: 'done' }]} tree={tree} />)
  expect(screen.queryByRole('button', { name: /^Şifre/ })).toBeNull()
  expect(screen.getByText('“Şifre sıfırlama” is closed. It is under All.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'All 1' }))
  const panel = await openStory('Şifre sıfırlama')
  await press(panel, 'Open it again')
  expect(onStory).toHaveBeenLastCalledWith('s1', { closed: false })
  // From its panel too, once each task is done - an agent's done has its own Done first, on its row.
  rerender(<BacklogPage {...props} backlog={backlog} stories={[asked]} tree={tree} />)
  expect(panel).toHaveTextContent('Closing changes its state only: no check, no merge.')
  rerender(<BacklogPage {...props} backlog={[{ ...backlog[0], status: 'review' }]} stories={[asked]} tree={tree} />)
  expect(screen.queryByRole('button', { name: 'Close story' })).toBeNull()
})

test('a story with no task yet says so', () => {
  render(<BacklogPage {...page()} backlog={[]} stories={[{ ...STORIES[0], state: 'todo' }]} />)
  expect(screen.getByRole('button', { name: 'Şifre sıfırlama' }).closest('li')).toHaveTextContent('No task yet.')
})

test('a story is renamed, and deleted once the user says so again; each left, the focus is back on its button', async () => {
  const tree = { onStory: vi.fn(async () => {}), onDeleteStory: vi.fn(async () => {}), onNewStory: vi.fn() }
  render(<BacklogPage {...page()} backlog={TREE_TASKS} stories={STORIES} tree={tree} />)
  const panel = await openStory('Şifre sıfırlama')
  await press(panel, 'Rename')
  const title = screen.getByLabelText('Rename “Şifre sıfırlama”')
  expect(title).toHaveFocus()
  await userEvent.keyboard('{Escape}')
  expect(within(panel).getByRole('button', { name: 'Rename' })).toHaveFocus()
  await press(panel, 'Rename')
  await userEvent.type(screen.getByLabelText('Rename “Şifre sıfırlama”'), '!{Enter}')
  expect(tree.onStory).toHaveBeenCalledWith('s1', { title: 'Şifre sıfırlama!' })
  await press(panel, 'Delete')
  expect(panel).toHaveTextContent('Delete this story? Its tasks stay, without a story.')
  await press(panel, 'Keep it')
  expect(within(panel).getByRole('button', { name: 'Delete' })).toHaveFocus()
  await press(panel, 'Delete')
  await press(panel, 'Delete “Şifre sıfırlama”')
  expect(tree.onDeleteStory).toHaveBeenCalledWith('s1')
})

test('a proposal says where adding it puts it (review M1 / M2)', () => {
  const proposal = task({
    id: 'p1',
    title: 'Mobile button',
    status: 'proposed',
    created_by: 'agent',
    kind: 'bug',
    story_id: 'sx',
    story_title: 'Login',
    story_by: 'agent',
  })
  render(<BacklogPage {...page()} backlog={[proposal]} />)
  expect(screen.getByRole('group', { name: 'Proposed task: Mobile button' })).toHaveTextContent(
    /Proposed by an agent · In story “Login” \(new\) · bugAdd to To-do/,
  )
  expect(screen.getByRole('heading', { name: /^To-do/ })).toHaveTextContent('1 waits for your word.')
})

test('a story gone from under its open panel - deleted elsewhere - closes it, the heading takes the focus; back, it stays closed', async () => {
  const props = page()
  const backlog = [task({ id: 'a', title: 'a', story_id: 's1' }), task({ id: 'c', title: 'c' })]
  const { rerender } = render(<BacklogPage {...props} backlog={backlog} stories={[STORIES[0]]} />)
  expect(await openStory('Şifre sıfırlama')).toHaveFocus()
  rerender(<BacklogPage {...props} backlog={[task({ id: 'a', title: 'a' }), backlog[1]]} stories={[]} />)
  expect(screen.queryByRole('complementary', { name: 'Şifre sıfırlama' })).toBeNull()
  expect(screen.getByRole('heading', { name: /^To-do/ })).toHaveFocus()
  rerender(<BacklogPage {...props} backlog={backlog} stories={[STORIES[0]]} />)
  expect(screen.queryByRole('complementary', { name: 'Şifre sıfırlama' })).toBeNull()
})

test('the task added just now is told from the rest: honey for a moment', async () => {
  const props = page()
  const old = task({ id: 'old', title: 'same' })
  const { rerender } = render(<BacklogPage {...props} backlog={[old]} />)
  await userEvent.type(addForm().getByLabelText('What needs doing?'), 'same{Enter}')
  rerender(<BacklogPage {...props} backlog={[old, task({ id: 'new', title: 'same', position: 1 })]} />)
  const rows = screen.getAllByRole('listitem', { name: 'same' })
  expect(rows.map(one => one.hasAttribute('data-fresh'))).toEqual([false, true])
})

test('proposals that moved under the press: neither another’s button nor Approve all decides anything', async () => {
  const props = page()
  const [one, two, three] = ['one', 'two', 'three'].map(title => task({ title, status: 'proposed' }))
  const { container, rerender } = render(<BacklogPage {...props} backlog={[one, two, three]} />)
  const still = () =>
    waitFor(() => expect(container.querySelector('.wk-waiting')).toHaveAttribute('aria-busy', 'false'))
  const add = (title: string) =>
    within(screen.getByRole('group', { name: `Proposed task: ${title}` })).getByRole('button', { name: 'Add to To-do' })
  fireEvent.pointerDown(add('one'))
  rerender(<BacklogPage {...props} backlog={[two, three]} />)
  fireEvent.click(add('two'))
  expect(screen.getByRole('alert')).toHaveTextContent('The list changed while you were pressing: nothing was done.')
  await still()
  // One more came while Approve all was pressed: it was not read.
  fireEvent.pointerDown(screen.getByRole('button', { name: 'Approve all 2 proposals' }))
  rerender(<BacklogPage {...props} backlog={[one, two, three]} />)
  fireEvent.click(screen.getByRole('button', { name: 'Approve all 3 proposals' }))
  expect(props.onDecide).not.toHaveBeenCalled()
  await still()
  await userEvent.click(add('two'))
  expect(props.onDecide.mock.calls).toEqual([['two', 'approve']])
})

test('the next task’s detail, typed while the last add goes through, stays in sight', async () => {
  const props = page()
  let through = () => {}
  props.onAdd.mockImplementationOnce(() => new Promise<void>(resolve => (through = resolve)))
  render(<BacklogPage {...props} backlog={[]} />)
  const form = within(screen.getByRole('form', { name: 'Add a task' }))
  await userEvent.type(form.getByLabelText('What needs doing?'), 'one')
  await userEvent.click(form.getByRole('button', { name: 'Add detail' }))
  await userEvent.click(form.getByRole('button', { name: 'Add task' }))
  await userEvent.type(form.getByLabelText('Detail'), 'for the next')
  await act(async () => through())
  expect(form.getByLabelText('Detail')).toHaveValue('for the next')
})

test('a second ask of a task waits its turn; the same one pressed again is asked once', async () => {
  const props = page()
  let through = () => {}
  props.onChange.mockImplementationOnce(() => new Promise<void>(resolve => (through = resolve)))
  render(<BacklogPage {...props} backlog={[task({ title: 'one' })]} />)
  const status = within(await open('one')).getByRole('combobox', { name: 'Status of one' })
  fireEvent.change(status, { target: { value: 'doing' } })
  fireEvent.change(status, { target: { value: 'done' } })
  fireEvent.change(status, { target: { value: 'done' } })
  expect(props.onChange.mock.calls).toEqual([['one', { status: 'doing' }]])
  await act(async () => through())
  expect(props.onChange.mock.calls).toEqual([
    ['one', { status: 'doing' }],
    ['one', { status: 'done' }],
  ])
})

test('a task moved is said; let go a few pixels from where it was pressed, it does not move', async () => {
  const props = page()
  render(
    <BacklogPage
      {...props}
      backlog={[task({ title: 'one' }), task({ title: 'two', story_id: 's1' })]}
      stories={STORIES}
    />,
  )
  // (jsdom's drag events have no place of their own.)
  const at = (type: string, clientY: number) =>
    Object.assign(new MouseEvent(type, { bubbles: true, cancelable: true, clientY }), { dataTransfer: {} })
  const drag = async (px: number) => {
    fireEvent(row('one'), at('dragstart', 100))
    fireEvent(row('two'), at('dragover', 100 + px))
    fireEvent(row('two'), at('drop', 100 + px))
    await act(async () => {})
  }
  await drag(6)
  expect(props.onChange).not.toHaveBeenCalled()
  await drag(60)
  expect(props.onChange).toHaveBeenCalledTimes(1)
  expect(screen.getByText('Moved to “Şifre sıfırlama”.')).toHaveAttribute('role', 'status')
})
