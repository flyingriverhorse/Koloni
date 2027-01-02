import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ComponentProps } from 'react'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import type { Board } from '../api/types'
import { requestOf } from '../canvas/thread.fixtures'
import { agent, boardTurn, convState, question, run, toolCall } from '../test-fixtures'
import { RunStatus } from './RunStatus'

type Conv = ComponentProps<typeof RunStatus>['conv']
const bar = (conv: Conv, over: Partial<ComponentProps<typeof RunStatus>> = {}) => (
  <RunStatus
    conv={conv}
    connection="open"
    board={boardOf()}
    boardFailed={false}
    place={null}
    every={60_000}
    onOpen={() => {}}
    onChats={() => {}}
    projectId={null}
    {...over}
  />
)
const state = () => document.querySelector('.now') as HTMLElement
const said = () => state().querySelector('.now-words')?.textContent
const chat = (id: string, title: string, over: Partial<Board['conversations'][number]> = {}) => ({
  conversation_id: id,
  title,
  agents: [],
  merges_pending: 0,
  unseen: false,
  turn: null,
  ...over,
})
const boardOf = (...conversations: ReturnType<typeof chat>[]) => ({ conversations }) as unknown as Board
const waits = (id: string, title: string) => chat(id, title, { merges_pending: 1 })
const works = (id: string, title: string) => chat(id, title, { turn: boardTurn(`run-${id}`, 'running', null) })

/** The first reads of what is held and of the other chats are in. */
const read = () => waitFor(() => expect(said()).not.toBe('Reading…'))

beforeEach(() =>
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify({ held: false, since: null, running: 0, stopped: [], stopping: 0 }))),
  ),
)
afterEach(() => vi.unstubAllGlobals())

