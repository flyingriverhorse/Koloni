import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { Question, Role } from '../api/types'
import { QuestionCard } from '../agents/QuestionCard'
import { resetStoreForTests, useApp } from '../state/store'
import { convState } from '../test-fixtures'
import { candidatesArgs, candidatesWrong } from './candidates'
import { Composer } from './Composer'

afterEach(() => resetStoreForTests())

// --- V1: what a message asks for --------------------------------------------------------------------------------------

test('candidatesArgs reads /candidates and /evolve, any case, a number after them as the user’s own; none for other text', () => {
  expect(candidatesArgs('/candidates fix the login form')).toEqual({ kind: 'candidates', most: null })
  expect(candidatesArgs('/candidates 3 fix it')).toEqual({ kind: 'candidates', most: 3 })
  expect(candidatesArgs('  /EVOLVE 4 make it fast')).toEqual({ kind: 'evolve', most: 4 })
  expect(candidatesArgs('/Evolve')).toEqual({ kind: 'evolve', most: null })
  expect(candidatesArgs('/candidates 7 x')).toEqual({ kind: 'candidates', most: 7 }) // (said, never sent: below)
  for (const plain of ['try three candidates', 'fix it /candidates 3', '/candidatesx 3', '/compare x', '/evolved x'])
    expect(candidatesArgs(plain)).toBeNull()
})

test('a number outside 2 to 5, above Settings’ Candidates at most, or no task is said; Settings not read: the server holds the bound', () => {
  expect(candidatesWrong('/candidates 7 x', 5)).toBe('/candidates takes 2 to 5 - not 7')
  expect(candidatesWrong('/evolve 1 x', 5)).toBe('/evolve takes 2 to 5 - not 1')
  expect(candidatesWrong('/candidates 4 x', 3)).toBe(
    'You asked for 4: Settings › Limits and money allows 3 - change it there',
  )
  expect(candidatesWrong('/candidates 4 x', null)).toBeNull()
  expect(candidatesWrong('/candidates 3 x', 3)).toBeNull()
  expect(candidatesWrong('/candidates fix it', 3)).toBeNull()
  // A number right after the command is how many: the rest is the task - none, and it is said.
  expect(candidatesWrong('/candidates 3', 3)).toBe('Write the task after /candidates')
  expect(candidatesWrong('/Evolve  ', 3)).toBe('Write the task after /evolve')
  expect(candidatesWrong('/candidates 3', 3, 1)).toBeNull() // (a file added says what to do)
  expect(candidatesWrong('/candidates 3 buttons overlap', 3)).toBeNull()
  expect(candidatesWrong('fix it', 3)).toBeNull()
})

// --- V2 / V3: the box ------------------------------------------------------------------------------------------------

const props = {
  running: false,
  permissionMode: 'full_auto' as const,
  onStop: vi.fn(),
  onPermissionMode: vi.fn(),
  candidates: { off: null, most: 4, rounds: 5 },
}
const hint = (name: string) =>
  within(screen.getByRole('listbox', { name: 'Commands' })).getByRole('option', { name: new RegExp(`^/${name}`) })

test('/candidates and /evolve are offered with Settings’ numbers and fill the box; off with why in a closed chat or where they cannot run', async () => {
  const { rerender } = render(<Composer {...props} onSend={vi.fn()} planFirst="plan" />)
  const box = screen.getByRole('textbox', { name: 'Message' })
  await userEvent.type(box, '/')
  expect(hint('candidates')).toHaveTextContent(
    'Try it several ways - the Orchestrator picks the role and the models; the best one goes on (each is an agent run; at most 4 - Settings › Limits and money); not planned first, even with Plan first on',
  )
  expect(hint('evolve')).toHaveTextContent('Try it several ways, round after round, up to 5 rounds')
  await userEvent.type(box, 'evo{Enter}')
  expect(box).toHaveValue('/evolve ')
  rerender(<Composer {...props} onSend={vi.fn()} candidates={{ off: 'no folder here', most: 3, rounds: 4 }} />)
  await userEvent.clear(box)
  await userEvent.type(box, '/cand')
  expect(hint('candidates')).toHaveTextContent('no folder here')
  expect(hint('candidates')).toHaveAttribute('aria-disabled', 'true')
})

