import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { readFileSync } from 'node:fs'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Provider, Role } from '../api/types'
import { useSettings } from '../state/settings'
import { resetStoreForTests, useApp } from '../state/store'
import {
  agent,
  appSettings,
  assistantMessage,
  convState,
  question,
  run,
  toolCall,
  topic,
  userMessage,
} from '../test-fixtures'
import { ChatPanel } from './ChatPanel'

/** Two topics of the user's - the newer is "docs" - and a trigger's. */
const state = convState({
  topics: [
    topic('ta', 'Fix the greeting'),
    topic('tn', 'Look the project over', { trigger_id: 'tr' }),
    topic('tb', 'Write the docs'),
  ],
  runs: [
    run('a1', 'completed', { topic_id: 'ta' }),
    run('n1', 'completed', { topic_id: 'tn', unattended: true, trigger_id: 'tr', trigger_name: 'Nightly look' }),
    run('b1', 'completed', { topic_id: 'tb' }),
  ],
  messages: [
    userMessage('a1', 'Fix the greeting'),
    { ...userMessage('n1', 'Look the project over'), id: 't-n1', role: 'trigger' },
    userMessage('b1', 'Write the docs'),
  ],
  agents: [agent('a1', 'completed'), agent('n1', 'completed'), agent('b1', 'completed')],
})

/** The server's record of a chat with nothing in it. */
const snapshotOf = ({ conversation }: typeof state) => ({
  conversation,
  messages: [],
  runs: [],
  tool_calls: [],
  file_changes: [],
  commands: [],
  agents: [],
  channel_messages: [],
  questions: [],
  discussions: [],
  discussion_posts: [],
  board_posts: [],
  merges: [],
  last_event_id: 1,
})

let sent: unknown[] = []

beforeEach(() => {
  localStorage.clear()
  resetStoreForTests()
  sent = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === 'POST' && url.endsWith('/messages')) {
        // (each carries the level the box showed - the chat's, Full auto; what it carries is firstChat.test.tsx's - and
        // what of it was pasted: here, all typed)
        const { shown_level, pasted, ...body } = JSON.parse(String(init.body)) as Record<string, unknown>
        expect(shown_level).toBe('full_auto')
        expect(pasted).toEqual([])
        sent.push(body)
      }
      return new Response(init?.method === 'POST' ? '{}' : '[]', { status: 200 })
    }),
  )
})
afterEach(() => vi.unstubAllGlobals())

// (No "Continuing" line: "New topic" beside the model says in its tooltip where the message goes.)
const toggle = () => screen.getByRole('button', { name: 'New topic' })
const goesOn = (title: string) =>
  expect(toggle()).toHaveAttribute('title', expect.stringContaining(`goes on with ${title}:`))
const startsOne = () => expect(screen.queryByRole('button', { name: 'New topic' })).not.toBeInTheDocument()
const write = (text: string) => userEvent.type(screen.getByLabelText('Message'), `${text}{Enter}`)

test('a message goes to the topic the line names, by its id: the one the user was last in', async () => {
  useApp.setState({ conv: state, projectId: 'p' })
  render(<ChatPanel />)
  goesOn('Write the docs')
  await write('with examples')
  expect(sent).toEqual([{ content: 'with examples', topic_id: 'tb' }])
})

test('with a turn of an earlier topic picked, the line names that topic and the message goes there', async () => {
  useApp.setState({ conv: state, projectId: 'p', turnId: 'a1' })
  render(<ChatPanel />)
  goesOn('Fix the greeting')
  await write('now in Turkish')
  expect(sent).toEqual([{ content: 'now in Turkish', topic_id: 'ta' }])
})

test('with a trigger’s turn on screen the message still goes on with the user’s own topic, and the line says so', async () => {
  useApp.setState({ conv: state, projectId: 'p', turnId: 'n1' })
  render(<ChatPanel />)
  goesOn('Write the docs')
  expect(screen.getByRole('button', { name: 'Write into Nightly look instead' })).toBeInTheDocument()
  await write('with examples')
  expect(sent).toEqual([{ content: 'with examples', topic_id: 'tb' }])
})

test('Ask another model follows the topic the box writes to, even after a trigger answers last', async () => {
  const conv = {
    ...state,
    runs: state.runs.slice(0, 2),
    messages: [
      state.messages[0],
      assistantMessage('reply', 'a1', 'Hello'),
      state.messages[1],
      assistantMessage('night', 'n1', 'All clear'),
    ],
  }
  useApp.setState({ conv, projectId: 'p', turnId: 'n1' })
  render(<ChatPanel />)
  const ask = () => screen.getByRole('button', { name: 'Ask another model' }).closest('article')
  expect(ask()).toHaveAttribute('data-run', 'a1')
  await userEvent.click(toggle())
  expect(screen.queryByRole('button', { name: 'Ask another model' })).toBeNull()
  await userEvent.click(toggle())
  await userEvent.click(screen.getByRole('button', { name: 'Write into Nightly look instead' }))
  expect(ask()).toHaveAttribute('data-run', 'n1')
})

test('only after "Write into … instead" does the message go into the trigger’s topic; the choice is over once it is sent', async () => {
  useApp.setState({ conv: state, projectId: 'p', turnId: 'n1' })
  render(<ChatPanel />)
  await userEvent.click(screen.getByRole('button', { name: 'Write into Nightly look instead' }))
  goesOn('Nightly look, a trigger’s topic')
  expect(screen.queryByRole('button', { name: /^Write into/ })).not.toBeInTheDocument()
  // there is a way back, by the name of the topic it goes back to
  await userEvent.click(screen.getByRole('button', { name: 'Continue Write the docs instead' }))
  goesOn('Write the docs')
  await userEvent.click(screen.getByRole('button', { name: 'Write into Nightly look instead' }))
  await write('what did you find?')
  expect(sent).toEqual([{ content: 'what did you find?', topic_id: 'tn' }])
  // sent: the next one goes on with the user's own topic again
  await waitFor(() => goesOn('Write the docs'))
  await write('and now the docs')
  expect(sent[1]).toEqual({ content: 'and now the docs', topic_id: 'tb' })
})

