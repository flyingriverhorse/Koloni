import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { StepsCard } from '../chat/StepsCard'
import { stepLists } from '../chat/stepList'
import { Inspector } from '../inspector/Inspector'
import type { ChannelMessage } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { resetStoreForTests, useApp } from '../state/store'
import { assistantMessage, fileChange, question, toolCall } from '../test-fixtures'
import { CanvasView } from './CanvasView'
import { at, finding, handed, mended, planWaits, planWork, row, shows, taken, worker } from './planMap.fixtures'

beforeEach(() => {
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  )
})
afterEach(() => {
  cleanup()
  resetStoreForTests()
})

const answer = vi.fn(async (_id: string, _words: string) => {})

function Page({ state }: { state: ConvState }) {
  const selectedId = useApp(s => s.selectedNodeId)
  const select = useApp(s => s.select)
  const draft = useApp(s => s.drafts[state.conversation.id])
  const list = [...stepLists(state).lists.values()][0]
  return (
    <>
      {list && <StepsCard list={list} />}
      <textarea readOnly className="composer-input" value={draft} />
      <CanvasView state={state} selectedId={selectedId} onSelect={select} />
      <Inspector state={state} selectedId={selectedId} onClose={() => select(null)} />
    </>
  )
}

function show(state: ConvState) {
  useApp.setState({ conv: state, answerQuestion: answer, drafts: { [state.conversation.id]: 'Keep this' } })
  render(<Page state={state} />)
}

const panel = () => screen.getByRole('complementary', { name: /^\d+\./ })
const button = (name: string | RegExp) => within(panel()).getByRole('button', { name })
const box = (n: number) => document.getElementById(`step:w:${n}`)!
const open = (n: number) => fireEvent.click(box(n))

const waiting = () =>
  planWork([shows([row(1), row(5, 'pending', { step: 'Export the list', after: [1], who: 'Coder' })])])

test('a keyboard opens even an unassigned step and Escape, a second press and Close return focus', async () => {
  show(waiting())
  const user = userEvent.setup()
  const step = box(5)
  step.focus()
  await user.keyboard('{Enter}')
  expect(panel()).toHaveAccessibleName('5. Export the list')
  expect(step).toHaveAttribute('aria-expanded', 'true')
  expect(panel()).toHaveFocus()
  expect(panel()).toHaveTextContent('Waits for1. Step 1')
  expect(within(panel()).queryByRole('button', { name: /Open|Tell|Stop/ })).toBeNull()
  await user.keyboard('{Escape}')
  expect(step).toHaveFocus()
  expect(step).toHaveAttribute('aria-expanded', 'false')
  await user.keyboard(' ')
  open(5)
  expect(step).toHaveFocus()
  expect(screen.queryByRole('complementary')).toBeNull()
  open(5)
  fireEvent.click(button('Close'))
  expect(step).toHaveFocus()
})

test.each([
  ['pending', 'Change it', 'Change step 5'],
  ['pending', 'Leave it out', 'Leave step 5 out of the plan'],
  ['completed', 'Do it again', 'Do step 5 again'],
  ['left_out', 'Do it after all', 'Do step 5 after all'],
] as const)('%s · %s appends to the draft without changing or sending the list', async (status, action, words) => {
  const state = planWork([shows([row(1), row(5, status, { step: 'Export the list', why: 'A reason' })])])
  show(state)
  open(5)
  expect(panel()).toHaveTextContent('A reason')
  const before = state.toolCalls[0].arguments
  fireEvent.click(button(action))
  const input = screen.getByRole('textbox')
  await waitFor(() => expect(input).toHaveFocus())
  expect(input).toHaveValue(`Keep this\n\n${words} ("Export the list"): `)
  expect(state.toolCalls[0].arguments).toBe(before)
  expect(useApp.getState().conv).toBe(state)
})

test('a step of a plan that waits opens too, and can be asked to change', () => {
  const state = planWaits([row(1), row(2, 'pending', { after: [1], who: 'Coder' }), row(3, 'pending', { after: [1] })])
  show(state)
  open(2)
  expect(panel()).toHaveTextContent('2. Show it')
  expect(panel()).toHaveTextContent('Not started')
  expect(panel()).toHaveTextContent('Meant for Coder. That can change.')
  expect(panel()).toHaveTextContent('1. Keep it')
  fireEvent.click(button('Leave it out'))
  expect(useApp.getState().drafts[state.conversation.id]).toContain('Leave step 2 out of the plan ("Show it"): ')
})