test('what waits for you is said by who asks; its panel says where to answer, and goes there', async () => {
  const conv = convState({
    runs: [run('r', 'waiting_approval')],
    agents: [agent('r')],
    questions: [question('q', 'r')],
  })
  const onOpen = vi.fn()
  const own = { projectId: conv.conversation.project_id }
  const { rerender } = render(bar(conv, { ...own, onOpen }))
  expect(said()).toBe('Orchestrator waits for you')
  expect(state()).toHaveClass('now-wait')
  await userEvent.click(state())
  expect(screen.getByRole('dialog', { name: 'What is going on' })).toHaveTextContent(
    'It asks in the chat, and on Work.',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Go to it' }))
  expect(onOpen).toHaveBeenCalledWith(conv.conversation.id)
  expect(screen.queryByRole('dialog')).toBeNull()
  // Waiting, with nothing read of what for: said all the same.
  rerender(bar({ ...conv, questions: [question('q', 'r', { status: 'answered', answer: 'hey' })] }))
  expect(said()).toBe('Waits for you')
})

test('who works is said by name, more by their number; the tokens beside it, what nobody reported never a zero', () => {
  const lead = agent('r', 'waiting', { id: 'lead', input_tokens: 1000, output_tokens: 200 })
  // (No name of its own: its role's.)
  const sub = agent('r', 'running', {
    id: 's1',
    name: '',
    role_name: 'Coder',
    depth: 1,
    input_tokens: 200,
    output_tokens: 34,
  })
  const conv = convState({ runs: [run('r', 'running')], agents: [lead, sub] })
  const { rerender } = render(bar(conv))
  expect(state()).toHaveAccessibleName('Coder at work, 1,200 in, 234 out, context 1,000 tokens')
  expect(state()).toHaveClass('now-run')
  expect(state()).toHaveAttribute('aria-expanded', 'false')
  rerender(bar({ ...conv, agents: [lead, sub, { ...sub, id: 's2', name: 'Tester' }] }))
  expect(said()).toBe('2 agents at work')
  // An agent that did not say its tokens: what was said, and how many did not.
  rerender(bar({ ...conv, agents: [lead, { ...sub, output_tokens: null }] }))
  expect(state()).toHaveAccessibleName(/≥ 1k tokens · 1 unknown/)
  rerender(bar(convState({ runs: [run('r', 'running')], agents: [agent('r', 'running')] })))
  expect(state()).toHaveAccessibleName('Orchestrator at work')
})

test.each([
  ['completed', 'Done', 'now-ok'],
  ['failed', 'Failed', 'now-stuck'],
  ['interrupted', 'Interrupted', 'now-stuck'],
  ['cancelled', 'Stopped', 'now-off'],
] as const)('an answer %s, with nothing else going on, says "%s"', async (status, words, look) => {
  render(bar(convState({ runs: [run('r', status)], agents: [agent('r', status)] })))
  await read()
  expect(said()).toBe(words)
  expect(state()).toHaveClass(look)
})

test('its panel says that this computer is kept awake, only while it is', async () => {
  const hold = { held: false, since: null, running: 1, stopped: [], stopping: 0, awake: true }
  vi.mocked(fetch).mockImplementation(async () => new Response(JSON.stringify(hold)))
  render(bar(convState({ runs: [run('r', 'running')], agents: [agent('r', 'running')] })))
  await userEvent.click(state())
  expect(await screen.findByText('Keeping this computer awake')).toBeVisible()
  hold.awake = false
  await userEvent.click(state())
  await userEvent.click(state())
  await waitFor(() => expect(screen.queryByText('Keeping this computer awake')).toBeNull())
})

test('never Done while agents of the answer work on after it', async () => {
  const { rerender } = render(bar(requestOf(30)))
  expect(said()).toBe('2 agents at work')
  // (a woken answer is the one shown; the Tester was opened by the first)
  rerender(bar(requestOf(90)))
  expect(said()).toBe('Tester at work')
  rerender(bar(requestOf()))
  await read()
  expect(said()).toBe('Done')
})

test('never Done while another chat waits or works: it says which, without the open chat’s numbers; the open chat’s own comes first', async () => {
  const conv = convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed', { input_tokens: 620, output_tokens: 5, cache_read_tokens: 600 })],
  })
  const onOpen = vi.fn()
  const { rerender } = render(bar(conv, { board: boardOf(works('b', 'Tidy up'), waits('d', 'Address book')), onOpen }))
  expect(state()).toHaveAccessibleName('Changes wait for you, in “Address book”')
  await userEvent.click(state())
  expect(screen.getByRole('dialog')).toHaveTextContent('The open chat: Done. Its last answer: 620 in, 5 out')
  expect(screen.getByRole('dialog')).toHaveTextContent(
    'Every step sends the whole chat again: 600 of it came from the cache.',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Go to it' }))
  expect(onOpen).toHaveBeenCalledWith('d')
  rerender(bar(conv, { board: boardOf(works('b', 'Tidy up')) }))
  expect(said()).toBe('Agents at work, in “Tidy up”')
  // The Board's word on the open chat itself is older than the page's: not said twice.
  rerender(bar(conv, { board: boardOf(works(conv.conversation.id, 'This one')) }))
  expect(said()).toBe('Done')
  const own = convState({ runs: [run('r', 'running')], agents: [agent('r', 'running')] })
  rerender(bar(own, { board: boardOf(waits('d', 'Address book')) }))
  expect(said()).toBe('Orchestrator at work')
})

test('where several chats wait, work or are queued, the panel says how many and lists none; one button leads to Chats', async () => {
  const at = (of: ReturnType<typeof chat>, project_id: string | null) => ({ ...of, project_id })
  const onChats = vi.fn()
  const view = { projectId: 'shop', onChats }
  const queued = (id: string, title: string) => chat(id, title, { turn: boardTurn(`run-${id}`, 'queued', null) })
  const { rerender } = render(bar(null, view))
  await read()
  // (the user, 31 December 2026: 154 rows stood under "154 chats wait for you")
  for (const [going, words] of [
    [waits, '154 chats wait for you'],
    [works, '154 chats at work'],
    [queued, '154 chats queued'],
  ] as const) {
    const many = Array.from({ length: 154 }, (_, i) => at(going(`c${i}`, `Chat ${i}`), i % 2 ? 'site' : null))
    rerender(bar(null, { ...view, board: boardOf(...many) }))
    await userEvent.click(state())
    const dialog = screen.getByRole('dialog', { name: 'What is going on' })
    expect(dialog).toHaveFocus()
    expect(within(dialog).getByRole('heading', { name: words })).toBeInTheDocument()
    expect(within(dialog).queryByRole('list')).toBeNull()
    expect(dialog).not.toHaveTextContent(/Chat \d/)
    // Work shows the open project alone: none of them is there.
    expect(dialog).not.toHaveTextContent('on Work')
    expect(within(dialog).queryByRole('button', { name: 'Go to it' })).toBeNull()
    await userEvent.click(within(dialog).getByRole('button', { name: 'See them in Chats' }))
    expect(screen.queryByRole('dialog')).toBeNull()
  }
  expect(onChats).toHaveBeenCalledTimes(3)
  // All in the open project: Work has them too.
  rerender(bar(null, { ...view, board: boardOf(at(waits('b', 'Tidy up'), 'shop'), at(waits('d', 'Two'), 'shop')) }))
  await userEvent.click(state())
  expect(screen.getByRole('dialog')).toHaveTextContent('It asks in the chat, and on Work.')
})

