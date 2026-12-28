import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { convState, run, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'

const handlers = {
  onRemoveQueued: vi.fn(),
  onOpenChange: vi.fn(),
  onDecide: vi.fn(),
}

test('scrolled up, a button jumps back to the latest and then goes away', async () => {
  const messages = [userMessage('a', 'make a'), userMessage('b', 'make b')]
  const { container } = render(
    <MessageList {...handlers} state={convState({ runs: [run('a', 'completed'), run('b', 'completed')], messages })} />,
  )
  const list = container.querySelector('.msg-list') as HTMLDivElement
  Object.defineProperties(list, { scrollHeight: { value: 1000 }, clientHeight: { value: 300 } })
  expect(screen.queryByRole('button', { name: 'Jump to the latest' })).not.toBeInTheDocument()
  list.scrollTop = 700 // (its end)
  fireEvent.scroll(list)
  list.scrollTop = 100
  fireEvent.scroll(list)
  const jump = screen.getByRole('button', { name: 'Jump to the latest' })
  list.scrollTo = vi.fn()
  await userEvent.click(jump)
  expect(list.scrollTo).toHaveBeenCalledWith(expect.objectContaining({ top: 1000 }))
  expect(screen.queryByRole('button', { name: 'Jump to the latest' })).not.toBeInTheDocument()
})

test('a scroll of our own that comes as the box grows does not let go of the latest', () => {
  const state = convState({ runs: [run('a', 'completed')], messages: [userMessage('a', 'make a')] })
  const { container, rerender } = render(<MessageList {...handlers} state={state} />)
  const list = container.querySelector('.msg-list') as HTMLDivElement
  const sized = (clientHeight: number) =>
    Object.defineProperties(list, {
      scrollHeight: { value: 1000, configurable: true },
      clientHeight: { value: clientHeight, configurable: true },
    })
  sized(300)
  list.scrollTop = 700
  fireEvent.scroll(list)
  sized(258)
  fireEvent.scroll(list)
  expect(screen.queryByRole('button', { name: 'Jump to the latest' })).not.toBeInTheDocument()
  rerender(<MessageList {...handlers} state={{ ...state }} />)
  expect(list.scrollTop).toBe(1000)
})