test('the choice to write into a trigger’s topic is over when another turn is selected', async () => {
  useApp.setState({ conv: state, projectId: 'p', turnId: 'n1' })
  render(<ChatPanel />)
  await userEvent.click(screen.getByRole('button', { name: 'Write into Nightly look instead' }))
  goesOn('Nightly look, a trigger’s topic')
  act(() => useApp.getState().showTurn('a1'))
  goesOn('Fix the greeting')
  // back on the trigger's turn it has to be chosen again
  act(() => useApp.getState().showTurn('n1'))
  goesOn('Write the docs')
  await write('more')
  expect(sent).toEqual([{ content: 'more', topic_id: 'tb' }])
})

test('with only a trigger’s turns the message starts the user’s first topic, unless they choose the trigger’s', async () => {
  const only = convState({
    topics: state.topics.slice(1, 2),
    runs: state.runs.slice(1, 2),
    messages: state.messages.slice(1, 2),
    agents: state.agents.slice(1, 2),
  })
  // (nothing picked: the trigger's turn is the one on screen, the conversation having no other)
  useApp.setState({ conv: only, projectId: 'p' })
  render(<ChatPanel />)
  startsOne()
  await write('hello')
  expect(sent).toEqual([{ content: 'hello', new_topic: true }])
  await userEvent.click(screen.getByRole('button', { name: 'Write into Nightly look instead' }))
  goesOn('Nightly look, a trigger’s topic')
  // the way back is a new topic: there is none of the user's to name
  await userEvent.click(screen.getByRole('button', { name: 'Start a new topic instead' }))
  startsOne()
  await userEvent.click(screen.getByRole('button', { name: 'Write into Nightly look instead' }))
  await write('what did you find?')
  expect(sent[1]).toEqual({ content: 'what did you find?', topic_id: 'tn' })
})

test('"New topic" sends the message as a new topic, whatever turn is picked', async () => {
  useApp.setState({ conv: state, projectId: 'p', turnId: 'a1' })
  render(<ChatPanel />)
  await userEvent.click(screen.getByRole('button', { name: 'New topic' }))
  await write('something else')
  expect(sent).toEqual([{ content: 'something else', new_topic: true }])
})

test('in a conversation with no turn yet nothing is said about topics, and the message is sent plainly', async () => {
  useApp.setState({ conv: convState(), projectId: 'p' })
  render(<ChatPanel />)
  expect(screen.queryByRole('group', { name: 'Topic to go on with' })).not.toBeInTheDocument()
  await write('hello')
  expect(sent).toEqual([{ content: 'hello' }])
})

