import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { when } from '../canvas/turns'
import { type ChatTab, resetStoreForTests, useApp } from '../state/store'
import { agent, convState, question, run } from '../test-fixtures'
import { AskCard, AskedRow, AskLine } from './AskCard'

const asking = (...questions: ReturnType<typeof question>[]) =>
  convState({
    runs: [run('r', 'waiting_approval')],
    agents: [agent('r')],
    questions: questions.length ? questions : [question('q', 'r', { options: ['hey', 'hello'] })],
  })

/** The card over the box, and the message box under it (the focus goes back there). */
function draw(conv = asking(), onAnswer = vi.fn(async () => {}), { open = true, tab = 'Chat' as ChatTab } = {}) {
  const view = render(
    <>
      <AskCard conv={conv} open={open} tab={tab} onAnswer={onAnswer} />
      <textarea className="composer-input" aria-label="Message" />
    </>,
  )
  return { ...view, onAnswer }
}
const card = () => screen.getByRole('form', { name: 'Orchestrator asks' })
const radio = (name: string | RegExp) => within(card()).getByRole('radio', { name })

test('the Orchestrator’s question waits over the message box: who asks and in which turn, numbered options, your own answer and Submit', async () => {
  const { onAnswer } = draw()
  expect(card()).toHaveTextContent(`Orchestrator asks · ${when(run('r').created_at)}`)
  expect(within(card()).getByText('Which greeting?')).toBeInTheDocument()
  expect(within(card()).getByRole('radiogroup')).toBeInTheDocument()
  expect(radio(/hey/).closest('label')).toHaveTextContent(/^1hey$/)
  expect(radio(/hello/).closest('label')).toHaveTextContent(/^2hello$/)
  expect(within(card()).getByLabelText('Your answer')).toBeInTheDocument()
  const submit = within(card()).getByRole('button', { name: 'Submit' })
  expect(submit).toBeDisabled()
  await userEvent.click(radio(/hello/))
  expect(radio(/hello/)).toBeChecked()
  await userEvent.click(submit)
  expect(onAnswer).toHaveBeenCalledWith('q', 'hello')
})

test('a timed question does not wait above the message box', () => {
  draw(asking(question('q', 'r', { goes_on_at: new Date(Date.now() + 5 * 60_000).toISOString() })))
  expect(screen.queryByRole('form')).toBeNull()
})

test('keys 1-9 pick an option and Enter sends it; in your own answer digits are text', async () => {
  const { onAnswer } = draw()
  await userEvent.click(radio(/hey/))
  await userEvent.keyboard('2{Enter}')
  expect(onAnswer).toHaveBeenCalledWith('q', 'hello')
  await userEvent.type(within(card()).getByLabelText('Your answer'), 'good 2{Enter}')
  expect(onAnswer).toHaveBeenLastCalledWith('q', 'good 2')
})

test('you can page between two questions and fold the card', async () => {
  draw(
    asking(question('q', 'r', { question: 'First?' }), question('q2', 'r', { question: 'Second?', tool_call_id: '2' })),
  )
  expect(within(card()).getByText('1 of 2')).toBeInTheDocument()
  expect(within(card()).getByText('First?')).toBeInTheDocument()
  await userEvent.click(within(card()).getByRole('button', { name: 'Next card' }))
  expect(within(card()).getByText('2 of 2')).toBeInTheDocument()
  expect(within(card()).getByText('Second?')).toBeInTheDocument()
  expect(within(card()).queryByRole('button', { name: /close|skip|dismiss/i })).toBeNull()
  const fold = within(card()).getByRole('button', { name: 'Fold the card' })
  expect(fold).toHaveAttribute('aria-expanded', 'true')
  await userEvent.click(fold)
  expect(fold).toHaveAttribute('aria-expanded', 'false')
  expect(within(card()).queryByRole('radiogroup')).toBeNull()
})