test('a question in another chat’s message is said, and no card of it on Work', async () => {
  const asked = { message_id: 'toldq1', words: 'Formal letters?' }
  const mail = { ...works('b', 'Mail'), project_id: 'shop', asked }
  render(bar(null, { projectId: 'shop', board: boardOf(mail) }))
  await read()
  expect(said()).toBe('Orchestrator asks you, in “Mail”')
  await userEvent.click(state())
  expect(screen.getByRole('button', { name: 'Go to it' })).toBeInTheDocument()
  expect(screen.getByRole('dialog')).not.toHaveTextContent('on Work')
})

test('while the open chat itself waits or works, the panel says how many others wait too, and leads to Chats', async () => {
  const onChats = vi.fn()
  const own = convState({
    runs: [run('r', 'waiting_approval')],
    agents: [agent('r')],
    questions: [question('q', 'r')],
  })
  const others = boardOf(waits('b', 'Tidy up'), works('c', 'Busy'), waits('d', 'Address book'))
  const { rerender } = render(bar(own, { board: others, onChats }))
  expect(said()).toBe('Orchestrator waits for you')
  await userEvent.click(state())
  const dialog = screen.getByRole('dialog', { name: 'What is going on' })
  expect(dialog).toHaveTextContent('2 other chats wait for you')
  expect(dialog).not.toHaveTextContent('Tidy up')
  expect(within(dialog).getByRole('button', { name: 'Go to it' })).toBeInTheDocument()
  await userEvent.click(within(dialog).getByRole('button', { name: 'See them in Chats' }))
  expect(onChats).toHaveBeenCalledOnce()
  expect(screen.queryByRole('dialog')).toBeNull()
  // At work itself, one other waits; one that only works is not counted.
  const busy = convState({ runs: [run('r', 'running')], agents: [agent('r', 'running')] })
  rerender(bar(busy, { board: boardOf(waits('b', 'Tidy up')) }))
  await userEvent.click(state())
  expect(screen.getByRole('dialog')).toHaveTextContent('1 other chat waits for you')
  expect(screen.getByRole('button', { name: 'See it in Chats' })).toBeInTheDocument()
  rerender(bar(busy, { board: boardOf(works('c', 'Busy')) }))
  expect(screen.getByRole('dialog')).not.toHaveTextContent('other chat')
  expect(screen.queryByRole('button', { name: /in Chats$/ })).toBeNull()
})

test('never Done while the server still counts a run nobody here knows of yet', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify({ held: false, since: null, running: 1, stopped: [], stopping: 0 }))),
  )
  render(bar(convState({ runs: [run('r', 'completed')], agents: [agent('r', 'completed')] })))
  await waitFor(() => expect(said()).toBe('At work in another chat'))
  expect(screen.getByRole('button', { name: 'Stop everything' })).toBeInTheDocument()
})

test('a secret’s card waits for you while its agent works on: the strip says so, and keeps its Stop', async () => {
  const card = toolCall('s', 'r', 'ask_secret', 'pending', '{"name":"API_KEY"}', { started_at: '2026-12-22' })
  render(bar(convState({ runs: [run('r', 'running')], agents: [agent('r', 'running')], toolCalls: [card] })))
  await read()
  expect(state()).toHaveClass('now-wait')
  expect(screen.getByRole('button', { name: 'Stop everything' })).toBeInTheDocument()
})

test('the connection lost is said in place of the state, no number beside it; Stop everything stays', async () => {
  const conv = convState({
    runs: [run('r', 'running')],
    agents: [agent('r', 'running', { input_tokens: 620, output_tokens: 5 })],
  })
  const { rerender } = render(bar(conv))
  await screen.findByRole('button', { name: 'Stop everything' })
  rerender(bar(conv, { connection: 'reconnecting' }))
  expect(state()).toHaveAccessibleName('Reconnecting…')
  expect(screen.getByRole('button', { name: 'Stop everything' })).toBeInTheDocument()
  await userEvent.click(state())
  expect(screen.getByRole('dialog')).toHaveTextContent('KOLONİ does not answer. This is what it said last')
  // With no chat read yet too.
  rerender(bar(null, { connection: 'reconnecting' }))
  expect(state()).toHaveAccessibleName('Reconnecting…')
})