test('a message starting /candidates 3 is sent as typed, never into the turn at work; a number it may not have is said, nothing sent', async () => {
  const onSend = vi.fn().mockResolvedValue(undefined)
  render(<Composer {...props} onSend={onSend} running />)
  const box = screen.getByRole('textbox', { name: 'Message' })
  await userEvent.type(box, '/candidates 6 fix it{Escape}{Enter}')
  expect(screen.getByRole('alert')).toHaveTextContent('/candidates takes 2 to 5 - not 6')
  expect(onSend).not.toHaveBeenCalled()
  await userEvent.clear(box)
  await userEvent.type(box, '/candidates 3 fix it{Escape}{Enter}')
  // (running: Enter would send it now - a wish goes After this turn: its own turn)
  expect(onSend).toHaveBeenCalledWith('/candidates 3 fix it', false)
  await userEvent.type(box, 'and this too{Enter}')
  expect(onSend).toHaveBeenLastCalledWith('and this too', false, undefined, undefined, true)
})

test('the page sends the wish as its field only for /candidates or /evolve - read from the text here, never by the server', async () => {
  const send = vi.fn().mockResolvedValue(null)
  useApp.setState({ send, conv: convState(), projectId: 'p' })
  const { ChatPanel } = await import('./ChatPanel')
  render(<ChatPanel />)
  const box = screen.getByLabelText('Message')
  await userEvent.type(box, '/evolve 2 make it fast{Enter}')
  expect(send.mock.calls[0][0]).toBe('/evolve 2 make it fast')
  expect(send.mock.calls[0][1].candidates).toEqual({ kind: 'evolve', most: 2 })
  await userEvent.type(box, 'try three candidates{Enter}')
  expect(send.mock.calls[1][1]).not.toHaveProperty('candidates')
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

test('More and the menu: no number before Settings are read; Candidates and Evolve offered', async () => {
  const lead = { id: 'Lead', name: 'Lead', tools: ['spawn_agent'] } as unknown as Role
  const chat = convState()
  chat.conversation = { ...chat.conversation, project_id: 'p' }
  useApp.setState({ conv: chat, projectId: 'p', roles: [lead] })
  const { ChatPanel } = await import('./ChatPanel')
  render(<ChatPanel />)
  await userEvent.click(screen.getByRole('button', { name: 'More' }))
  for (const name of ['Candidates', 'Evolve']) {
    expect(screen.getByRole('button', { name })).toBeEnabled()
    expect(screen.getByRole('button', { name })).not.toHaveAttribute('title', expect.stringMatching(/leads/))
  }
  const box = screen.getByLabelText('Message')
  await userEvent.type(box, '/cand')
  expect(hint('candidates')).toHaveTextContent('Settings › Limits and money says how many at most')
  expect(hint('candidates')).not.toHaveTextContent(/at most \d/)
})

test('a /candidates message the server refuses (a chat with no folder) is said over the box and kept in it', async () => {
  const send = vi
    .fn()
    .mockRejectedValue(new ApiError(422, 'Candidates need a project folder: each works in a copy of it'))
  useApp.setState({ send, conv: convState(), projectId: 'p' })
  const { ChatPanel } = await import('./ChatPanel')
  render(<ChatPanel />)
  const box = screen.getByLabelText('Message')
  await userEvent.type(box, '/candidates fix it{Enter}')
  expect(await screen.findByText('Candidates need a project folder: each works in a copy of it')).toBeVisible()
  expect(box).toHaveValue('/candidates fix it')
})