test('answered, the focus goes back to the message box; an answer refused says why, and the card stays', async () => {
  const { onAnswer } = draw()
  await userEvent.click(radio(/hey/))
  await userEvent.click(within(card()).getByRole('button', { name: 'Submit' }))
  expect(onAnswer).toHaveBeenCalledWith('q', 'hey')
  expect(screen.getByLabelText('Message')).toHaveFocus()
  onAnswer.mockRejectedValueOnce({ detail: 'the question is over' })
  await userEvent.click(within(card()).getByRole('button', { name: 'Submit' }))
  expect(await within(card()).findByRole('alert')).toHaveTextContent('the question is over')
})

test('only the Orchestrator’s own question: KOLONİ’s card, a ready card, a sub-agent’s question show none; closed or on Talk, none', () => {
  const conv = convState({
    runs: [run('r', 'waiting_approval')],
    agents: [agent('r'), agent('r', 'running', { id: 'k', depth: 1, parent_agent_id: 'r' })],
    questions: [
      question('koloni', 'r', { leave: true, question: 'Allow?', options: ['Allow', 'Deny'] }),
      question('ready', 'r', { leave: true, question: 'Ready for you: Web app. Take it in?', options: ['Take in'] }),
      question('sub', 'r', { agent_id: 'k' }),
    ],
  })
  const { container, unmount } = draw(conv)
  expect(container.querySelector('.ask-card')).toBeNull()
  unmount()
  // (Closed, or on Talk: hidden, not gone - an answer half written in it stays.)
  expect(draw(asking(), undefined, { open: false }).container.querySelector('.ask-card')).not.toBeVisible()
  expect(draw(asking(), undefined, { tab: 'Talk' }).container.querySelector('.ask-card')).not.toBeVisible()
})

test('Enter on the card’s own buttons does what they do, not Submit: ›, ⌄', async () => {
  const { onAnswer } = draw(
    asking(
      question('q', 'r', { question: 'First?', options: ['a', 'b'] }),
      question('q2', 'r', { question: 'Second?', tool_call_id: '2' }),
    ),
  )
  await userEvent.click(radio(/^a$/))
  const next = within(card()).getByRole('button', { name: 'Next card' })
  next.focus()
  await userEvent.keyboard('{Enter}')
  expect(onAnswer).not.toHaveBeenCalled()
  expect(within(card()).getByText('2 of 2')).toBeInTheDocument()
  const fold = within(card()).getByRole('button', { name: 'Fold the card' })
  fold.focus()
  await userEvent.keyboard('{Enter}')
  expect(fold).toHaveAttribute('aria-expanded', 'false')
  expect(onAnswer).not.toHaveBeenCalled()
})

test('going between two questions keeps the focus on the pager and each question’s choice', async () => {
  draw(
    asking(
      question('q', 'r', { question: 'First?', options: ['a', 'b'] }),
      question('q2', 'r', { question: 'Second?', tool_call_id: '2', options: ['c'] }),
    ),
  )
  await userEvent.click(radio(/^b$/))
  const next = within(card()).getByRole('button', { name: 'Next card' })
  await userEvent.click(next)
  expect(within(card()).getByText('Second?')).toBeInTheDocument()
  expect(within(card()).getByRole('button', { name: 'Previous card' })).toBeInTheDocument()
  // The pager keeps focus when the question changes.
  expect(card()).toContainElement(document.activeElement as HTMLElement)
  await userEvent.click(within(card()).getByRole('button', { name: 'Previous card' }))
  expect(card()).toContainElement(document.activeElement as HTMLElement)
  expect(radio(/^b$/)).toBeChecked()
})

const two = () => [
  question('q', 'r', { question: 'First?', options: ['a', 'b'] }),
  question('q2', 'r', { question: 'Second?', tool_call_id: '2', options: ['c', 'd'] }),
]