test('before what is held and the other chats were read it says so, never Done or Nothing at work; the open chat’s own work is said at once', async () => {
  let answer: (read: Response) => void = () => {}
  vi.stubGlobal(
    'fetch',
    vi.fn(() => new Promise<Response>(done => (answer = done))),
  )
  const over = convState({ runs: [run('r', 'completed')], agents: [agent('r', 'completed')] })
  const { rerender } = render(bar(over))
  expect(said()).toBe('Reading…')
  expect(state()).toHaveClass('now-off')
  rerender(bar(convState({ runs: [run('r', 'running')], agents: [agent('r', 'running')] })))
  expect(said()).toBe('Orchestrator at work')
  rerender(bar(over, { board: null }))
  answer(new Response(JSON.stringify({ held: false, since: null, running: 0, stopped: [], stopping: 0 })))
  await waitFor(() => expect(said()).toBe('Reading…')) // (the other chats are not read yet)
  rerender(bar(over))
  await waitFor(() => expect(said()).toBe('Done'))
})

test('two reads in a row with no answer: what is said of the other chats is what was read last, and says so', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  try {
    const asked = vi.fn(async () => new Response(JSON.stringify({ held: false, running: 0, stopped: [], stopping: 0 })))
    vi.stubGlobal('fetch', asked)
    const board = boardOf(works('b', 'Tidy up'), works('d', 'Address book'))
    const { rerender } = render(bar(null, { board }))
    await read()
    expect(said()).toBe('2 chats at work')
    asked.mockRejectedValue(new TypeError('Failed to fetch'))
    await act(() => vi.advanceTimersByTimeAsync(60_000))
    expect(said()).toBe('2 chats at work')
    await act(() => vi.advanceTimersByTimeAsync(60_000))
    expect(said()).toBe('Reconnecting…')
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(state())
    expect(screen.getByRole('dialog')).toHaveTextContent(/2 chats at work.*This is what it said last/)
    // The open chat's own work is not read there: said as it is.
    const own = convState({ runs: [run('r', 'running')], agents: [agent('r', 'running')] })
    rerender(bar(own, { board, boardFailed: true }))
    expect(said()).toBe('Orchestrator at work')
    asked.mockImplementation(
      async () => new Response(JSON.stringify({ held: false, running: 0, stopped: [], stopping: 0 })),
    )
    rerender(bar(null, { board }))
    await waitFor(() => expect(said()).toBe('2 chats at work'))
  } finally {
    vi.useRealTimers()
  }
})

test('one chat whose answer is queued is said to be queued, nobody at work in it', async () => {
  const queued = (id: string, title: string) => chat(id, title, { turn: boardTurn(`run-${id}`, 'queued', null) })
  const { rerender } = render(bar(null, { board: boardOf(queued('b', 'Tidy up')) }))
  expect(said()).toBe('Queued, in “Tidy up”')
  rerender(bar(null, { board: boardOf(queued('b', 'Tidy up'), works('d', 'Address book')) }))
  expect(said()).toBe('Agents at work, in “Address book”')
  await read()
})

test('held is said in the panel whatever else is; on another page the panel begins with the open chat', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify({ held: true, since: null, running: 0, stopped: [], stopping: 0 }))),
  )
  const own = convState({ runs: [run('r', 'running')], agents: [agent('r', 'running')] })
  render(bar(own, { place: 'shop · Say hello' }))
  expect(await screen.findByRole('button', { name: 'Held · Resume' })).toHaveTextContent('Resume')
  expect(said()).toBe('Orchestrator at work')
  await userEvent.click(state())
  expect(screen.getByRole('dialog', { name: 'What is going on' })).toHaveTextContent(
    /^The open chat: shop · Say hello.*Held\. What starts by itself is held/,
  )
})

