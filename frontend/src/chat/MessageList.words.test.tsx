/** How a message's words are drawn: an answer's Markdown as it streams, the user's fenced code and their plain words
 *  (split from MessageList.test.tsx, which holds the rest of the chat's list). */
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { agent, assistantMessage, convState, run, toolCall, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'
import { chosenPlan, shortWords } from './planText'

const handlers = {
  onRemoveQueued: vi.fn(),
  onOpenChange: vi.fn(),
  onDecide: vi.fn(),
}

test('a streaming answer updates its Markdown while earlier answers stay visible', () => {
  const state = (text: string) =>
    convState({
      runs: [run('a', 'completed'), run('b')],
      agents: [agent('a', 'completed'), agent('b')],
      messages: [
        userMessage('a', 'First'),
        assistantMessage('old', 'a', '**Earlier**'),
        userMessage('b', 'Next'),
        assistantMessage('new', 'b', text, 'streaming'),
      ],
    })
  const { rerender } = render(<MessageList {...handlers} state={state('**Start')} />)
  const earlier = screen.getByText('Earlier')
  rerender(<MessageList {...handlers} state={state('**Started**')} />)
  expect(screen.getByText('Earlier')).toBe(earlier)
  expect(screen.getByText('Started').tagName).toBe('STRONG')
})

test('what the user says while a turn works stands where it was said, its answer under it, as the turn runs and after', () => {
  const messages = [
    userMessage('r', 'Make the page'),
    assistantMessage('one', 'r', 'I begin with the list.'),
    { ...userMessage('r', 'How is it going'), id: 'asked' },
    assistantMessage('told1', 'r', 'The list is done.'),
    assistantMessage('two', 'r', 'Now the form.'),
    assistantMessage('end', 'r', 'The page is ready.'),
  ]
  for (const status of ['running', 'completed'] as const) {
    const { container, unmount } = render(
      <MessageList
        {...handlers}
        state={convState({ runs: [run('r', status)], agents: [agent('r', status)], messages })}
      />,
    )
    const words = container.textContent!
    const at = ['Make the page', 'How is it going', 'The list is done.', 'The page is ready.'].map(one =>
      words.indexOf(one),
    )
    expect(at, words).toEqual([...at].sort((a, b) => a - b))
    expect(at).not.toContain(-1)
    expect(screen.getByText('How is it going').closest('article.turn')).not.toBeNull()
    expect(screen.getByText('Make the page').closest('article.turn')).toBeNull()
    unmount()
  }
})

test('the user’s fenced code is shown as an answer’s, coloured in its box; the rest of their words stay as written', () => {
  const said = '# not a heading, *not* bold\n```python\ndef greet():\n    return 1\n```\nand after'
  const { container } = render(
    <MessageList
      {...handlers}
      state={convState({ runs: [run('r', 'completed')], messages: [userMessage('r', said)] })}
    />,
  )
  const bubble = container.querySelector('.msg-user .msg-bubble')!
  expect(bubble.querySelector('h1, em')).toBeNull()
  expect(bubble.firstChild).toHaveProperty('nodeValue', '# not a heading, *not* bold')
  expect(bubble.lastChild).toHaveProperty('nodeValue', 'and after')
  const code = bubble.querySelector('pre code.language-python')!
  expect(code.textContent).toBe('def greet():\n    return 1\n')
  expect(code.querySelector('.hljs-keyword')).toHaveTextContent('def')
})

test('three backticks with more after them on the line are inline code, not a fence: the words stay as written', () => {
  const said = '```inline``` is how\nI wrote it\n```'
  const { container } = render(
    <MessageList
      {...handlers}
      state={convState({ runs: [run('r', 'completed')], messages: [userMessage('r', said)] })}
    />,
  )
  const bubble = container.querySelector('.msg-user .msg-bubble')!
  expect(bubble.querySelector('pre')).toBeNull()
  expect(bubble.textContent).toBe(said)
})

test.each(['proposed', 'approved'] as const)('a plan turn, its plan %s: its steps stand once', status => {
  const text = 'You get an export.\n\n1. Add it\n2. Test it'
  const plan = { text, status, model_id: 'big-model', strongest: true }
  render(
    <MessageList
      {...handlers}
      state={convState({
        runs: [run('p', 'completed', { plan_turn: true, plan })],
        messages: [userMessage('p', 'an export'), assistantMessage('m1', 'p', text)],
      })}
    />,
  )
  expect(screen.getByText('You get an export.')).toBeVisible()
  expect(screen.getAllByText('Add it')).toHaveLength(1)
  expect(screen.queryAllByRole('checkbox')).toHaveLength(status === 'proposed' ? 2 : 0)
})

const PLAN = 'You will have a dark page.\n\n1. Add the colours\n2. Try it\n3. Tell me'
const DETAILS = '\n\n## Details\n\n1. theme.ts, https://example.com/a'

test('a design’s message says so, with nothing of where KOLONİ wrote it', () => {
  const wrote = 'KOLONİ wrote it to C:\\shop\\.koloni\\specs\\a.md - the document of this work. Mark each step there.'
  const go = `Go ahead: carry out the approved plan below.\n\n${wrote}\n\nThe approved design:\n${PLAN}`
  const { container } = render(
    <MessageList
      {...handlers}
      state={convState({ runs: [run('r', 'completed')], messages: [userMessage('r', go)] })}
    />,
  )
  const bubble = container.querySelector('.msg-user .msg-bubble')!
  expect(bubble.firstChild).toHaveProperty('nodeValue', 'Approved the design')
  expect(bubble.querySelector('summary')).toHaveTextContent('The design')
  expect(bubble).not.toHaveTextContent('KOLONİ wrote it')
})

test.each([
  ['as it was', PLAN + DETAILS, 'Approved the plan'],
  ['with a step out', chosenPlan(PLAN + DETAILS, ['2. Try it'], []), 'Approved the plan: 2 of 3 steps'],
  ['with one out and one added', chosenPlan(PLAN, ['2. Try it'], ['the phone too']), 'Approved the plan: 3 of 4 steps'],
  ['with one added', chosenPlan(PLAN, [], ['the phone too']), 'Approved the plan'],
])('a plan approved %s: your message says so, the plan folded in it, and Copy has the whole', async (_, plan, said) => {
  const message = userMessage('r', `Go ahead: carry out the approved plan below.\n\nThe approved plan:\n${plan}`)
  const writeText = vi.fn(async () => {})
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
  const { container } = render(
    <MessageList {...handlers} state={convState({ runs: [run('r', 'completed')], messages: [message] })} />,
  )
  const bubble = container.querySelector('.msg-user .msg-bubble')!
  expect(bubble.firstChild).toHaveProperty('nodeValue', said)
  // (the canvas's You box, Recent and a change's heading say the same)
  expect(shortWords(message.content)).toBe(said)
  const folded = bubble.querySelector('details')!
  expect(folded).not.toHaveAttribute('open')
  expect(folded).toHaveTextContent('Add the colours')
  expect(bubble.children).toHaveLength(1) // (no chips of the plan's links)
  await userEvent.click(screen.getByRole('button', { name: /^Copy · |^Copy, show/ }))
  await userEvent.click(screen.getByRole('menuitem', { name: 'Copy' }))
  expect(writeText).toHaveBeenCalledWith(message.content)
})

test('an answer written in the step that kept a sentence stays the answer: only the steps before it fold, and Copy has it whole', async () => {
  const writeText = vi.fn().mockResolvedValue(undefined)
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
  const state = convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed')],
    messages: [
      userMessage('r', 'look at a.py'),
      assistantMessage('m', 'r', 'I read it first.'),
      assistantMessage('m2', 'r', 'It greets twice.'),
      assistantMessage('m3', 'r', 'I noted that.'),
    ],
    toolCalls: [
      toolCall('1', 'r', 'read_file', 'succeeded', '{"path":"a.py"}', { message_id: 'm' }),
      toolCall('2', 'r', 'remember', 'succeeded', '{"text":"it greets twice"}', { message_id: 'm2' }),
    ],
  })
  const { container } = render(<MessageList {...handlers} state={state} />)
  const fold = container.querySelector('details.turn-steps') as HTMLElement
  expect(fold.querySelector('summary')).toHaveTextContent(/^Completed 2 steps/)
  for (const words of ['It greets twice.', 'I noted that.']) {
    expect(fold).not.toContainElement(screen.getByText(words))
    expect(screen.getByText(words).closest('.msg-assistant')).toHaveClass('msg-answer')
  }
  await userEvent.click(screen.getByRole('button', { name: 'Copy' }))
  expect(writeText).toHaveBeenCalledWith('It greets twice.\n\nI noted that.')
})

test('an answer given while the work went on stays in sight, under its quote, once the turn is over', () => {
  const { container } = render(
    <MessageList
      {...handlers}
      state={convState({
        runs: [run('r', 'completed')],
        agents: [agent('r', 'completed')],
        messages: [
          userMessage('r', 'Build it'),
          assistantMessage('m1', 'r', 'I look first.'),
          assistantMessage('told1', 'r', '> where is it kept\n\nIn one file.'),
          assistantMessage('m2', 'r', 'Now the tests.'),
          assistantMessage('m3', 'r', 'It is done, and here is how to open it.'),
        ],
      })}
    />,
  )
  const fold = screen.getByText(/^Completed 2 steps/).closest('details')!
  expect(fold).not.toHaveTextContent('In one file.')
  expect(screen.getByText('In one file.')).toBeVisible()
  expect(container.querySelector('.msg-assistant blockquote')).toHaveTextContent('where is it kept')
})