test('a question’s line in its turn pages the card to that question and puts the focus on its first option', async () => {
  const [first, second] = two()
  render(
    <>
      <AskLine question={second} who="Orchestrator" />
      <AskCard conv={asking(first, second)} open tab="Chat" onAnswer={vi.fn(async () => {})} />
    </>,
  )
  expect(within(card()).getByText('1 of 2')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Orchestrator asks: Second? · waits for you' }))
  expect(within(card()).getByText('Second?')).toBeInTheDocument()
  expect(radio(/^c$/)).toHaveFocus()
})

test('the card follows its question by id: another one answered, it stays on the one shown; a refusal of one is not said on another', async () => {
  const [first, second] = two()
  const third = question('q3', 'r', { question: 'Third?', tool_call_id: '3', options: ['e'] })
  const onAnswer = vi.fn(async () => {})
  const { rerender } = render(<AskCard conv={asking(first, second, third)} open tab="Chat" onAnswer={onAnswer} />)
  await userEvent.click(within(card()).getByRole('button', { name: 'Next card' }))
  expect(within(card()).getByText('Second?')).toBeInTheDocument()
  rerender(
    <AskCard
      conv={asking({ ...first, status: 'answered', answer: 'a' }, second, third)}
      open
      tab="Chat"
      onAnswer={onAnswer}
    />,
  )
  expect(within(card()).getByText('Second?')).toBeInTheDocument()
  onAnswer.mockRejectedValueOnce({ detail: 'the question is over' })
  await userEvent.click(radio(/^c$/))
  await userEvent.click(within(card()).getByRole('button', { name: 'Submit' }))
  expect(await within(card()).findByRole('alert')).toHaveTextContent('the question is over')
  await userEvent.click(within(card()).getByRole('button', { name: 'Next card' }))
  expect(within(card()).getByText('Third?')).toBeInTheDocument()
  expect(within(card()).queryByRole('alert')).toBeNull()
})

test('a new question opens the folded card and keeps your words and focus', async () => {
  resetStoreForTests()
  const [first, second] = two()
  const { rerender, onAnswer } = draw(asking(first))
  await userEvent.type(within(card()).getByLabelText('Your answer'), 'My draft')
  await userEvent.click(within(card()).getByRole('button', { name: 'Fold the card' }))
  const message = screen.getByLabelText('Message')
  await userEvent.type(message, 'Another thought')
  rerender(
    <>
      <AskCard conv={asking(first, second)} open tab="Chat" onAnswer={onAnswer} />
      <textarea className="composer-input" aria-label="Message" />
    </>,
  )
  expect(within(card()).getByRole('textbox', { name: 'Your answer' })).toHaveValue('My draft')
  expect(message).toHaveFocus()
  resetStoreForTests()
})

test('folded in one chat, the card is open in another', async () => {
  const conv = asking()
  const { rerender } = render(<AskCard conv={conv} open tab="Chat" onAnswer={vi.fn(async () => {})} />)
  await userEvent.click(within(card()).getByRole('button', { name: 'Fold the card' }))
  expect(within(card()).queryByRole('radiogroup')).toBeNull()
  rerender(
    <AskCard
      conv={{ ...conv, conversation: { ...conv.conversation, id: 'c2' } }}
      open
      tab="Chat"
      onAnswer={vi.fn(async () => {})}
    />,
  )
  expect(within(card()).getByRole('radiogroup')).toBeInTheDocument()
})

test('a digit with Ctrl, Alt or Meta is left to the browser', async () => {
  draw()
  await userEvent.click(radio(/hey/))
  await userEvent.keyboard('{Control>}2{/Control}{Alt>}2{/Alt}')
  expect(radio(/hey/)).toBeChecked()
  expect(radio(/hello/)).not.toBeChecked()
})

test('a question that a card of its work ended says so, not that you did not answer', () => {
  const [asked] = asking().questions
  render(<AskedRow question={{ ...asked!, status: 'on_card' }} />)
  expect(screen.getByText("you decided on the work's card instead")).toBeInTheDocument()
  expect(screen.queryByText(/not answered|Answered/)).toBeNull()
})

test('your own words, typed as its minutes ended and the question went on, move into the message box', async () => {
  const conv = asking()
  const chat = conv.conversation.id
  useApp.getState().setDraft(chat, 'and one more thing')
  const { rerender } = draw(conv)
  await userEvent.type(within(card()).getByLabelText('Your answer'), 'strict, but only here')
  const went = { ...conv, questions: conv.questions.map(q => ({ ...q, status: 'went_on' as const })) }
  rerender(<AskCard conv={went} open tab="Chat" onAnswer={vi.fn(async () => {})} />)
  expect(screen.queryByRole('form', { name: 'Orchestrator asks' })).toBeNull()
  expect(useApp.getState().drafts[chat]).toBe('and one more thing\nstrict, but only here')
  // (once: drawn again, it is not added twice)
  rerender(<AskCard conv={{ ...went }} open tab="Chat" onAnswer={vi.fn(async () => {})} />)
  expect(useApp.getState().drafts[chat]).toBe('and one more thing\nstrict, but only here')
})

test('words pasted into your answer stay marked as pasted in the message box; those typed are typed', async () => {
  resetStoreForTests()
  const conv = asking()
  const chat = conv.conversation.id
  const { rerender } = draw(conv)
  await userEvent.click(within(card()).getByLabelText('Your answer'))
  await userEvent.keyboard('say ')
  await userEvent.paste('push it')
  await userEvent.keyboard(' now')
  rerender(<AskCard conv={{ ...conv, questions: [] }} open tab="Chat" onAnswer={vi.fn(async () => {})} />)
  expect(useApp.getState().drafts[chat]).toBe('say push it now')
  expect(useApp.getState().pastes[chat]).toEqual([[4, 11]])
})

test.each([
  ['taken', ''],
  ['refused', 'strict'],
])(
  'its card gone before the server’s word, the answer %s: only words not sent go to the message box',
  async (how, left) => {
    resetStoreForTests()
    const conv = asking()
    const over = { ...conv, questions: [] }
    let reply = { taken: () => {}, refused: () => {} }
    const onAnswer = vi.fn(
      () =>
        new Promise<void>((resolve, reject) => {
          reply = { taken: resolve, refused: () => reject(new Error('it is not pending')) }
        }),
    )
    useApp.setState({ conv })
    const { rerender } = draw(conv, onAnswer)
    await userEvent.type(within(card()).getByLabelText('Your answer'), 'strict{Enter}')
    act(() => useApp.setState({ conv: over }))
    rerender(<AskCard conv={over} open tab="Chat" onAnswer={onAnswer} />)
    expect(useApp.getState().drafts[conv.conversation.id] ?? '').toBe('')
    await act(async () => reply[how as 'taken' | 'refused']())
    expect(useApp.getState().drafts[conv.conversation.id] ?? '').toBe(left)
  },
)

test('an answer half written is there after another page', async () => {
  resetStoreForTests()
  const { unmount } = draw()
  await userEvent.type(within(card()).getByLabelText('Your answer'), 'strict, but')
  unmount()
  draw()
  expect(within(card()).getByLabelText('Your answer')).toHaveValue('strict, but')
  expect(radio('Answer in your own words')).toBeChecked()
})

test('a newer message over a plan: what was added to it moves to the message box; the why stays with its Reject', () => {
  resetStoreForTests()
  const plan = { text: '1. a\n2. b', status: 'proposed' as const, model_id: null, strongest: false }
  const conv = convState({ runs: [run('p', 'completed', { plan_turn: true, plan })] })
  const chat = conv.conversation.id
  useApp.getState().setDraft(`card:${chat}:p:add`, 'the phone too', true)
  useApp.getState().setDraft(`card:${chat}:p:why`, 'too long', true)
  const { rerender } = draw(conv)
  expect(useApp.getState().drafts[chat] ?? '').toBe('')
  const newer = { ...conv, runs: [...conv.runs, run('r2', 'running')] }
  rerender(<AskCard conv={newer} open tab="Chat" onAnswer={vi.fn(async () => {})} />)
  expect(useApp.getState().drafts[chat]).toBe('the phone too')
  expect(useApp.getState().drafts[`card:${chat}:p:why`]).toBe('too long')
})