test.each(['lands', 'fails'])(
  'K67: while a chosen chat loads the message box is already its own, and nothing goes to the one before (the read %s)',
  async how => {
    let answer: (read: Response) => void = () => {}
    const usual = vi.mocked(fetch).getMockImplementation()!
    vi.mocked(fetch).mockImplementation((url, init) =>
      String(url).includes('/conversations/other?')
        ? new Promise<Response>(resolve => (answer = resolve))
        : String(url).includes('/board') // (a chat that opens reads the Board: none here)
          ? Promise.resolve(new Response('{}', { status: 500 }))
          : usual(url, init),
    )
    vi.stubGlobal(
      'EventSource',
      class {
        addEventListener() {}
        close() {}
      },
    )
    const was = state.conversation.id
    useApp.setState({ conv: state, projectId: 'p', drafts: { [was]: 'for the first', other: 'for the other' } })
    render(<ChatPanel />)
    const box = () => screen.getByLabelText('Message')
    expect(box()).toHaveValue('for the first')
    box().focus()
    let opened = Promise.resolve()
    act(
      () =>
        void (opened = useApp
          .getState()
          .openConversation('other')
          .catch(() => {})),
    )
    expect(box()).toHaveValue('for the other')
    expect(box()).toHaveFocus()
    expect(screen.getByText('Opening the chat…')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
    expect(document.querySelector('.composer-bar')).toHaveAttribute('inert')
    await userEvent.type(box(), ' too{Enter}')
    expect(sent).toEqual([])
    expect(useApp.getState().drafts).toEqual({ [was]: 'for the first', other: 'for the other too' })
    const read = { ...snapshotOf(state), conversation: { ...state.conversation, id: 'other' } }
    await act(async () => {
      answer(new Response(how === 'lands' ? JSON.stringify(read) : '{}', { status: how === 'lands' ? 200 : 500 }))
      await opened
    })
    expect(screen.queryByText('Opening the chat…')).toBeNull()
    expect(box()).toHaveValue(how === 'lands' ? 'for the other too' : 'for the first')
    await userEvent.type(box(), '{Enter}')
    const to = vi
      .mocked(fetch)
      .mock.calls.map(([url]) => String(url))
      .filter(url => url.endsWith('/messages'))
    expect(to).toEqual([`/api/conversations/${how === 'lands' ? 'other' : was}/messages`])
  },
)

test('a draft not sent is there again when the chat is hidden and shown, and after the page changes (slice 36)', async () => {
  useApp.setState({ conv: state, projectId: 'p' })
  const { unmount } = render(<ChatPanel />)
  await userEvent.type(screen.getByLabelText('Message'), 'not yet')
  await userEvent.click(screen.getByRole('button', { name: 'Hide chat' }))
  // (closed, the chat is a small box: the draft is in its one line)
  expect(screen.queryByRole('tab', { name: 'Chat' })).not.toBeInTheDocument()
  expect(screen.getByLabelText('Message')).toHaveValue('not yet')
  await userEvent.click(screen.getByRole('button', { name: /^Chat/ }))
  expect(screen.getByLabelText('Message')).toHaveValue('not yet')
  unmount() // another page in the app takes the chat's place
  render(<ChatPanel />)
  expect(screen.getByLabelText('Message')).toHaveValue('not yet')
  await userEvent.type(screen.getByLabelText('Message'), ' now{Enter}')
  await waitFor(() => expect(screen.getByLabelText('Message')).toHaveValue(''))
  expect(sent).toEqual([{ content: 'not yet now', topic_id: 'tb' }])
})

// --- the box that floats over the canvas (slice 38b) ---------------------------------------

const closed = () => localStorage.setItem('koloni-chat-open', '0')
const opener = () => screen.getByRole('button', { name: /^Chat/ })

test('closed, the chat is a small box: a line of the latest, and a one-line message box under it', () => {
  closed()
  useApp.setState({ conv: state, projectId: 'p' })
  render(<ChatPanel />)
  expect(opener()).toHaveTextContent(/^Chat · Write the docs$/)
  expect(opener()).toHaveAttribute('aria-expanded', 'false')
  expect(screen.getByLabelText('Message')).toBeVisible()
  expect(screen.getByLabelText('Message')).toHaveAttribute('rows', '1')
  // the rest of the chat is not there to be reached: its tabs, the model, Send
  expect(screen.queryByRole('tab', { name: 'Chat' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Send' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Permission level:/ })).not.toBeInTheDocument()
})

test('closed, what is typed in the small box and sent with Enter goes as from the open chat - to the same topic - and the chat stays closed', async () => {
  closed()
  useApp.setState({ conv: state, projectId: 'p' })
  render(<ChatPanel />)
  await userEvent.type(screen.getByLabelText('Message'), 'with examples{Enter}')
  expect(sent).toEqual([{ content: 'with examples', topic_id: 'tb' }])
  await waitFor(() => expect(screen.getByLabelText('Message')).toHaveValue(''))
  expect(opener()).toHaveAttribute('aria-expanded', 'false')
  expect(localStorage.getItem('koloni-chat-open')).toBe('0')
  // one line: Shift+Enter makes no new line, and sends nothing
  await userEvent.type(screen.getByLabelText('Message'), 'one{Shift>}{Enter}{/Shift}')
  expect(screen.getByLabelText('Message')).toHaveValue('one')
  expect(sent).toHaveLength(1)
})

test('closed, the small box says where a message goes when that is not the usual: a new topic, a trigger’s topic', async () => {
  useApp.setState({ conv: state, projectId: 'p', turnId: 'n1' })
  render(<ChatPanel />)
  await userEvent.click(screen.getByRole('button', { name: 'Write into Nightly look instead' }))
  await userEvent.click(screen.getByRole('button', { name: 'Hide chat' }))
  expect(screen.getByRole('region', { name: 'Chat' })).toHaveTextContent('Goes to Nightly look, a trigger’s topic')
  await userEvent.click(opener())
  await userEvent.click(screen.getByRole('button', { name: 'Continue Write the docs instead' }))
  await userEvent.click(screen.getByRole('button', { name: 'New topic' }))
  await userEvent.click(screen.getByRole('button', { name: 'Hide chat' }))
  expect(screen.getByRole('region', { name: 'Chat' })).toHaveTextContent('Goes to a new topic')
})

test('closed, the small box says nothing of where a message goes while it goes on as usual', () => {
  closed()
  useApp.setState({ conv: state, projectId: 'p' })
  render(<ChatPanel />)
  expect(screen.getByRole('region', { name: 'Chat' })).not.toHaveTextContent('Goes to')
})

test('a click on the line (its ▴) opens the chat itself, with what was typed in the small box', async () => {
  closed()
  useApp.setState({ conv: state, projectId: 'p' })
  render(<ChatPanel />)
  await userEvent.type(screen.getByLabelText('Message'), 'half a thought')
  await userEvent.click(opener())
  expect(screen.getByRole('tab', { name: 'Chat' })).toHaveAttribute('aria-selected', 'true')
  // B-142: its content is the tab's panel, named by it.
  expect(screen.getByRole('tabpanel', { name: 'Chat' })).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'Chat' })).toHaveAttribute('aria-controls', 'chat-tabpanel')
  expect(screen.getByLabelText('Message')).toHaveValue('half a thought')
  expect(screen.getByLabelText('Message')).toHaveFocus()
  expect(screen.getByRole('button', { name: 'Send' })).toBeVisible()
})

test('while a turn is at work the line says who works', () => {
  closed()
  const working = convState({
    runs: [run('r', 'running')],
    messages: [userMessage('r', 'Fix it')],
    agents: [agent('r', 'running')],
  })
  useApp.setState({ conv: working, projectId: 'p' })
  render(<ChatPanel />)
  expect(opener()).toHaveTextContent(/^Chat · Orchestrator is working$/)
})

test('closed, the line says in honey how many cards wait for you', () => {
  closed()
  const asking = convState({
    runs: [run('r', 'waiting_approval')],
    messages: [userMessage('r', 'Fix it')],
    agents: [agent('r', 'waiting')],
    questions: [question('q', 'r'), question('q2', 'r')],
  })
  useApp.setState({ conv: asking, projectId: 'p' })
  const { unmount } = render(<ChatPanel />)
  const waits = screen.getByText('2 wait for you')
  expect(opener()).toContainElement(waits)
  expect(waits).toHaveClass('chat-waits')
  unmount()
  useApp.setState({ conv: { ...asking, questions: asking.questions.slice(1) } })
  render(<ChatPanel />)
  expect(opener()).toHaveTextContent('1 waits for you')
})

test('a click opens it upward with the focus in the message box; Esc or its ▾ closes it, and the focus goes back to the line', async () => {
  closed()
  useApp.setState({ conv: state, projectId: 'p' })
  render(<ChatPanel />)
  await userEvent.click(opener())
  expect(screen.getByLabelText('Message')).toHaveFocus()
  expect(localStorage.getItem('koloni-chat-open')).toBe('1')
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('tab', { name: 'Chat' })).not.toBeInTheDocument()
  expect(opener()).toHaveFocus()
  expect(localStorage.getItem('koloni-chat-open')).toBe('0')
  await userEvent.keyboard('{Enter}')
  await userEvent.click(screen.getByRole('button', { name: 'Hide chat' }))
  expect(opener()).toHaveFocus()
})

