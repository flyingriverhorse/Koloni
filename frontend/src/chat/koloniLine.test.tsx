import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { Message, Provider } from '../api/types'
import { useApp } from '../state/store'
import {
  assistantMessage,
  convState,
  fileChange,
  memoryRecord,
  projectMemory,
  run,
  userMessage,
} from '../test-fixtures'
import { KoloniLine } from './KoloniLine'
import { MessageList } from './MessageList'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  useApp.setState(useApp.getInitialState(), true)
})

const line = (content: string) => ({ id: 'm1', role: 'koloni', content }) as Message

test('a chat role unfolds, and only its proposal can be kept and opened on Agents', async () => {
  const asked = vi.fn(async () => new Response('{}', { status: 200 }))
  vi.stubGlobal('fetch', asked)
  const loadRoles = vi.fn().mockResolvedValue(undefined)
  useApp.setState({ loadRoles })
  const onRole = vi.fn()
  const role = {
    id: 'abc',
    kept: false,
    description: 'Checks texts.',
    instructions: 'Name every typo.',
    sources: ['docs/'],
    tools: ['read_file'],
    servers: ['docs'],
    skills: ['proof'],
    model: 'Fast / deep',
    why: '',
  }
  const made = { ...line('Made a role for this chat: Checker'), chat_role: role }
  const { rerender } = render(<KoloniLine message={made} />)
  expect(screen.queryByRole('button')).toBeNull()
  await userEvent.click(screen.getByText(made.content))
  expect(screen.getByText('Tools: read_file')).toBeVisible()
  const proposal = { ...line('Checker'), id: 'm2', chat_role: { ...role, why: 'It caught a typo.' } }
  rerender(<KoloniLine message={proposal} onRole={onRole} />)
  for (const word of [
    'Keep Checker for your other chats?',
    'It caught a typo.',
    'Checks texts.',
    'Model: Fast / deep · 1 tool · server docs · skill proof',
  ])
    expect(screen.getByText(word)).toBeVisible()
  await userEvent.click(screen.getByText('What it is told, and all it may use'))
  for (const word of ['Name every typo.', 'Learns from: docs/', 'Tools: read_file'])
    expect(screen.getByText(word)).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Keep this role' }))
  expect(asked).toHaveBeenCalledWith('/api/roles/abc/keep', expect.objectContaining({ method: 'POST' }))
  expect(loadRoles).toHaveBeenCalledOnce()
  rerender(<KoloniLine message={{ ...proposal, chat_role: { ...proposal.chat_role, kept: true } }} onRole={onRole} />)
  await userEvent.click(screen.getByRole('button', { name: 'Open it' }))
  expect(onRole).toHaveBeenCalledWith('abc')
  expect(screen.queryByText('Keep this role')).toBeNull()
})

test('suggest_preference at Add them, tell me: the chat says what was added, and Undo takes it out', async () => {
  const asked = vi.fn(async () => new Response(null, { status: 204 }))
  vi.stubGlobal('fetch', asked)
  const loadMemory = vi.fn().mockResolvedValue(undefined)
  useApp.setState({ loadMemory })
  const { rerender } = render(<KoloniLine message={line('Added to your preferences: "Never push without asking."')} />)
  expect(screen.getByRole('note')).toHaveTextContent('Added to your preferences: "Never push without asking." · Undo')
  await userEvent.click(screen.getByRole('button', { name: 'Undo' }))
  await waitFor(() =>
    expect(asked).toHaveBeenCalledWith('/api/preference-lines/m1/undo', expect.objectContaining({ method: 'POST' })),
  )
  expect(loadMemory).toHaveBeenCalled()
  rerender(<KoloniLine message={line('Added to your preferences: "Never push without asking." · undone')} />)
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
  rerender(<KoloniLine message={line('Coder was named but never opened.')} />)
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
  // a wish for this project alone has the same way back
  rerender(<KoloniLine message={line('Kept for this project: "Write tests first."')} />)
  expect(screen.getByRole('button', { name: 'Undo' })).toBeInTheDocument()
})