// Slice 77a: how full the Lead's context is, as its window says it.
describe('the header says how full the lead’s context is', () => {
  test('of its window, where that is known', () => {
    const conv = convState({
      runs: [run('r', 'completed')],
      agents: [agent('r', 'completed', { input_tokens: 620, context_window: 1000 })],
    })
    render(bar(conv))
    expect(screen.getByText('context 62%')).toBeInTheDocument()
  })

  test('its tokens where the window is not known; none for a CLI or with nothing measured, the button there all the same', () => {
    const conv = convState({
      runs: [run('r', 'completed')],
      agents: [agent('r', 'completed', { input_tokens: 12345 })],
    })
    const { unmount } = render(bar(conv))
    expect(screen.getByText('context 12,345 tokens')).toBeInTheDocument()
    unmount()
    const cli = convState({
      runs: [run('r', 'completed')],
      agents: [agent('r', 'completed', { input_tokens: 12345, provider_mode: 'reads' })],
    })
    const { unmount: gone } = render(bar(cli))
    expect(state()).toBeInTheDocument()
    expect(screen.queryByText(/12,345/)).toBeNull() // (its count is not what it holds)
    gone()
    const none = convState({ runs: [run('r', 'completed')], agents: [agent('r', 'completed')] })
    const { unmount: away } = render(bar(none))
    expect(state()).toBeInTheDocument()
    away()
    // A lead that never started: nothing to open.
    const proposed = convState({ runs: [run('r', 'running')], agents: [agent('r', 'proposed', { started_at: null })] })
    expect(render(bar(proposed)).container.textContent).not.toMatch(/context/)
  })
})

test('a native CLI’s context is what it says itself, live and after: never its turn’s tokens in, which add up its calls', async () => {
  const lead = agent('r', 'completed', {
    provider_mode: 'native',
    compacts_itself: true,
    input_tokens: 350000,
    output_tokens: 54,
    context_window: 100000,
    cli_context_used: 13600,
    cli_context_window: 272000,
  })
  const conv = convState({ runs: [run('r', 'completed')], agents: [lead] })
  const { rerender } = render(bar(conv))
  expect(screen.getByRole('button', { name: /350,000 in, 54 out/ })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /, context 5%$/ }))
  const panel = screen.getByRole('dialog', { name: 'What is going on' })
  expect(within(panel).getByRole('listitem')).toHaveTextContent('5%13,600 / 272,000')
  const live = { [lead.id]: { context: { used: 27200, window: 272000 }, plan: null } }
  rerender(bar({ ...conv, live }))
  expect(screen.getByRole('button', { name: /, context 10%$/ })).toBeInTheDocument()
  // It said none: a dash in the panel, not 350% of the window KOLONİ holds its session to.
  const silent = { ...lead, cli_context_used: null, cli_context_window: null }
  rerender(bar({ ...conv, agents: [silent] }))
  expect(state()).toBeInTheDocument()
  expect(within(panel).getByRole('listitem')).toHaveTextContent('–– / 100,000')
})

// A CLI lead KOLONİ compacts (it starts each turn anew), and one that goes on in its session (compacts itself).
test('a CLI lead has a note and no Compact now: KOLONİ summarises it, or “compacts itself” where its session goes on', async () => {
  const lead = (compacts_itself: boolean) =>
    convState({
      runs: [run('r', 'completed')],
      agents: [agent('r', 'completed', { provider_mode: 'native', provider_name: 'agy', compacts_itself })],
    })
  const { unmount } = render(bar(lead(false)))
  await userEvent.click(state())
  const anew = screen.getByRole('dialog', { name: 'What is going on' })
  expect(within(anew).getByText('KOLONİ summarises a very long chat where its window is known')).toBeInTheDocument()
  expect(within(anew).queryByRole('button', { name: 'Compact now' })).toBeNull()
  expect(within(anew).queryByText('compacts itself')).toBeNull()
  unmount()
  render(bar(lead(true)))
  await userEvent.click(state())
  const resumes = screen.getByRole('dialog', { name: 'What is going on' })
  expect(within(resumes).getByText('compacts itself')).toBeInTheDocument()
  expect(within(resumes).queryByRole('button', { name: 'Compact now' })).toBeNull()
})

test('a CLI lead at work has neither: whether its session is kept cannot be told then', async () => {
  const conv = convState({
    runs: [run('r', 'running')],
    agents: [agent('r', 'running', { provider_mode: 'native' })],
  })
  render(bar(conv))
  await userEvent.click(state())
  const panel = screen.getByRole('dialog', { name: 'What is going on' })
  expect(within(panel).getByRole('listitem')).toHaveTextContent('Orchestrator')
  expect(within(panel).queryByText(/KOLONİ summarises|compacts itself/)).toBeNull()
  expect(within(panel).queryByRole('button', { name: 'Compact now' })).toBeNull()
})