// --- the open chat is a column at the stage's left edge (0.1.4) -----------------------------------

const chatBox = () => screen.getByRole('region', { name: 'Chat' })
const widthEdge = () => screen.getByRole('separator', { name: 'Chat width' })
/** The width the column is drawn at: what ChatPanel writes on the stage (base.css clamps it). */
const drawnAt = () => chatBox().parentElement!.style.getPropertyValue('--chat-open-w')

/** What jsdom does not lay out: a stage 1400 by 800 at the page's left, and the chat in it. */
function laidOut() {
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
    const [x, y, width, height] = this.matches('.chat') ? [0, 0, 420, 800] : [0, 0, 1400, 800]
    return { x, y, width, height, left: x, top: y, right: x + width, bottom: y + height, toJSON: () => ({}) } as DOMRect
  })
}
afterEach(() => vi.restoreAllMocks())

test('the open chat is as tall as the stage and starts at its left edge; closed, it is the one-line box in the corner as before', async () => {
  const style = document.createElement('style')
  style.textContent = readFileSync('src/theme/base.css', 'utf8') // (run from frontend/)
  document.head.append(style)
  try {
    useApp.setState({ conv: state, projectId: 'p' })
    render(<ChatPanel />)
    const open = getComputedStyle(chatBox())
    expect([open.top, open.left, open.bottom]).toEqual(['0px', '0px', '0px'])
    chatBox().parentElement!.style.setProperty('--timeline-h', '40px') // (a timeline under the stage)
    expect(getComputedStyle(chatBox()).bottom).toBe('40px')
    // Nothing moves it: no grip, no handle.
    expect(chatBox().querySelector('.move-grip')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Move chat' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Hide chat' }))
    const closed = getComputedStyle(chatBox())
    expect([closed.top, closed.left]).toEqual(['auto', '14px'])
    expect(screen.queryByRole('separator', { name: 'Chat width' })).not.toBeInTheDocument()
  } finally {
    style.remove()
  }
})

test('its right edge widens it, by pointer and by the arrow keys, between 340 and 760 px, and the width is kept', async () => {
  laidOut()
  useApp.setState({ conv: state, projectId: 'p' })
  const { unmount } = render(<ChatPanel />)
  const edge = widthEdge()
  expect(edge).toHaveAttribute('aria-orientation', 'vertical')
  expect(edge).toHaveAttribute('aria-valuenow', '420')
  expect(edge).toHaveAttribute('aria-valuemin', '340')
  // (a stage 1400 wide: 60% of it is more than 760)
  expect(edge).toHaveAttribute('aria-valuemax', '760')
  expect(drawnAt()).toBe('420px')
  edge.focus()
  await userEvent.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}')
  expect(edge).toHaveAttribute('aria-valuenow', '480')
  expect(drawnAt()).toBe('480px')
  expect(localStorage.getItem('koloni-chat-width')).toBe('480')
  await userEvent.keyboard('{ArrowRight}'.repeat(20))
  expect(edge).toHaveAttribute('aria-valuenow', '760')
  await userEvent.keyboard('{ArrowLeft}'.repeat(30))
  expect(edge).toHaveAttribute('aria-valuenow', '340')
  // Dragged: as wide as from the stage's left edge to the pointer; let go, the pointer moving on changes nothing.
  fireEvent.pointerDown(edge, { pointerId: 1, button: 0, clientX: 340 })
  fireEvent.pointerMove(edge, { pointerId: 1, clientX: 512 })
  fireEvent.pointerUp(edge, { pointerId: 1, clientX: 512 })
  fireEvent.pointerMove(edge, { pointerId: 1, clientX: 900 })
  expect(edge).toHaveAttribute('aria-valuenow', '512')
  expect(drawnAt()).toBe('512px')
  expect(localStorage.getItem('koloni-chat-width')).toBe('512')
  // (a drag the browser calls off ends there too)
  fireEvent.pointerDown(edge, { pointerId: 2, button: 0, clientX: 512 })
  fireEvent.lostPointerCapture(edge, { pointerId: 2 })
  fireEvent.pointerMove(edge, { pointerId: 2, clientX: 700 })
  expect(edge).toHaveAttribute('aria-valuenow', '512')
  unmount()
  render(<ChatPanel />)
  expect(widthEdge()).toHaveAttribute('aria-valuenow', '512')
})

test('its edge is reached with Tab, the open chat’s first stop; Esc on it still hides the chat', async () => {
  useApp.setState({ conv: state, projectId: 'p' })
  render(<ChatPanel />)
  await userEvent.tab()
  expect(widthEdge()).toHaveFocus()
  await userEvent.keyboard('{ArrowRight}')
  expect(widthEdge()).toHaveAttribute('aria-valuenow', '440')
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('separator', { name: 'Chat width' })).not.toBeInTheDocument()
  expect(opener()).toHaveFocus()
})