test('the Steps card brings up the map and its step, then Open and Report replace the panel with the inspector', () => {
  vi.stubGlobal('matchMedia', (query: string) => ({ matches: query === '(max-width: 800px)' }))
  const state = planWork(
    [shows([row(1, 'inProgress'), row(2, 'completed')])],
    [worker('Coder', 1, 1), worker('Tester', 2, 1, 4, { report: 'All green' })],
  )
  show(state)
  fireEvent.click(screen.getByText(/^Steps ·/))
  fireEvent.click(screen.getByRole('button', { name: 'Step 1' }))
  expect(useApp.getState().turnId).toBe('w')
  expect(useApp.getState().middles[''].at).toBe('~canvas')
  expect(box(1)).toHaveAttribute('aria-expanded', 'true')
  fireEvent.click(button('Open Coder'))
  expect(screen.getByRole('complementary')).toHaveAccessibleName('Inspector')
  open(2)
  expect(screen.getByRole('complementary')).toBe(panel())
  expect(button('Do it again')).toBeVisible()
  fireEvent.click(button('Tester’s report'))
  expect(screen.getByRole('complementary')).toHaveTextContent('All green')
})

test('two agents, one question answered with the chat card, and only the named agent stopped or messaged', async () => {
  const spawn = (id: string) => toolCall(id, 'w', 'spawn_agent', 'running')
  const state = planWork(
    [shows([row(1, 'inProgress'), row(2)]), spawn('a'), spawn('b')],
    [
      worker('Coder', 1, 1, undefined, { tool_call_id: 'a', model_id: 'large', chosen_why: 'Several files' }),
      worker('Writer', 1, 2, undefined, { tool_call_id: 'b', model_id: 'small' }),
    ],
    { questions: [question('q', 'w', { agent_id: 'Writer', options: ['Yes', 'No'] })] },
  )
  const post = vi.fn(async () => new Response(null, { status: 204 }))
  vi.stubGlobal('fetch', post)
  show(state)
  open(1)
  expect(panel()).toHaveTextContent('Waits for you')
  expect(panel()).toHaveTextContent(/large.*Several files.*small/)
  fireEvent.click(button('Yes'))
  await waitFor(() => expect(answer).toHaveBeenCalledWith('q', 'Yes'))
  fireEvent.click(button('Stop Writer'))
  await waitFor(() =>
    expect(post).toHaveBeenCalledWith('/api/agents/Writer/stop', expect.objectContaining({ method: 'POST' })),
  )
  fireEvent.click(button('Tell it something (Coder)'))
  expect(useApp.getState().agentWindowId).toBe('Coder')
  expect(screen.queryByRole('complementary')).toBeNull()
})

test('the checker’s own findings, file and clock stay on the step that went back', () => {
  const state = planWork(
    [shows([row(1, 'completed'), row(2)]), shows([row(1, 'inProgress', { why: 'Repair it' }), row(2)])],
    [worker('Coder', 1, 1, 3), worker('Reviewer', 2, 2, 4), worker('Coder 2', 1, 5)],
    {
      channelMessages: [
        {
          id: 'm',
          run_id: 'w',
          from_agent_id: 'Reviewer',
          to_agent_id: 'Coder 2',
          kind: 'findings',
          created_at: at(4),
          content: 'Findings:\n- Missing address | kind: code',
        },
      ],
      fileChanges: [fileChange('f', 'w', { agent_id: 'Coder', path: 'a.py' })],
    },
  )
  show(state)
  open(1)
  expect(panel()).toHaveTextContent('Why it went back')
  expect(panel()).toHaveTextContent('What the Reviewer foundMissing address')
  expect(Array.from(panel().querySelectorAll('time'), t => t.dateTime)).toEqual([1, 3, 4, 5].map(at))
  fireEvent.click(button(/a.py/))
  expect(useApp.getState().filesAt.key).toBe('a.py')
})

test('what an agent found stands under its name with its marks, also in the step it went on from', () => {
  const found = [mended(), finding()]
  const [said, again] = handed(['Tester', 'w', 'report', 'x', found], ['Tester', 'w', 'reply', 'x', []])
  const calls = [
    toolCall('open', 'w', 'spawn_agent', 'succeeded', '{"role":"Tester","step":1}', { started_at: at(1) }),
    toolCall('on', 'w', 'message_agent', 'succeeded', '{"to":"Tester","step":2}', { started_at: at(40.5) }),
  ]
  const work = (step: number, messages: (typeof said)[]) =>
    planWork(
      [shows([row(1, 'inProgress'), row(2)]), ...calls.slice(0, step)],
      [worker('Tester', step, 1, 3, { tool_call_id: 'open', findings: step === 1 ? found : [] })],
      { channelMessages: messages },
    )
  const marks = () =>
    within(panel())
      .getAllByRole('img')
      .map(mark => mark.getAttribute('aria-label'))
  show(work(1, [said]))
  open(1)
  expect(panel()).toHaveTextContent('2 findings: 1 mended, 1 being mended')
  // (It mended one of them itself: it is on the rest.)
  expect(marks()).toEqual(['Being mended', 'Dealt with', 'Being mended'])
  cleanup()
  resetStoreForTests()
  show(work(2, [said, again]))
  open(1)
  expect(panel()).toHaveTextContent('Tester, went on with step 2: 2 findings: 1 mended, 1 looked at again')
  expect(marks()).toEqual(['Noted'])
})

