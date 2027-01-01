import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { Question, Role } from '../api/types'
import { QuestionCard } from '../agents/QuestionCard'
import { resetStoreForTests, useApp } from '../state/store'
import { convState } from '../test-fixtures'
import { bestArgs, bestWrong } from './bestWay'
import { Composer } from './Composer'

afterEach(() => resetStoreForTests())

// --- V1: what a message asks for --------------------------------------------------------------------------------------

test('bestArgs reads /best, any case, a number after it as the user’s own; none for other text', () => {
  expect(bestArgs('/best fix the login form')).toEqual({ most: null })
  expect(bestArgs('  /BEST 3 fix it')).toEqual({ most: 3 })
  expect(bestArgs('/Best')).toEqual({ most: null })
  expect(bestArgs('/best 7 x')).toEqual({ most: 7 }) // (said, never sent: below)
  for (const plain of ['try the best three', 'fix it /best 3', '/bestx 3', '/compare x', '/evolve x'])
    expect(bestArgs(plain)).toBeNull()
})

test('a number outside 2 to 5, above Settings’ number, or no task is said; Settings not read: the server holds the bound', () => {
  expect(bestWrong('/best 7 x', 5)).toBe('/best takes 2 to 5 - not 7')
  expect(bestWrong('/BEST 1 x', 5)).toBe('/best takes 2 to 5 - not 1')
  expect(bestWrong('/best 4 x', 3)).toBe('You asked for 4: Settings › Limits and money allows 3 - change it there')
  expect(bestWrong('/best 4 x', null)).toBeNull()
  expect(bestWrong('/best 3 x', 3)).toBeNull()
  expect(bestWrong('/best fix it', 3)).toBeNull()
  // A number right after the command is how many: the rest is the task - none, and it is said.
  expect(bestWrong('/best 3', 3)).toBe('Write the task after /best')
  expect(bestWrong('/Best  ', 3)).toBe('Write the task after /best')
  expect(bestWrong('/best 3', 3, 1)).toBeNull() // (a file added says what to do)
  expect(bestWrong('/best 3 buttons overlap', 3)).toBeNull()
  expect(bestWrong('fix it', 3)).toBeNull()
})

// --- V2 / V3: the box ------------------------------------------------------------------------------------------------

const props = {
  running: false,
  permissionMode: 'full_auto' as const,
  onStop: vi.fn(),
  onPermissionMode: vi.fn(),
  best: { off: null, most: 4, rounds: 5 },
}
const hint = (name: string) =>
  within(screen.getByRole('listbox', { name: 'Commands' })).getByRole('option', { name: new RegExp(`^/${name}`) })

test('/best is offered with Settings’ numbers and fills the box; with Plan first on it says plans; off with why where it cannot run', async () => {
  const { rerender } = render(<Composer {...props} onSend={vi.fn()} />)
  const box = screen.getByRole('textbox', { name: 'Message' })
  await userEvent.type(box, '/be')
  expect(hint('best')).toHaveTextContent(
    'Several agents do the job side by side and the best is kept. For taste, or where several ways could be good: it takes longer and uses more of your plan (at most 4 ways, 5 rounds - Settings › Limits and money)',
  )
  rerender(<Composer {...props} onSend={vi.fn()} planFirst="plan" />)
  expect(hint('best')).toHaveTextContent(
    'Several plans side by side, one proposed. For taste or several good ways: slower, costs more (at most 4 - Settings',
  )
  await userEvent.type(box, '{Enter}')
  expect(box).toHaveValue('/best ')
  rerender(<Composer {...props} onSend={vi.fn()} best={{ off: 'no folder here', most: 3, rounds: 4 }} />)
  await userEvent.clear(box)
  await userEvent.type(box, '/be')
  expect(hint('best')).toHaveTextContent('no folder here')
  expect(hint('best')).toHaveAttribute('aria-disabled', 'true')
})

test('a message starting /best 3 is sent as typed, never into the turn at work; a number it may not have is said, nothing sent', async () => {
  const onSend = vi.fn().mockResolvedValue(undefined)
  render(<Composer {...props} onSend={onSend} running />)
  const box = screen.getByRole('textbox', { name: 'Message' })
  await userEvent.type(box, '/best 6 fix it{Escape}{Enter}')
  expect(screen.getByRole('alert')).toHaveTextContent('/best takes 2 to 5 - not 6')
  expect(onSend).not.toHaveBeenCalled()
  await userEvent.clear(box)
  await userEvent.type(box, '/best 3 fix it{Escape}{Enter}')
  // (running: Enter would send it now - a wish goes After this turn: its own turn)
  expect(onSend).toHaveBeenCalledWith('/best 3 fix it', false)
  await userEvent.type(box, 'and this too{Enter}')
  expect(onSend).toHaveBeenLastCalledWith('and this too', false, undefined, undefined, true)
})

test('the page sends the wish as its field only for /best - read from the text here, never by the server', async () => {
  const send = vi.fn().mockResolvedValue(null)
  useApp.setState({ send, conv: convState(), projectId: 'p' })
  const { ChatPanel } = await import('./ChatPanel')
  render(<ChatPanel />)
  const box = screen.getByLabelText('Message')
  await userEvent.type(box, '/best 2 make it fast{Enter}')
  expect(send.mock.calls[0][0]).toBe('/best 2 make it fast')
  expect(send.mock.calls[0][1].best).toEqual({ most: 2 })
  await userEvent.type(box, 'try the best three{Enter}')
  expect(send.mock.calls[1][1]).not.toHaveProperty('best')
})

test('an old chat’s Ready card of a message’s Candidates still offers Ask for changes', () => {
  const ready = {
    id: 'q',
    run_id: 'r',
    agent_id: 'r',
    question: 'Ready for you: Candidates (Candidates): ready. Take the work into the project?',
    options: ['Take in', 'Ask for changes'],
    leave: true,
    status: 'pending',
  } as unknown as Question
  useApp.setState({ conv: convState() })
  render(<QuestionCard question={ready} onAnswer={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Take in' })).toBeVisible()
  expect(screen.getByRole('button', { name: 'Ask for changes' })).toBeVisible()
})

test('the menu: no number before Settings are read', async () => {
  const lead = { id: 'Lead', name: 'Lead', tools: ['spawn_agent'] } as unknown as Role
  const chat = convState()
  chat.conversation = { ...chat.conversation, project_id: 'p' }
  useApp.setState({ conv: chat, projectId: 'p', roles: [lead] })
  const { ChatPanel } = await import('./ChatPanel')
  render(<ChatPanel />)
  const box = screen.getByLabelText('Message')
  await userEvent.type(box, '/be')
  expect(hint('best')).toHaveTextContent('Settings › Limits and money says how many at most')
  expect(hint('best')).not.toHaveTextContent(/at most \d/)
})

test('a /best message the server refuses (a chat with no folder) is said over the box and kept in it', async () => {
  const send = vi
    .fn()
    .mockRejectedValue(new ApiError(422, 'Best way needs a project folder: each way is done in a copy of it'))
  useApp.setState({ send, conv: convState(), projectId: 'p' })
  const { ChatPanel } = await import('./ChatPanel')
  render(<ChatPanel />)
  const box = screen.getByLabelText('Message')
  await userEvent.type(box, '/best fix it{Enter}')
  expect(await screen.findByText('Best way needs a project folder: each way is done in a copy of it')).toBeVisible()
  expect(box).toHaveValue('/best fix it')
})