test('Learned: See unfolds the record, Undo takes it out, and the line says how it stands since', async () => {
  const asked = vi.fn(async () => new Response('{}', { status: 200 }))
  vi.stubGlobal('fetch', asked)
  const note = memoryRecord('n1', { text: 'Port 8191 must be free.', kind: 'tried', detail: 'Ran it twice.' })
  const loadMemory = vi.fn().mockResolvedValue(undefined)
  useApp.setState({ loadMemory, memory: projectMemory({ journal: [note] }) })
  const learned = { ...line('Learned: "Port 8191 must be free."'), memory: ['n1'] }
  render(<KoloniLine message={learned} />)
  expect(screen.queryByText(/Ran it twice/)).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'See' }))
  expect(screen.getByText(/Ran it twice/)).toBeInTheDocument()
  expect(screen.getByText('what was tried')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Undo' }))
  await waitFor(() =>
    expect(asked).toHaveBeenCalledWith('/api/memory/n1/undo', expect.objectContaining({ method: 'POST' })),
  )
  expect(loadMemory).toHaveBeenCalled()
  const now = (status: 'rejected' | 'superseded') =>
    act(() => useApp.setState({ memory: projectMemory({ past: [{ ...note, status }] }) }))
  now('rejected')
  expect(screen.getByRole('note')).toHaveTextContent('Learned: "Port 8191 must be free." · undone · See')
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
  now('superseded')
  expect(screen.getByRole('note')).toHaveTextContent('· replaced since · See')
})

test('From memory: what the Orchestrator looked up can be seen, with nothing to undo; it stays in sight beside the fold', async () => {
  const note = memoryRecord('n1', { text: 'Port 8191 must be free.', about: 'test port' })
  useApp.setState({ memory: projectMemory({ journal: [note] }) })
  const said: Message = {
    ...assistantMessage('k', 'a', 'From memory: "test port"'),
    role: 'koloni',
    agent_id: null,
    memory: ['n1'],
  }
  render(
    <MessageList
      onRemoveQueued={vi.fn()}
      onOpenChange={vi.fn()}
      onDecide={vi.fn()}
      state={convState({
        runs: [run('a', 'completed')],
        messages: [userMessage('a', 'why do the tests hang?'), said, assistantMessage('m1', 'a', 'The port is taken.')],
      })}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'See' }))
  expect(screen.getByText('Port 8191 must be free.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
})

test('suggest_preference heard a wish for this task alone: the chat says it was not kept, and Keep it anyway puts it on its card', async () => {
  const asked = vi.fn(async () => new Response(null, { status: 204 }))
  vi.stubGlobal('fetch', asked)
  const loadMemory = vi.fn().mockResolvedValue(undefined)
  useApp.setState({ loadMemory })
  const said = 'Not kept, for this task only: "Please rename hello.py now."'
  const { rerender } = render(<KoloniLine message={line(said)} />)
  expect(screen.getByRole('note')).toHaveTextContent(`${said} · Keep it anyway`)
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Keep it anyway' }))
  await waitFor(() =>
    expect(asked).toHaveBeenCalledWith('/api/preference-lines/m1/keep', expect.objectContaining({ method: 'POST' })),
  )
  expect(loadMemory).toHaveBeenCalled()
  rerender(<KoloniLine message={line(`${said} · on a card`)} />)
  expect(screen.queryByRole('button', { name: 'Keep it anyway' })).toBeNull()
})

test('G110: where an answer’s work is, said after a later message came, stands under that answer', () => {
  // (a background agent's work came to wait on its card after the answer that opened it ended, and
  // after the user wrote again: KOLONİ's line is that answer's, made late)
  const late: Message = {
    ...assistantMessage('l', 'a', 'Not in the project yet: a.py waits on its card.'),
    role: 'landed',
    agent_id: null,
  }
  const { container } = render(
    <MessageList
      onRemoveQueued={vi.fn()}
      onOpenChange={vi.fn()}
      onDecide={vi.fn()}
      state={convState({
        runs: [run('a', 'completed'), run('b', 'completed')],
        messages: [
          userMessage('a', 'open the Coder and answer at once'),
          assistantMessage('m1', 'a', 'The Coder is at work.'),
          userMessage('b', 'and the docs?'),
          assistantMessage('m2', 'b', 'Docs are fine.'),
          late,
        ],
      })}
    />,
  )
  const text = container.textContent ?? ''
  expect(text.indexOf('The Coder is at work.')).toBeLessThan(text.indexOf('Not in the project yet'))
  expect(text.indexOf('Not in the project yet')).toBeLessThan(text.indexOf('and the docs?'))
})

