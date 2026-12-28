import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Board, Merge, Question, Run, WorkAgent } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { resetStoreForTests, useApp } from '../state/store'
import { agent, conversation, convState, question, run, toolCall, waitingChange } from '../test-fixtures'
import { AtWorkNow } from './AtWork'
import { ReadyPage } from './ReadyViews'
import { useReady } from './useReady'
import { WaitsForYou } from './Waits'

/** Waits for you now (0.2.4): one card at a time. A press acts only on the card that was seen; a typed answer is not lost;
 *  the next card comes and a line says what was done. And At work now's cells, more of them than the page shows. */

const at = (minute: number) => `2026-10-05T10:0${minute}:00Z`
const Q1 = question('q1', 'r', { question: 'Which greeting?', options: ['hello', 'hi'], created_at: at(3) })
const Q2 = question('q2', 'r', { question: 'Which name?', options: ['Ada', 'Bob'], created_at: at(4) })
const Q3 = question('q3', 'r', { question: 'Which colour?', options: ['red', 'blue'], created_at: at(5) })
const asking = (questions: Question[], over: Partial<ConvState> = {}) =>
  convState({ runs: [run('r', 'waiting_approval')], agents: [agent('r', 'waiting')], questions, ...over })
/** The server answered `id`: its card goes, as its event would have it. */
const gone = (id: string) =>
  useApp.setState(s => ({ conv: { ...s.conv!, questions: s.conv!.questions.filter(one => one.id !== id) } }))

function Page({ openChat = async () => {} }: { openChat?: (id: string) => Promise<void> }) {
  const waits = useReady()
  return (
    <ReadyPage
      projectId={null}
      waits={waits}
      openChat={openChat}
      onOpen={() => {}}
      onDecisions={async () => ({ rows: [], judge_fine: 0, more: false })}
      every={60_000}
    />
  )
}
const waits = () => screen.getByRole('region', { name: 'Waits for you now' })
/** The one card shown: every other is drawn, and hidden. */
const card = () => within(waits()).getByRole('group', { name: / · “/ })
const settled = () => waitFor(() => expect(waits().querySelector('.wk-now')).toHaveAttribute('aria-busy', 'false'))
const REFUSED = 'The card changed while you were pressing: nothing was done.'

let answerQuestion: ReturnType<typeof vi.fn<(id: string, answer: string) => Promise<void>>>
beforeEach(() => {
  resetStoreForTests()
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response('{}', { status: 200 })),
  )
  answerQuestion = vi.fn(async (id: string) => gone(id))
  useApp.setState({ conv: asking([Q1, Q2, Q3]), readyChats: {}, answerQuestion, loadReadyChats: vi.fn(async () => {}) })
})
afterEach(() => vi.unstubAllGlobals())

test('answered, the next card comes and a line says what was done; the last one gone, nothing waits', async () => {
  const user = userEvent.setup()
  render(<Page />)
  expect(card()).toHaveTextContent('Orchestrator asks')
  expect(card()).toHaveTextContent('Which greeting?')
  await user.click(within(card()).getByRole('button', { name: 'hello' }))
  expect(await screen.findByText('Answered: hello')).toBeInTheDocument()
  expect(card()).toHaveTextContent('Which name?')
  await waitFor(() => expect(card()).toHaveFocus())
  await settled()
  await user.click(within(card()).getByRole('button', { name: 'Ada' }))
  await waitFor(() => expect(card()).toHaveTextContent('Which colour?'))
  await settled()
  await user.click(within(card()).getByRole('button', { name: 'red' }))
  expect(await screen.findByText('Nothing waits for you')).toBeInTheDocument()
  expect(screen.getByText('Answered: red')).toBeInTheDocument()
  await waitFor(() => expect(screen.getByRole('heading', { name: 'Work' })).toHaveFocus())
  expect(answerQuestion.mock.calls).toEqual([
    ['q1', 'hello'],
    ['q2', 'Ada'],
    ['q3', 'red'],
  ])
})

