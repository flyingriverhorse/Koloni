/** How a message's words are drawn: an answer's Markdown as it streams, the user's fenced code and their plain words
 *  (split from MessageList.test.tsx, which holds the rest of the chat's list). */
import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { agent, assistantMessage, convState, run, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'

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