test('the line of where the work is takes back each attached file its answer put into the project, while it is there', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const landed: Message = {
    ...assistantMessage('l', 'a', 'In the project: images/logo.png (binary) and index.html: +1 −0 in all.'),
    role: 'landed',
    agent_id: null,
  }
  const put = (id: string, over = {}) => fileChange(id, 'a', { path: `images/${id}.png`, attachment_id: 'f1', ...over })
  const shown = (logo = {}) => (
    <MessageList
      onRemoveQueued={vi.fn()}
      onOpenChange={vi.fn()}
      onDecide={onDecide}
      state={convState({
        runs: [run('a', 'completed'), run('b', 'completed')],
        messages: [userMessage('a', 'put it on a page'), assistantMessage('m1', 'a', 'Done.'), landed],
        fileChanges: [
          put('logo', logo),
          put('branch', { status: 'in_copy' }),
          { ...put('later'), run_id: 'b' },
          fileChange('page', 'a', { path: 'index.html' }),
        ],
      })}
    />
  )
  const { rerender } = render(shown())
  const note = screen.getByRole('note')
  expect(within(note).getAllByRole('button')).toHaveLength(1)
  await userEvent.click(within(note).getByRole('button', { name: 'Revert logo.png' }))
  expect(onDecide).toHaveBeenCalledExactlyOnceWith('logo')
  rerender(shown({ status: 'reverted' }))
  expect(within(screen.getByRole('note')).queryByRole('button')).toBeNull()
})

test.each([
  ['superseded', ' · replaced since'],
  ['active', ''],
] as const)(
  'one that is not loaded is asked for by its id: whose project it is of, and no Undo (%s)',
  async (status, since) => {
    const far = memoryRecord('far', { text: 'Port 9000 is theirs.', status, from_project: 'shop' })
    const asked = vi.fn(async () => new Response(JSON.stringify(far), { status: 200 }))
    vi.stubGlobal('fetch', asked)
    useApp.setState({ projectId: 'p1', memory: projectMemory() })
    render(<KoloniLine message={{ ...line('Learned: "Port 9000 is theirs."'), memory: ['far'] }} />)
    expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'See' }))
    expect(await screen.findByText('from project shop')).toBeInTheDocument()
    expect(screen.getByText('Port 9000 is theirs.')).toBeInTheDocument()
    expect(asked).toHaveBeenCalledWith('/api/projects/p1/memory/far', expect.anything())
    expect(screen.getByRole('note')).toHaveTextContent(`Learned: "Port 9000 is theirs."${since} · See`)
    expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
  },
)

test('note_model: the line says what was noted on which model; See in Models opens that model, Undo takes it back', async () => {
  const asked = vi.fn(async () => new Response(null, { status: 204 }))
  vi.stubGlobal('fetch', asked)
  const loadProviders = vi.fn().mockResolvedValue(undefined)
  const lists = (id: string, name: string) => ({ id, models: [{ name }] }) as Provider
  useApp.setState({ loadProviders, providers: [lists('p1', 'haiku'), lists('p2', 'haiku:4b')] })
  const onModels = vi.fn()
  const said =
    'Noted on haiku:4b (Local): "never for a refactor", from your words "Never let haiku refactor.", in place of "for tests"'
  const { rerender } = render(<KoloniLine message={line(said)} onModels={onModels} />)
  expect(screen.getByRole('note')).toHaveTextContent(`${said} · See in Models · Undo`)
  await userEvent.click(screen.getByRole('button', { name: 'See in Models' }))
  expect(onModels).toHaveBeenCalledWith('model:p2:haiku:4b')
  await userEvent.click(screen.getByRole('button', { name: 'Undo' }))
  await waitFor(() =>
    expect(asked).toHaveBeenCalledWith('/api/tiers/notes/m1/undo', expect.objectContaining({ method: 'POST' })),
  )
  expect(loadProviders).toHaveBeenCalled()
  rerender(<KoloniLine message={line(`${said} · undone`)} onModels={onModels} />)
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
})