test('on a narrow stage it is at most 60% of it, and never under 340 px', async () => {
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
    const width = this.matches('.chat') ? 420 : 700
    return { x: 0, y: 0, width, height: 800, left: 0, top: 0, right: width, bottom: 800, toJSON: () => ({}) } as DOMRect
  })
  useApp.setState({ conv: state, projectId: 'p' })
  render(<ChatPanel />)
  expect(widthEdge()).toHaveAttribute('aria-valuemax', '420')
  widthEdge().focus()
  await userEvent.keyboard('{ArrowRight}{ArrowRight}')
  expect(widthEdge()).toHaveAttribute('aria-valuenow', '420')
})

test('a width kept from a wider stage, drawn in full once the stage has grown, is stepped from what is drawn', async () => {
  localStorage.setItem('koloni-chat-width', '600')
  let stage = 700
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
    const width = this.matches('.chat') ? 420 : stage
    return { x: 0, y: 0, width, height: 800, left: 0, top: 0, right: width, bottom: 800, toJSON: () => ({}) } as DOMRect
  })
  useApp.setState({ conv: state, projectId: 'p' })
  render(<ChatPanel />)
  expect(widthEdge()).toHaveAttribute('aria-valuenow', '420')
  // The window made bigger: the stage's CSS draws the kept 600 px, and an arrow widens it from there - not from 420.
  stage = 1400
  widthEdge().focus()
  await userEvent.keyboard('{ArrowRight}')
  expect(widthEdge()).toHaveAttribute('aria-valuenow', '620')
})

test('with the browser’s storage closed the chat is open at its default width, and still changes', async () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new Error('closed')
  })
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new Error('closed')
  })
  try {
    useApp.setState({ conv: state, projectId: 'p' })
    render(<ChatPanel />)
    expect(widthEdge()).toHaveAttribute('aria-valuenow', '420')
    widthEdge().focus()
    await userEvent.keyboard('{ArrowLeft}')
    expect(widthEdge()).toHaveAttribute('aria-valuenow', '400')
    expect(drawnAt()).toBe('400px')
  } finally {
    vi.restoreAllMocks()
  }
})

test('under the message box: the model, the level and Send; no More (Voice is The app’s, in Settings; rooms are gone, 0.1.10)', async () => {
  const local = {
    id: 'p1',
    name: 'Local',
    kind: 'openai_compat',
    base_url: 'http://x/v1',
    default_model: 'm',
    mode: null,
  } as Provider
  const lead = {
    id: 'Lead',
    name: 'Lead',
    description: '',
    instructions: '',
    tools: [],
    builtin: true,
    provider_id: null,
    model_id: null,
    mcp: [],
    created_at: 't',
    updated_at: 't',
  } as unknown as Role
  useApp.setState({ conv: state, projectId: 'p', providers: [local], roles: [lead] })
  render(<ChatPanel />)
  expect(screen.getByRole('button', { name: 'Model: Local · m' })).toBeVisible()
  expect(screen.getByRole('button', { name: 'Permission level: Full auto' })).toBeVisible()
  expect(screen.getByRole('button', { name: 'Send' })).toBeInTheDocument()
  // (No More since 0.2.3: Best way is in the `/` menu.)
  for (const name of ['More', 'Candidates', 'Evolve', 'Sub-agents'])
    expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
  // A chat with a folder has no settings of its own under the box (0.1.11): its rules are on the Project page.
  expect(screen.queryByRole('button', { name: 'This chat’s settings' })).toBeNull()
  expect(screen.queryByRole('button', { name: /^Runs without asking/ })).toBeNull()
})

test('/best is off with why in a plain chat or for an Orchestrator with no spawn_agent', async () => {
  const lead = (tools: string[]) => ({ id: 'Lead', name: 'Lead', tools }) as unknown as Role
  const plainChat = { ...state, conversation: { ...state.conversation, project_id: null } }
  const none =
    'Best way needs an Orchestrator that opens agents: switch Open sub-agents on, on the Tools page and in its role'
  for (const [conv, tools, on, why] of [
    [plainChat, ['spawn_agent'], true, 'Best way needs a project folder: each way is done in a copy of it'],
    [state, ['read_file'], true, none],
    [state, ['spawn_agent'], false, none], // (off on the Tools page)
  ] as const) {
    useApp.setState({
      conv,
      projectId: 'p',
      roles: [lead([...tools])],
      builtinTools: [{ name: 'spawn_agent', on }],
    })
    const shown = render(<ChatPanel />)
    await userEvent.clear(screen.getByLabelText('Message')) // (the box keeps what was typed)
    await userEvent.type(screen.getByLabelText('Message'), '/best')
    const option = screen.getByRole('option', { name: /^\/best/ })
    expect(option).toHaveAttribute('aria-disabled', 'true')
    expect(option).toHaveTextContent(why)
    shown.unmount()
  }
})

test('the number on the closed line is what the Lead and agents said since the chat was last open, not your own; opened, it is gone (spec 38 §2)', async () => {
  // (met closed, what is there counts as read: no number)
  closed()
  useApp.setState({ conv: state, projectId: 'p' })
  render(<ChatPanel />)
  expect(opener()).toHaveAccessibleName(/^Chat\s*Write the docs$/)
  // two replies and one of your own come while it is closed
  const later = (more: typeof state.messages) =>
    act(() =>
      useApp.setState({
        conv: { ...useApp.getState().conv!, messages: [...useApp.getState().conv!.messages, ...more] },
      }),
    )
  later([
    assistantMessage('m1', 'b1', 'Done.'),
    { ...assistantMessage('m2', 'b1', 'Also this.'), role: 'agent' },
    { ...userMessage('b1', 'thanks'), id: 'u2' },
  ])
  expect(opener()).toHaveAccessibleName(/^Chat\s*2 unread\s*thanks$/)
  expect(screen.getByText('2 unread')).toHaveClass('chat-unread')
  // opened, all is read; closed again, nothing until the next reply
  await userEvent.click(opener())
  await userEvent.click(screen.getByRole('button', { name: 'Hide chat' }))
  expect(opener()).not.toHaveTextContent('unread')
  later([assistantMessage('m3', 'b1', 'One more.')])
  expect(opener()).toHaveTextContent(/^Chat · 1 unread · One more\.$/)
})