test('a second press meant for the card that went does nothing to the one that came, and it is said', async () => {
  const user = userEvent.setup()
  render(<Page />)
  await user.click(within(card()).getByRole('button', { name: 'hello' }))
  await waitFor(() => expect(card()).toHaveTextContent('Which name?'))
  // (A double click: the second lands where the first did, on what stands there now.)
  fireEvent.click(within(card()).getByRole('button', { name: 'Ada' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(REFUSED)
  expect(answerQuestion).toHaveBeenCalledTimes(1)
  await settled()
  await user.click(within(card()).getByRole('button', { name: 'Ada' }))
  expect(answerQuestion).toHaveBeenLastCalledWith('q2', 'Ada')
  expect(screen.queryByRole('alert')).toBeNull()
})

test('the card replaced between the press and the release: nothing is done, however long the press took', async () => {
  render(<Page />)
  fireEvent.pointerDown(within(card()).getByRole('button', { name: 'hello' }))
  act(() => gone('q1'))
  await settled()
  fireEvent.click(within(card()).getByRole('button', { name: 'Ada' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(REFUSED)
  expect(answerQuestion).not.toHaveBeenCalled()
})

test('the same card with other words on it is another card: its press does nothing', async () => {
  const change = waitingChange('f', 'r', { path: 'a.txt', created_at: at(1) })
  const decide = vi.fn(async () => {})
  useApp.setState({ conv: asking([], { fileChanges: [change] }), decide })
  render(<Page />)
  const approve = within(card()).getByRole('button', { name: 'Approve' })
  fireEvent.pointerDown(approve)
  act(() => useApp.setState({ conv: asking([], { fileChanges: [{ ...change, path: 'b.txt' }] }) }))
  fireEvent.click(approve)
  expect(await screen.findByRole('alert')).toHaveTextContent(REFUSED)
  expect(decide).not.toHaveBeenCalled()
})

test('a refresh with the same words is no change: the press goes through', async () => {
  render(<Page />)
  const button = within(card()).getByRole('button', { name: 'hello' })
  fireEvent.pointerDown(button)
  act(() => useApp.setState({ conv: structuredClone(asking([Q1, Q2, Q3])) }))
  fireEvent.click(within(card()).getByRole('button', { name: 'hello' }))
  await waitFor(() => expect(answerQuestion).toHaveBeenCalledWith('q1', 'hello'))
})

test('Enter on a secret whose card came a moment ago gives nothing; its value is nowhere on the page', async () => {
  const secret = toolCall('t', 'r', 'ask_secret', 'pending', '{"name":"SHOP_TOKEN","why":"to read the shop"}', {
    started_at: at(5),
  })
  useApp.setState({ conv: asking([Q1], { toolCalls: [secret] }) })
  render(<Page />)
  await userEvent.click(within(waits()).getByRole('button', { name: 'Question: Which greeting?' }))
  const first = card()
  act(() => gone('q1'))
  await waitFor(() => expect(card()).not.toBe(first))
  const field = within(card()).getByLabelText(/SHOP_TOKEN/)
  const posts = () => vi.mocked(fetch).mock.calls.filter(([, init]) => init?.method === 'POST')
  fireEvent.change(field, { target: { value: 'not-to-be-seen' } })
  fireEvent.keyDown(field, { key: 'Enter' })
  expect(posts()).toEqual([])
  expect(await screen.findByRole('alert')).toHaveTextContent(REFUSED)
  await settled()
  fireEvent.keyDown(field, { key: 'Enter' })
  await waitFor(() => expect(posts().map(([url]) => url)).toEqual(['/api/tool-calls/t/secret']))
  expect(document.body.innerHTML).not.toContain('not-to-be-seen')
  expect(JSON.stringify(useApp.getState().drafts)).not.toContain('not-to-be-seen')
  act(() => useApp.setState({ conv: asking([]) }))
  expect(await screen.findByText('Given to its commands, for this message only.')).toBeInTheDocument()
})

test('a typed answer stays as the board is read again, as an older card arrives, and over another card and back', async () => {
  const user = userEvent.setup()
  render(<Page />)
  await user.type(within(card()).getByLabelText('Your answer'), 'good morn')
  act(() => useApp.setState({ conv: structuredClone(asking([Q1, Q2, Q3])) }))
  const older = question('q0', 'r', { question: 'Which font?', created_at: at(0) })
  act(() => useApp.setState({ conv: asking([older, Q1, Q2, Q3]) }))
  // (It does not take the place of the one you are on, nor the focus.)
  const field = within(card()).getByLabelText('Your answer')
  expect(card()).toHaveTextContent('Which greeting?')
  expect(field).toHaveFocus()
  await user.keyboard('ing')
  await user.click(within(waits()).getByRole('button', { name: 'Question: Which font?' }))
  expect(card()).toHaveTextContent('Which font?')
  await user.click(within(waits()).getByRole('button', { name: 'Question: Which greeting?' }))
  expect(within(card()).getByLabelText('Your answer')).toHaveValue('good morning')
})

test('an answer that could not be sent stays typed, with why', async () => {
  answerQuestion.mockRejectedValue(new Error('the server is away'))
  render(<Page />)
  await userEvent.type(within(card()).getByLabelText('Your answer'), 'good morning{Enter}')
  expect(await within(card()).findByRole('alert')).toHaveTextContent('the server is away')
  expect(within(card()).getByLabelText('Your answer')).toHaveValue('good morning')
  expect(screen.queryByText(/^Answered/)).toBeNull()
})

test('a question that went on by itself: what was typed goes to its chat’s message box, and it is said', async () => {
  render(<Page />)
  await userEvent.type(within(card()).getByLabelText('Your answer'), 'good morn')
  act(() => gone('q1'))
  expect(
    await screen.findByText(/^It no longer waits for an answer\. What you typed is in the message box/),
  ).toBeVisible()
  expect(useApp.getState().drafts[conversation.id]).toBe('good morn')
})

test('an answer on its way as its card goes, then refused: what was typed is kept all the same', async () => {
  let refuse = (_: Error) => {}
  answerQuestion.mockImplementation(() => new Promise((_, reject) => (refuse = reject)))
  render(<Page />)
  await userEvent.type(within(card()).getByLabelText('Your answer'), 'good morning{Enter}')
  act(() => gone('q1'))
  expect(useApp.getState().drafts[conversation.id]).toBeUndefined()
  await act(async () => refuse(new Error('it is not pending')))
  expect(useApp.getState().drafts[conversation.id]).toBe('good morning')
})

// How a card ends: your word on it, in every kind of box; `sent`: what of the words typed goes with it.
type Way = {
  conv: () => ConvState
  press: (user: ReturnType<typeof userEvent.setup>) => Promise<void>
  sent: unknown[]
  typed: string
  left: string
}
const PLAN = '1. read\n2. write'
const planning = () =>
  convState({
    runs: [
      run('p', 'completed', {
        plan_turn: true,
        plan: { text: PLAN, status: 'proposed', model_id: 'm', strongest: false } as Run['plan'],
      }),
    ],
    agents: [agent('p', 'completed')],
  })
const inCard = (role: string, name: string | RegExp) => within(card()).getByRole(role, { name })

test('Open wide opens the waiting plan’s chat before selecting its tab', async () => {
  useApp.setState({ conv: planning(), projectId: 'p' })
  const openChat = vi.fn(async () => {})
  render(<Page openChat={openChat} />)
  await settled()
  await userEvent.click(inCard('button', 'Open wide'))
  expect(openChat).toHaveBeenCalledWith('c')
  await waitFor(() => expect(useApp.getState().middles.p.at).toBe('draft:p'))
})

const asksLeave = (options: string[]) => () => asking([question('q1', 'r', { options, leave: true })])
const WAYS: Record<string, Way> = {
  'your own words': {
    conv: () => asking([Q1]),
    press: user => user.type(inCard('textbox', 'Your answer'), 'good morning{Enter}'),
    sent: ['q1', 'good morning'],
    typed: 'good morning',
    left: '',
  },
  'an option, over words typed': {
    conv: () => asking([Q1]),
    press: async user => {
      await user.type(inCard('textbox', 'Your answer'), 'good morn')
      await user.click(inCard('button', 'hello'))
    },
    sent: ['q1', 'hello'],
    typed: 'good morn',
    left: 'good morn',
  },
  'Ask for changes': {
    conv: asksLeave(['Take it', 'Ask for changes']),
    press: async user => {
      await user.click(inCard('button', 'Ask for changes'))
      await user.type(inCard('textbox', 'What to change'), 'smaller{Enter}')
    },
    sent: ['q1', 'Ask for changes: smaller'],
    typed: 'smaller',
    left: '',
  },
  'a permission': {
    conv: asksLeave(['Allow', 'Deny']),
    press: user => user.click(inCard('button', 'Allow')),
    sent: ['q1', 'Allow'],
    typed: '',
    left: '',
  },
  'a plan approved with a line of yours': {
    conv: planning,
    press: async user => {
      await user.type(inCard('textbox', 'Add to the plan'), 'try it')
      await user.click(inCard('button', 'Approve'))
    },
    sent: ['p', 'approve', `${PLAN}\n\nThe user added, in their own words:\n- try it`],
    typed: 'try it',
    left: '',
  },
  'a plan approved as edited': {
    conv: planning,
    press: async user => {
      await user.click(inCard('button', 'Edit'))
      await user.type(inCard('textbox', 'Plan'), ' it')
      await user.click(inCard('button', 'Approve edited plan'))
    },
    sent: ['p', 'approve', `${PLAN} it`],
    typed: `${PLAN} it`,
    left: '',
  },
  'a plan approved over a why typed': {
    conv: planning,
    press: async user => {
      await user.click(inCard('button', 'Reject'))
      await user.type(inCard('textbox', /^Why not/), 'too long')
      await user.click(inCard('button', 'Approve'))
    },
    sent: ['p', 'approve', undefined],
    typed: 'too long',
    left: 'too long',
  },
  'a plan rejected with why': {
    conv: planning,
    press: async user => {
      await user.click(inCard('button', 'Reject'))
      await user.type(inCard('textbox', /^Why not/), 'too long')
      await user.click(inCard('button', 'Reject plan'))
    },
    sent: ['p', 'reject', 'too long'],
    typed: 'too long',
    left: '',
  },
  'work taken in': {
    conv: () => convState({ runs: [run('r', 'completed')], agents: [agent('r', 'completed')], merges: [taking] }),
    press: user => user.click(inCard('button', 'Take in')),
    sent: ['k'],
    typed: '',
    left: '',
  },
}
const taking: Merge = {
  id: 'k',
  run_id: 'r',
  agent_id: 'r',
  status: 'pending',
  files: [
    { path: 'a.txt', kind: 'new', state: 'ready', whole: false, diff: '', additions: 1, deletions: 0, note: null },
  ],
  kept_in: 'C:/koloni/kept',
  check: null,
  commit: null,
  created_at: at(1),
  decided_at: null,
  branch: null,
}
const EVENTS = [
  'the reply, then the list',
  'the list, then the reply',
  'the list, then a refusal',
  'a refusal, then the list',
]

test.each(Object.keys(WAYS).flatMap(way => EVENTS.map(order => [way, order])))(
  'a card over by %s - %s: only what was not sent is kept, and it is said',
  async (name, order) => {
    const way = WAYS[name]
    let reply = { ok: () => {}, no: () => {} }
    const word = vi.fn(
      (..._said: unknown[]) =>
        new Promise<void>((resolve, reject) => {
          reply = { ok: resolve, no: () => reject(new Error('it is not pending')) }
        }),
    )
    useApp.setState({ conv: way.conv(), answerQuestion: word, decidePlan: word, decideMerge: word })
    render(<Page />)
    await way.press(userEvent.setup())
    expect(word).toHaveBeenCalledTimes(1)
    expect(word.mock.calls[0].slice(0, way.sent.length)).toEqual(way.sent)
    const steps: Record<string, () => void> = {
      reply: () => reply.ok(),
      refusal: () => reply.no(),
      list: () => useApp.setState({ conv: convState({}) }),
    }
    for (const step of order.split(', then ')) await act(async () => steps[step.split(' ').at(-1)!]())
    const refused = order.includes('refusal')
    const kept = refused ? way.typed : way.left
    expect(useApp.getState().drafts[conversation.id] ?? '').toBe(kept)
    const status = within(waits()).getByRole('status')
    if (kept) expect(status).toHaveTextContent(/What you typed is in the message box of “/)
    else expect(status).not.toHaveTextContent(/What you typed/)
    if (!refused) {
      expect(status).toHaveTextContent(/^(Answered|Approved|Rejected|Your word)/)
      expect(status).not.toHaveTextContent('It no longer waits')
    } else if (kept) expect(status).toHaveTextContent(/^It no longer waits for/)
    else if (order.startsWith('the list')) expect(status).toHaveTextContent('could not confirm what you pressed')
    // (Nothing is left behind under the card.)
    const { drafts } = useApp.getState()
    expect(Object.keys(drafts).filter(key => key !== conversation.id && drafts[key])).toEqual([])
  },
)

test('answered in the chat or another window while a word is typed: kept, for a plan too', async () => {
  useApp.setState({ conv: planning() })
  render(<Page />)
  await userEvent.type(inCard('textbox', 'Add to the plan'), 'try it{Enter}and Safari')
  act(() => useApp.setState({ conv: convState({}) }))
  expect(useApp.getState().drafts[conversation.id]).toBe('try it\nand Safari')
  expect(within(waits()).getByRole('status')).toHaveTextContent(/^It no longer waits for your word\. What you typed/)
})

test('an answer half typed is there after another page; its card over meanwhile, it is in the message box, and it is said', async () => {
  const first = render(<Page />)
  await userEvent.type(inCard('textbox', 'Your answer'), 'good morn')
  first.unmount()
  const second = render(<Page />)
  expect(inCard('textbox', 'Your answer')).toHaveValue('good morn')
  second.unmount()
  gone('q1')
  render(<Page />)
  expect(await screen.findByText(/^It no longer waits for an answer\. What you typed/)).toBeVisible()
  expect(useApp.getState().drafts[conversation.id]).toBe('good morn')
})

test('another chat’s card over while another page was shown: its chat is asked first; not read, the words stay', async () => {
  const there = { ...asking([Q1]), conversation: { ...conversation, id: 'there', title: 'There' } }
  useApp.setState({ conv: null, readyChats: { there } })
  const first = render(<Page />)
  await userEvent.type(inCard('textbox', 'Your answer'), 'good morn')
  first.unmount()
  useApp.setState({ readyChats: {} })
  const left = () => Object.entries(useApp.getState().drafts).filter(([, text]) => text)
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response('{}', { status: 500 })),
  )
  const second = render(<Page />)
  await waitFor(() =>
    expect(vi.mocked(fetch).mock.calls.map(([url]) => url)).toContain('/api/conversations/there?turns=1'),
  )
  await act(async () => {})
  expect(left()).toEqual([['card:there:q1:', 'good morn']])
  second.unmount()
  const { conversation: of, runs, agents } = there
  const snapshot = { conversation: of, runs, agents, questions: [{ ...Q1, status: 'answered' }] }
  vi.stubGlobal(
    'fetch',
    vi.fn(
      async (url: string) =>
        new Response(JSON.stringify(String(url).includes('there') ? snapshot : {}), { status: 200 }),
    ),
  )
  render(<Page />)
  expect(await screen.findByText(/message box of “There”/)).toBeVisible()
  expect(left()).toEqual([['there', 'good morn']])
})

test('another project shown: its cards still wait, with what was typed on them', async () => {
  useApp.setState({ conv: { ...asking([Q1]), conversation: { ...conversation, project_id: 'a' } }, projectId: 'a' })
  render(<Page />)
  await userEvent.type(inCard('textbox', 'Your answer'), 'good morn')
  act(() => useApp.setState({ projectId: 'b' }))
  expect(screen.getByText('Nothing waits for you')).toBeVisible()
  expect(screen.queryByText(/What you typed/)).toBeNull()
  act(() => useApp.setState({ projectId: 'a' }))
  expect(inCard('textbox', 'Your answer')).toHaveValue('good morn')
})

test('one asker has one name: the plan’s is the Orchestrator, as a question’s; unknown, the agent', async () => {
  useApp.setState({ conv: planning() })
  const { unmount } = render(<Page />)
  expect(card()).toHaveTextContent('Orchestrator asks')
  unmount()
  useApp.setState({ conv: { ...planning(), agents: [] } })
  render(<Page />)
  expect(card()).toHaveTextContent('The agent asks')
})

const worker = (n: number, over: Partial<WorkAgent> = {}): WorkAgent => ({
  id: `a${n}`,
  run_id: 'r',
  conversation_id: 'c',
  chat: 'The shop',
  name: 'Coder',
  depth: 1,
  task: `Job ${n}`,
  status: 'running',
  model_id: null,
  started_at: null,
  stoppable: true,
  ...over,
})
const working = (agents: WorkAgent[]) => (
  <AtWorkNow agents={agents} watches={[]} onOpen={() => {}} onStopped={() => {}} />
)

test('every kind of card that waited on the page before waits here, by turns, with the buttons it had', async () => {
  const later = agent('p', 'completed')
  const branch = {
    name: 'koloni/coder',
    into: 'main',
    conflicts: [],
    dirty: [],
    note: null,
    pr_offered: true,
  }
  const work: Merge = {
    id: 'g',
    run_id: 'r',
    agent_id: 'r',
    status: 'pending',
    files: [
      { path: 'a.txt', kind: 'new', state: 'ready', whole: false, diff: '', additions: 1, deletions: 0, note: null },
    ],
    kept_in: null,
    check: null,
    commit: null,
    created_at: at(1),
    decided_at: null,
    branch,
  }
  const other = (id: string, over: Partial<ConvState>) =>
    convState({ conversation: { ...conversation, id, title: `Chat ${id}` }, ...over })
  useApp.setState({
    conv: asking(
      [Q1, question('leave', 'r', { question: 'May Coder use a tool?', options: ['Allow', 'Deny'], leave: true })],
      {
        toolCalls: [toolCall('t', 'r', 'ask_secret', 'pending', '{"name":"SHOP_TOKEN"}', { started_at: at(6) })],
        fileChanges: [waitingChange('f', 'r', { path: 'notes.txt', created_at: at(7) })],
      },
    ),
    readyChats: {
      copy: other('copy', {
        runs: [run('r', 'completed')],
        agents: [agent('r', 'completed')],
        merges: [{ ...work, id: 'k', branch: null, kept_in: 'C:/koloni/kept', created_at: at(2) }],
      }),
      mcp: other('mcp', {
        runs: [run('r', 'waiting_approval')],
        agents: [agent('r', 'waiting')],
        questions: [
          question('mcp', 'r', {
            question: 'shop-mcp wants to start as an MCP server of this project.',
            options: ['Start it', 'Leave it'],
            leave: true,
          }),
        ],
      }),
      merge: other('merge', { runs: [run('r', 'completed')], agents: [agent('r', 'completed')], merges: [work] }),
      plan: other('plan', {
        runs: [
          run('p', 'completed', {
            plan_turn: true,
            plan: { text: '1. read', status: 'proposed', model_id: 'm', strongest: false },
          }),
        ],
        agents: [later],
      }),
    },
  })
  render(<Page />)
  // (Of two named alike, which: the oldest first.)
  const has: [RegExp, string[], number?][] = [
    [/^Question: Which greeting/, ['hello', 'hi']],
    [/^Question: Allow this/, ['Allow', 'Reject']],
    [/^Secret/, ['Reject']],
    [/^File change: notes/, ['Approve', 'Reject']],
    [/^Plan/, ['Approve', 'Edit', 'Reject']],
    [/^Ready to take in/, ['Merge', 'Open pull request', 'Discard']],
    [/^Ready to take in/, ['Take in', 'Discard'], 1],
    [/^Question: .*MCP server/, ['Start it', 'Leave it']],
  ]
  for (const [name, buttons, at = 0] of has) {
    await userEvent.click(within(waits()).getAllByRole('button', { name })[at])
    // One card's buttons, and no other's: the rest are drawn, and hidden.
    const shown = within(card())
      .getAllByRole('button')
      .map(one => one.textContent)
    expect(shown).toEqual(expect.arrayContaining(buttons))
    expect(within(card()).getByRole('button', { name: 'Open chat' })).toBeInTheDocument()
  }
})

test('more at work than the page shows: Show all, then Show fewer; a few need neither', async () => {
  const many = Array.from({ length: 14 }, (_, i) => worker(i + 1))
  const { rerender } = render(working(many))
  const list = screen.getByRole('list')
  // (Which are cut - past 4, 7 or 10 - is the frame's width's to say, in theme/work.css: e2e/k-ready.spec.ts.)
  expect(list).not.toHaveClass('wk-cells-all')
  await userEvent.click(screen.getByRole('button', { name: 'Show all 14' }))
  expect(list).toHaveClass('wk-cells-all')
  await userEvent.click(screen.getByRole('button', { name: 'Show fewer' }))
  expect(list).not.toHaveClass('wk-cells-all')
  rerender(working(many.slice(0, 4)))
  expect(screen.queryByRole('button', { name: /^Show/ })).toBeNull()
})

test('Stop pressed as the list moved stops nobody; a refusal of the server is said under the cells', async () => {
  const asked = vi.fn(async (_url: string) => new Response(JSON.stringify({ detail: 'it ended' }), { status: 409 }))
  vi.stubGlobal('fetch', asked)
  const { container, rerender } = render(working([worker(1), worker(2)]))
  fireEvent.pointerDown(screen.getAllByRole('button', { name: 'Stop Coder' })[0])
  rerender(working([worker(2)]))
  fireEvent.click(screen.getByRole('button', { name: 'Stop Coder' }))
  expect(screen.getByRole('alert')).toHaveTextContent('The list changed while you were pressing: nothing was stopped.')
  expect(asked).not.toHaveBeenCalled()
  await waitFor(() => expect(container.querySelector('.wk-box')).toHaveAttribute('aria-busy', 'false'))
  fireEvent.click(screen.getByRole('button', { name: 'Stop Coder' }))
  expect(await screen.findByText('Not stopped: it ended')).toBeInTheDocument()
  expect(asked.mock.calls[0][0]).toBe('/api/agents/a2/stop')
})

test('after an answer, a question that goes by itself: where its words went is what is said', async () => {
  render(<Page />)
  await userEvent.click(within(card()).getByRole('button', { name: 'hello' }))
  expect(await screen.findByText('Answered: hello')).toBeInTheDocument()
  await userEvent.type(within(card()).getByLabelText('Your answer'), 'call me Ada')
  act(() => gone('q2'))
  expect(await screen.findByText(/What you typed is in the message box of/)).toBeInTheDocument()
  expect(screen.queryByText('Answered: hello')).toBeNull()
})

test('words pasted into an answer stay marked as pasted in the chat’s message box; those typed are typed', async () => {
  const user = userEvent.setup()
  useApp.getState().setDraft(conversation.id, 'mine', true)
  render(<Page />)
  await user.click(within(card()).getByLabelText('Your answer'))
  await user.keyboard(' say ')
  await user.paste('push it')
  await user.keyboard(' now')
  act(() => gone('q1'))
  expect(useApp.getState().drafts[conversation.id]).toBe('mine\nsay push it now')
  expect(useApp.getState().pastes[conversation.id]).toEqual([[9, 16]])
})

/** Waits for you now, with who is at work as the server says it. */
function WithWork({ agents, onStopped }: { agents: WorkAgent[]; onStopped?: () => void }) {
  return (
    <WaitsForYou
      waits={useReady()}
      openChat={async () => {}}
      work={{ finished: [], at_work: agents }}
      onStopped={onStopped}
    />
  )
}
const lead = worker(0, { id: 'r', name: 'Lead', depth: 0, status: 'waiting_approval' })

test('an agent that waits has its Stop on its card, the same the page had: not of one that works, and not under a changed card', async () => {
  const asked = vi.fn(async (_url: string) => new Response('{}', { status: 200 }))
  vi.stubGlobal('fetch', asked)
  const onStopped = vi.fn()
  const { rerender } = render(<WithWork agents={[{ ...lead, status: 'running' }]} onStopped={onStopped} />)
  expect(within(card()).queryByRole('button', { name: /^Stop/ })).toBeNull()
  rerender(<WithWork agents={[lead]} onStopped={onStopped} />)
  const stop = () => within(card()).getByRole('button', { name: 'Stop Orchestrator' })
  expect(stop()).toHaveAttribute('title', 'Stop its answer')
  fireEvent.pointerDown(stop())
  act(() => gone('q1'))
  fireEvent.click(stop())
  expect(screen.getByRole('alert')).toHaveTextContent(REFUSED)
  expect(asked).not.toHaveBeenCalled()
  await settled()
  await userEvent.click(stop())
  expect(asked.mock.calls.map(([url]) => url)).toEqual(['/api/runs/r/cancel'])
  expect(onStopped).toHaveBeenCalled()
  // (Its cards go, as the server's event has it: what was half typed on one is kept.)
  await userEvent.type(within(card()).getByLabelText('Your answer'), 'call me Ada')
  act(() => useApp.setState({ conv: asking([]) }))
  const said = await screen.findByText(/^Orchestrator was stopped\./)
  expect(said).toHaveTextContent('What you typed is in the message box')
  expect(useApp.getState().drafts[conversation.id]).toBe('call me Ada')
})

test('an agent that waits in a chat not read here has its Stop on that chat’s line', async () => {
  const asked = vi.fn(async (_url: string) => new Response('{}', { status: 200 }))
  vi.stubGlobal('fetch', asked)
  const waiting = (id: string) => ({ id, status: 'waiting_approval', changes_to_approve: 0, questions: 1 })
  const row = { conversation_id: 'far', project_id: null, title: 'Far', turn: null, merges_pending: 0 }
  useApp.setState({
    conv: null,
    everywhere: { conversations: [{ ...row, agents: [waiting('a1'), waiting('a2')] }] } as unknown as Board,
  })
  const far = (n: number, over: Partial<WorkAgent> = {}) =>
    worker(n, { conversation_id: 'far', status: 'waiting_approval', ...over })
  const two = [far(1), far(2, { name: 'Tester' })]
  const { container, rerender } = render(<WithWork agents={two} />)
  const line = () => within(screen.getByRole('list', { name: 'What waits in chats not open here' }))
  expect(line().getByText('2 things')).toBeInTheDocument()
  fireEvent.pointerDown(line().getByRole('button', { name: 'Stop Coder' }))
  rerender(<WithWork agents={two.slice(1)} />)
  fireEvent.click(line().getByRole('button', { name: 'Stop Tester' }))
  expect(screen.getByRole('alert')).toHaveTextContent('nothing was stopped')
  expect(asked).not.toHaveBeenCalled()
  await waitFor(() => expect(container.querySelector('[aria-busy="true"]')).toBeNull())
  await userEvent.click(line().getByRole('button', { name: 'Stop Tester' }))
  expect(asked.mock.calls.map(([url]) => url)).toEqual(['/api/agents/a2/stop'])
})