test('a CLI lead run step by step says each step is sent a trimmed history, not that it compacts itself', async () => {
  const conv = convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed', { provider_mode: 'step', compacts_itself: true })],
  })
  render(bar(conv))
  await userEvent.click(state())
  const panel = screen.getByRole('dialog', { name: 'What is going on' })
  expect(within(panel).getByText('each step is sent a trimmed history; not compacted')).toBeInTheDocument()
  expect(within(panel).queryByText('compacts itself')).toBeNull()
  expect(within(panel).queryByRole('button', { name: 'Compact now' })).toBeNull()
})

// K-baglam-paneli: the lead's context opens each agent's of the turn.
describe('the context in the top bar opens each agent’s', () => {
  const team = (leadStatus: ReturnType<typeof agent>['status'] = 'completed') =>
    convState({
      runs: [run('r', leadStatus === 'completed' ? 'completed' : 'running')],
      agents: [
        agent('r', leadStatus, { input_tokens: 620, context_window: 1000 }),
        agent('r', 'completed', { id: 's1', name: 'Coder', role_name: 'Coder', depth: 1, input_tokens: 4000 }),
        agent('r', 'completed', {
          id: 's2',
          name: 'Claude',
          role_name: 'Reviewer',
          depth: 1,
          provider_mode: 'native',
          compacts_itself: true,
          input_tokens: 9000,
        }),
        // Never started: not listed.
        agent('r', 'proposed', { id: 's3', name: 'Tester', role_name: 'Tester', depth: 1, started_at: null }),
      ],
    })
  const open = async () => userEvent.click(screen.getByRole('button', { name: /, context 62%$/ }))
  const row = (name: string) => screen.getByText(name).closest('li') as HTMLElement

  test('each agent with its % and in / window, unknown as “–”; a CLI compacts itself; Compact now only on a finished Orchestrator on an API model', async () => {
    const asked = vi.fn(
      async () => new Response(JSON.stringify(agent('r', 'completed', { summarised: 2 })), { status: 200 }),
    )
    vi.stubGlobal('fetch', asked)
    render(bar(team()))
    await open()
    const panel = screen.getByRole('dialog', { name: 'What is going on' })
    expect(panel).toHaveFocus()
    expect(row('Orchestrator')).toHaveTextContent('62%620 / 1,000')
    expect(within(panel).queryByText('Lead')).toBeNull()
    expect(within(row('Orchestrator')).getByRole('button', { name: 'Compact now' })).toBeInTheDocument()
    // The window not known: no % made up.
    expect(row('Coder')).toHaveTextContent('–4,000 / –')
    expect(row('Claude')).toHaveTextContent('–– / –')
    expect(within(row('Claude')).getByText('compacts itself')).toBeInTheDocument()
    expect(within(panel).getAllByRole('listitem')).toHaveLength(3)
    expect(within(panel).getAllByRole('button', { name: 'Compact now' })).toHaveLength(1)
    await userEvent.click(within(row('Orchestrator')).getByRole('button', { name: 'Compact now' }))
    expect(asked).toHaveBeenCalledWith('/api/agents/r/compact', expect.objectContaining({ method: 'POST' }))
    expect(await within(panel).findByText('Compacted: 2 messages more summarised.')).toHaveAttribute('role', 'status')
  })

  test('while the lead is at work Compact now says why, and does nothing', async () => {
    const asked = vi.fn()
    vi.stubGlobal('fetch', asked)
    render(bar(team('running')))
    await open()
    const button = within(row('Orchestrator')).getByRole('button', { name: 'Compact now' })
    expect(button).toHaveAttribute('aria-disabled', 'true')
    expect(button).toHaveAccessibleDescription(/It is at work: it is compacted at its next step/)
    await userEvent.click(button)
    expect(within(row('Orchestrator')).getByRole('status')).toHaveTextContent(/Compact it once its work is over/)
    // (Compact's own request only: files share their modules, `isolate: false` - on CI another file's timer fetched
    // here once, a DELETE of /api/attachments/long.)
    expect(asked.mock.calls.filter(([url]) => String(url).endsWith('/compact'))).toEqual([])
  })

  test('Esc and a click outside close it, the focus back on its button', async () => {
    render(
      <>
        <button type="button">elsewhere</button>
        {bar(team())}
      </>,
    )
    const trigger = screen.getByRole('button', { name: /, context 62%$/ })
    await open()
    expect(trigger).toHaveAttribute('aria-expanded', 'true')
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
    await open()
    await userEvent.click(document.body)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
  })
})