test('KOLONİ’s notes of an agent’s question: the closed line says the chat’s row of it, and a note it does not draw is not unread', () => {
  // (k-soru: its end note comes after the Orchestrator's last answer - the model's instruction, never the line)
  closed()
  useApp.setState({ conv: state, projectId: 'p' })
  render(<ChatPanel />)
  const coder = agent('b1', 'running', { id: 'coder', parent_agent_id: 'b1', role_name: 'Coder', depth: 1 })
  const note = (id: string, part: 'asked' | 'reminder' | 'ended') => ({
    ...assistantMessage(id, 'b1', `KOLONİ: a question for you - ${part}: … answer the user yourself`),
    role: 'agent' as const,
    question: { part, asker_id: 'coder', text: 'Push?\nnow', options: [], row: 'q' },
  })
  const conv = useApp.getState().conv!
  act(() =>
    useApp.setState({
      conv: { ...conv, agents: [...conv.agents, coder], messages: [...conv.messages, note('n', 'asked')] },
    }),
  )
  expect(opener()).toHaveTextContent(/^Chat · 1 unread · Coder → Orchestrator: Push\? now$/)
  const asked = useApp.getState().conv!
  act(() =>
    useApp.setState({ conv: { ...asked, messages: [...asked.messages, note('m', 'reminder'), note('e', 'ended')] } }),
  )
  expect(opener()).toHaveTextContent(/^Chat · 1 unread · Coder → Orchestrator: Push\? now$/)
})

/** A turn whose lead asks the user a question, in the chat. */
const asking = convState({
  runs: [run('r', 'waiting_approval')],
  messages: [userMessage('r', 'Fix it'), assistantMessage('m', 'r', 'One thing first.')],
  agents: [agent('r', 'waiting')],
  toolCalls: [toolCall('1', 'r', 'ask_user', 'running', '{"question":"Which greeting?"}')],
  questions: [question('q', 'r')],
})

test('what is typed in the chat is still there after Esc closed it and it is opened again', async () => {
  useApp.setState({ conv: asking, projectId: 'p' })
  render(<ChatPanel />)
  await userEvent.type(screen.getByLabelText('Your answer'), 'the short one')
  await userEvent.keyboard('{Escape}')
  expect(screen.getByLabelText('Your answer')).not.toBeVisible()
  // closed, nothing hidden in it is reached by Tab: from the line, the small box's message box, then out
  expect(opener()).toHaveFocus()
  await userEvent.tab()
  expect(screen.getByLabelText('Message')).toHaveFocus()
  await userEvent.tab()
  expect(screen.getByRole('region', { name: 'Chat' })).not.toContainElement(document.activeElement as HTMLElement)
  await userEvent.click(opener())
  expect(screen.getByLabelText('Your answer')).toHaveValue('the short one')
})

test('opened from its line while a card waits, the chat shows the tab the card is on', async () => {
  closed()
  useApp.setState({ conv: asking, projectId: 'p', chatTab: 'Talk' })
  render(<ChatPanel />)
  await userEvent.click(opener())
  expect(screen.getByRole('tab', { name: 'Chat' })).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByLabelText('Your answer')).toBeVisible()
})

test('tek-ev §1: no Ready for you tab - its cards stay in the chat, and the Work page has the list', () => {
  useApp.setState({ conv: asking, projectId: 'p' })
  render(<ChatPanel />)
  expect(screen.getAllByRole('tab').map(tab => tab.textContent)).toEqual(['Chat', 'Talk'])
  expect(screen.getByLabelText('Your answer')).toBeVisible()
})

test('tek-ev decision 2: "N more wait elsewhere" only while something waits outside this chat; it opens the Work page', async () => {
  useApp.setState({ conv: asking, projectId: 'p' })
  const { rerender } = render(<ChatPanel />)
  // (This chat's own question is in the chat itself: no line for it.)
  expect(screen.queryByText(/more waits? elsewhere/)).toBeNull()
  // (Another chat's, as the Board counts them: none of it is read for this.)
  const row = { conversation_id: 'x', title: 'Pay', merges_pending: 2, turn: null, project_id: 'p', agents: [] }
  act(() => useApp.setState({ everywhere: { conversations: [row] } as never }))
  rerender(<ChatPanel />)
  // (0.1.5: quiet words under the box, not a line of its own over it.)
  const waits = screen.getByRole('button', { name: 'Open Work: 2 more wait elsewhere' })
  expect(waits.closest('.composer-below')).not.toBeNull()
  expect(document.querySelector('.chat .ready-line')).toBeNull()
  const opened = vi.fn()
  window.addEventListener('koloni:open-work', opened, { once: true })
  await userEvent.click(waits)
  expect(opened).toHaveBeenCalledTimes(1)
})

test('"N more wait elsewhere" counts the open project’s other chats only; with All projects picked, every one’s', () => {
  // (Another chat of this project and one of project q, each with a question for you.)
  const waitsIn = (id: string, projectId: string) =>
    convState({
      conversation: { ...asking.conversation, id, project_id: projectId },
      runs: [run(`r-${id}`, 'waiting_approval', { conversation_id: id })],
      questions: [question(`q-${id}`, `r-${id}`)],
    })
  useApp.setState({ conv: asking, projectId: 'p', readyChats: { x: waitsIn('x', 'p'), z: waitsIn('z', 'q') } })
  render(<ChatPanel />)
  expect(screen.getByRole('button', { name: 'Open Work: 1 more waits elsewhere' })).toBeInTheDocument()
  act(() => useApp.setState({ everyProject: true }))
  expect(screen.getByRole('button', { name: 'Open Work: 2 more wait elsewhere' })).toBeInTheDocument()
})