test('all tries including earlier rounds keep their own model, times, files, measure and decision', () => {
  const first = worker('One', 1, 1, 3, { try_round: 1, model_id: 'tiny' })
  const last = worker('Two', 1, 4, 7, { try_round: 2, model_id: 'large' })
  const values = [{ what: 'Search time', before: '1.8 s', now: '0.2 s' }]
  const take = toolCall('t', 'w', 'take_in', 'succeeded', '{"agent":"Two"}', { message_id: 'why' })
  const state = planWork([shows([row(1, 'completed', { why: 'Try both' }), row(2)]), take], [first, last], {
    merges: [
      taken('One', 'discarded', {
        by: 'orchestrator',
        waits: false,
        tried: { round: 1, rounds: 2, values: [{ what: 'Search time', before: '2.4 s', now: '1.8 s' }] },
      }),
      {
        ...taken('Two', 'applied', {
          by: 'orchestrator',
          waits: false,
          tried: {
            round: 2,
            rounds: 2,
            values,
            looked_for: 3,
            misses: [{ number: 2, what: 'Offline', why: 'asks a server' }],
          },
        }),
        decided_at: at(8),
      },
    ],
    fileChanges: [
      fileChange('a', 'w', { agent_id: 'One', path: 'a.py' }),
      fileChange('b', 'w', { agent_id: 'Two', path: 'b.py' }),
    ],
  })
  state.messages.push(assistantMessage('why', 'w', 'It passes both checks.'))
  show(state)
  open(1)
  const ways = panel().querySelectorAll('.step-way')
  expect(ways[0]).toHaveTextContent(/Round 1 of 2.*tiny.*2m 00s.*Search time: 1.8 s.*a.py/)
  expect(ways[0]).not.toHaveTextContent(/things looked for|Taken|b.py/)
  expect(ways[1]).toHaveTextContent(
    /Round 2 of 2.*large.*3m 00s.*Search time: 0.2 s, before 1.8 s.*2 of 3 things.*Not: Offline - asks a server.*Taken by the Orchestrator.*both checks.*b.py/,
  )
  expect(panel()).toHaveTextContent('Two’s work taken in')
  fireEvent.click(button(/a.py/))
  expect(useApp.getState().filesAt.key).toBe('copy:One/a.py')
  // The reason it gave as it took the work in stands whole, as text alone.
  cleanup()
  const why = `in the other, typing a date erased its day <b>and</b> ${'month, '.repeat(20)}the end`
  state.merges[1].taken!.tried!.why = why
  show(state) // (the step is still the one that is open)
  expect(panel().querySelectorAll('.step-way')[1]).toHaveTextContent(`Orchestrator · ${why}`)
  // Sent back later: "round" is said of its ways alone.
  cleanup()
  const later = [shows([row(1, 'inProgress'), row(2)]), shows([row(1, 'completed'), row(2)])]
  show({ ...state, toolCalls: [...state.toolCalls, ...later] })
  expect(panel()).toHaveTextContent('Done · Taken up again')
})

test('a question passed on by the Orchestrator uses the chat’s choices and Submit', async () => {
  const ask = toolCall('a', 'w', 'ask_user', 'running', '{"question":"Guest?"}', { agent_id: 'Coder' })
  show(
    planWork([shows([row(1, 'inProgress'), row(2)]), ask], [worker('Coder', 1, 1)], {
      questions: [question('lead', 'w', { question: 'Guests too?', options: ['Yes', 'No'] })],
    }),
  )
  open(1)
  fireEvent.click(within(panel()).getByRole('radio', { name: 'Yes' }))
  fireEvent.click(button('Submit'))
  await waitFor(() => expect(answer).toHaveBeenCalledWith('lead', 'Yes'))
})

test('an old list without numbers has no map or step links', () => {
  show(planWork([shows([1, 2, 3].map(n => row(n, 'pending', { id: undefined })))]))
  fireEvent.click(screen.getByText(/^Steps ·/))
  expect(screen.getByText('Step 1')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Step 1' })).toBeNull()
  expect(box(1)).toBeNull()
})

test('the panel shows what its agents and the Orchestrator said, and no one else’s talk', () => {
  const said = (from: string, to: string, content: string) =>
    ({
      id: content,
      run_id: 'w',
      from_agent_id: from,
      to_agent_id: to,
      kind: 'message',
      content,
      created_at: at(1),
    }) as ChannelMessage
  show(
    planWork([shows([row(1, 'inProgress'), row(2, 'inProgress')])], [worker('Coder', 1, 1), worker('Tester', 2, 1)], {
      channelMessages: [
        said('lead', 'Coder', 'Use the shop’s prices'),
        { ...said('Coder', 'lead', 'The list is in'), kind: 'report' },
        said('Tester', 'lead', 'Two pages fail'),
      ],
    }),
  )
  open(1)
  expect(panel()).toHaveTextContent(/What was said.*→ Coder.*Use the shop’s prices.*report.*The list is in/)
  expect(panel()).not.toHaveTextContent('Two pages fail')
})