test('the chat says what was decided for you beside its tabs - no line of its own -, and opens the Work page’s', async () => {
  const board = { limit: null, running: 0, conversations: [], conflicts: [], backlog_waiting: 0, decided: 6 }
  useApp.setState({ conv: state, projectId: 'p', board })
  const { container } = render(<ChatPanel />)
  const row = container.querySelector('.chat-top') as HTMLElement
  const chip = within(row).getByRole('button', { name: '6 decided for you' })
  const said = '6 decisions made for you in this project wait for your OK. Open in Work'
  expect(chip).toHaveAttribute('title', said)
  expect(chip).toHaveAccessibleDescription(said)
  // (after the tabs, before Hide chat: at the row's right)
  expect(Array.from(row.children, one => one.className)).toEqual([
    'tabs chat-tabs',
    'link-btn decided-chip',
    'visually-hidden',
    'icon-btn',
  ])
  expect(container.querySelector('.decided-line')).toBeNull()
  const asked = vi.fn()
  window.addEventListener('koloni:open-work', asked)
  await userEvent.click(chip)
  window.removeEventListener('koloni:open-work', asked)
  expect(asked).toHaveBeenCalledTimes(1)
  // Nothing decided: nothing beside the tabs.
  act(() => useApp.setState({ board: { ...board, decided: 0 } }))
  expect(within(row).queryByRole('button', { name: /decided for you/ })).toBeNull()
})

test('closed, the small box still says that commands run on this machine without asking, in Full auto', () => {
  closed()
  const auto = { ...state, conversation: { ...state.conversation, permission_mode: 'full_auto' as const } }
  useApp.setState({
    conv: auto,
    projectId: 'p',
    projects: [{ id: 'p', root_path: 'C:/work/koloni' } as never],
  })
  render(<ChatPanel />)
  expect(screen.getByRole('note')).toHaveTextContent('Commands run on this machine without asking.')
  expect(screen.getByRole('note')).toBeVisible()
})

// Settings in one place, slice 4: before there is a chat, the box shows what Settings › How agents work › A new chat
// starts with says - the chat the first message (or a pick here) opens starts so, from the app's own page.
const firstProvider = {
  id: 'p1',
  name: 'Local',
  kind: 'openai_compat',
  base_url: 'http://x/v1',
  default_model: 'm',
  mode: null,
  models: [],
} as unknown as Provider

test('before its first chat the box says what a new chat starts with (Settings), as the server will make it', () => {
  useApp.setState({ conv: null, projectId: 'p', providers: [firstProvider] })
  useSettings.setState({
    settings: { ...appSettings, new_chat_mode: 'full_auto', new_chat_plan_first: 'plan' },
  })
  render(<ChatPanel />)
  expect(screen.getByRole('button', { name: /^Permission level: Full auto, Plan first on/ })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /^Model: Local · m/ })).toBeInTheDocument()
})

test('before its first chat, picking the level - or Plan first off where Settings say on - is sent', async () => {
  const setPermissionMode = vi.fn(async () => {})
  const setPlanFirst = vi.fn(async () => {})
  useApp.setState({ conv: null, projectId: 'p', providers: [firstProvider], setPermissionMode, setPlanFirst })
  useSettings.setState({ settings: { ...appSettings, new_chat_mode: 'full_auto', new_chat_plan_first: 'plan' } })
  render(<ChatPanel />)
  await userEvent.click(screen.getByRole('button', { name: /^Permission level: Full auto, Plan first on/ }))
  await userEvent.click(screen.getByRole('menuitemradio', { name: 'Off' }))
  expect(setPlanFirst).toHaveBeenCalledWith('off')
  await userEvent.click(screen.getByRole('menuitemradio', { name: 'Full auto' }))
  expect(setPermissionMode).toHaveBeenCalledWith('full_auto')
})

test('Escape closes the open list of steps before the chat; the line gone with the focus in it, the message box has it', async () => {
  const marks = { steps: ['completed', 'inProgress'].map((status, i) => ({ step: `Step ${i}`, status })) }
  const working = convState({
    runs: [run('r', 'running')],
    agents: [agent('r', 'running')],
    toolCalls: [toolCall('p', 'r', 'update_plan', 'succeeded', JSON.stringify(marks))],
  })
  useApp.setState({ conv: working, projectId: 'p' })
  render(<ChatPanel />)
  const line = screen.getByRole('button', { name: /^Steps:/ })
  await userEvent.click(line)
  await userEvent.click(screen.getByLabelText('Message'))
  await userEvent.keyboard('{Escape}')
  expect(line).toHaveAttribute('aria-expanded', 'false')
  expect(screen.getByRole('tab', { name: 'Chat' })).toBeVisible()
  line.focus()
  act(() => useApp.setState({ conv: { ...working, runs: [run('r', 'completed')] } }))
  expect(line).not.toBeInTheDocument()
  expect(screen.getByLabelText('Message')).toHaveFocus()
})

test('a timed question stays in the conversation with its countdown', () => {
  const goes_on_at = new Date(Date.now() + 5 * 60_000).toISOString()
  useApp.setState({ conv: { ...asking, questions: [question('q', 'r', { goes_on_at })] } })
  render(<ChatPanel />)
  const talk = within(screen.getByRole('tabpanel'))
  expect(talk.getByText('It goes on by itself in 5 min')).toBeVisible()
  expect(screen.getAllByLabelText('Your answer')).toHaveLength(1)
  expect(document.getElementById('ask-card')).toBeNull()
})

test.each(['plan', 'design'])('a %s appears once and keeps edits across folding and new messages', async what => {
  const plan = {
    text: 'Read the guide',
    model_id: 'm',
    strongest: false,
    status: 'proposed' as const,
    design: what === 'design',
  }
  const conv = convState({
    runs: [run('r', 'completed', { plan_turn: true, plan })],
    agents: [agent('r', 'completed')],
    messages: [userMessage('r', 'Help'), assistantMessage('m', 'r', plan.text)],
  })
  useApp.setState({ conv })
  render(<ChatPanel />)
  const talk = within(screen.getByRole('tabpanel'))
  const line = talk.getByRole('button', { name: new RegExp('Approve this ' + what) })
  expect(talk.queryByRole('button', { name: 'Edit' })).toBeNull()
  expect(screen.getAllByText(plan.text)).toHaveLength(1)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const edit = screen.getByRole('textbox', { name: /^(Plan|Design)$/ })
  await userEvent.type(edit, ' again')
  act(() => useApp.setState({ conv: { ...conv, messages: [...conv.messages, assistantMessage('more', 'r', 'More')] } }))
  expect(edit).toHaveFocus()
  await userEvent.click(screen.getByRole('button', { name: 'Fold the card' }))
  expect(edit).not.toBeVisible()
  line.focus()
  await userEvent.keyboard('{Enter}')
  expect(edit).toBeVisible()
  expect(edit).toHaveValue('Read the guide again')
  expect(document.getElementById('ask-card')).toContainElement(document.activeElement as HTMLElement)
  act(() =>
    useApp.setState({
      conv: { ...conv, runs: [run('r', 'completed', { plan_turn: true, plan: { ...plan, status: 'rejected' } })] },
    }),
  )
  expect(document.getElementById('ask-card')).toBeNull()
  expect(talk.getByText(plan.text)).toBeVisible()
})

test('oldest first across kinds, a new card unfolds the stack without taking focus or losing a secret', async () => {
  const call = toolCall('2', 'r', 'ask_secret', 'pending', '{"name":"SHOP_TOKEN"}', {
    message_id: 'm',
    started_at: '2026-10-05T10:00:01Z',
  })
  const conv = { ...asking, toolCalls: [...asking.toolCalls, call] }
  useApp.setState({ conv })
  const { container } = render(<ChatPanel />)
  expect(screen.getByText('1 of 2')).toBeVisible()
  const secret = screen.getByLabelText('Value of SHOP_TOKEN')
  expect(screen.getByRole('tabpanel')).not.toContainElement(secret)
  await userEvent.type(secret, 'example')
  await userEvent.click(screen.getByRole('button', { name: 'Next card' }))
  expect(screen.getByLabelText('Your answer')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Fold the card' }))
  const box = screen.getByLabelText('Message')
  await userEvent.type(box, 'draft')
  act(() =>
    useApp.setState({ conv: { ...conv, questions: [...conv.questions, question('new', 'r', { tool_call_id: '3' })] } }),
  )
  expect(box).toHaveFocus()
  expect(screen.getByText('2 of 3')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Fold the card' })).toHaveAttribute('aria-expanded', 'true')
  await userEvent.click(within(screen.getByRole('tabpanel')).getByRole('button', { name: /Give a secret/ }))
  expect(secret).toHaveFocus()
  expect(secret).toHaveValue('example')
  expect(container.innerHTML).not.toContain('value="example"')
})

test.each([true, false])('a merge or copy moves above the box only after work ends (branch %s)', async branch => {
  const conv = convState({
    runs: [run('r', 'running')],
    messages: [userMessage('r', 'Help'), assistantMessage('m', 'r', '')],
    agents: [
      agent('r', 'running'),
      agent('r', 'completed', { id: 'kid', parent_agent_id: 'r', depth: 1, name: 'Coder', tool_call_id: '1' }),
    ],
    toolCalls: [toolCall('1', 'r', 'spawn_agent', 'succeeded', '{}', { message_id: 'm' })],
    merges: [
      {
        id: 'copy',
        run_id: 'r',
        agent_id: 'kid',
        status: 'kept',
        files: [
          {
            path: 'a.txt',
            kind: 'new',
            state: 'ready',
            whole: false,
            diff: '',
            additions: 1,
            deletions: 0,
            note: null,
          },
        ],
        kept_in: 'C:/koloni/kept',
        commit: null,
        created_at: '2026-10-05T10:00:00Z',
        decided_at: null,
        branch: branch
          ? { name: 'koloni/coder', into: 'main', conflicts: [], dirty: [], note: null, pr_offered: true }
          : null,
        taken: branch ? { waits: true, by: null, said: null } : null,
      },
    ],
  })
  useApp.setState({ conv })
  render(<ChatPanel />)
  const talk = within(screen.getByRole('tabpanel'))
  expect(document.getElementById('ask-card')).toBeNull()
  expect(talk.getByRole('button', { name: 'Throw it away' })).toBeVisible()
  act(() =>
    useApp.setState({
      conv: { ...conv, runs: [run('r', 'completed')], agents: [agent('r', 'completed'), conv.agents[1]] },
    }),
  )
  expect(talk.queryByRole('button', { name: 'Throw it away' })).toBeNull()
  const card = document.getElementById('ask-card')!
  expect(card).toContainElement(screen.getByRole('button', { name: 'Throw it away' }))
  await userEvent.click(talk.getByRole('button', { name: /^Put a\.txt into your folder\?/ }))
  expect(card).toContainElement(document.activeElement as HTMLElement)
})
