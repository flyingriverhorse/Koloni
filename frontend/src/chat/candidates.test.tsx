import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { ChatTeam, ChatTeamState, Question } from '../api/types'
import { QuestionCard } from '../agents/QuestionCard'
import { canStop } from '../canvas/agentStop'
import { resetStoreForTests, useApp } from '../state/store'
import { agent, convState, run, toolCall } from '../test-fixtures'
import { CANDIDATES_TEAM, candidatesArgs, candidatesLine, candidatesOf, candidatesWrong } from './candidates'
import { Composer } from './Composer'
import { statusOf } from './statusLine'

afterEach(() => resetStoreForTests())

const step = (over = {}) => ({
  id: 'try',
  name: 'Try it 3 ways',
  state: 'now',
  round: 0,
  draws: { Coder: 3 },
  best: null,
  ...over,
})
const drawn = (over: Partial<ChatTeamState> = {}): ChatTeamState =>
  ({
    run_id: 'r',
    team: 'Candidates',
    recipe: 'Candidates',
    status: 'running',
    why: null,
    steps: [step()],
    agents: ['coder'],
    ended_ready: false,
    passes: [],
    ...over,
  }) as unknown as ChatTeamState
const entry = (state: ChatTeamState): ChatTeam =>
  ({ team_id: CANDIDATES_TEAM, recipe_id: null, no_recipe: false, picked_by: 'user', why: null, state }) as ChatTeam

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

test('a number outside 2 to 5, or above Settings’ Candidates at most, is said; none or one within, nothing', () => {
  expect(candidatesWrong({ kind: 'candidates', most: 7 }, 5)).toBe('/candidates takes 2 to 5 - not 7')
  expect(candidatesWrong({ kind: 'evolve', most: 1 }, 5)).toBe('/evolve takes 2 to 5 - not 1')
  expect(candidatesWrong({ kind: 'candidates', most: 4 }, 3)).toBe(
    'You asked for 4: Settings › Limits and money allows 3 - change it there',
  )
  expect(candidatesWrong({ kind: 'candidates', most: 3 }, 3)).toBeNull()
  expect(candidatesWrong({ kind: 'candidates', most: null }, 3)).toBeNull()
  expect(candidatesWrong(null, 3)).toBeNull()
})

// --- V2 / V3: the box ------------------------------------------------------------------------------------------------

const props = {
  running: false,
  permissionMode: 'ask' as const,
  onStop: vi.fn(),
  onPermissionMode: vi.fn(),
  candidates: { off: null, most: 4, rounds: 5 },
}
const hint = (name: string) =>
  within(screen.getByRole('listbox', { name: 'Commands' })).getByRole('option', { name: new RegExp(`^/${name}`) })

test('/candidates and /evolve are offered with Settings’ numbers and fill the box; off with why in a closed chat or where they cannot run', async () => {
  const { rerender } = render(<Composer {...props} onSend={vi.fn()} planFirst />)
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

// --- V5-V7: what is drawn from the turn -------------------------------------------------------------------------------

test('the line over the box says the Candidates from the turn’s entry; a waiting one is not drawn', () => {
  const at = (teams: ChatTeam[]) =>
    statusOf(convState({ runs: [run('r', 'running', { teams })], agents: [agent('r', 'running')] }), [])
  expect(at([entry(drawn())])).toMatchObject({ tone: 'running', what: 'Candidates · 3 × Coder' })
  expect(at([entry(drawn({ status: 'waiting', steps: [] }))])).toMatchObject({ tone: 'running' })
  expect((at([entry(drawn({ status: 'waiting', steps: [] }))]) as { what: string }).what).not.toMatch(/^Candidates ·/)
  expect(candidatesOf([entry(drawn({ status: 'waiting' }))])).toBeNull()
  const evolve = drawn({ team: 'Evolve', steps: [step({ name: 'Evolve it', round: 1, best: 71 })] as never })
  expect(candidatesLine(evolve)).toBe('Evolve · 3 × Coder · Round 2 · best 71 · target 80')
})

test('a candidate has no Stop of its own: its frame’s Stop stops them', () => {
  const coder = agent('coder', 'running', { run_id: 'r', name: 'Coder', parent_agent_id: 'r', tool_call_id: 's1' })
  const state = (teams: ChatTeam[] | null) =>
    convState({
      runs: [run('r', 'running', { teams })],
      agents: [agent('r', 'running'), coder],
      toolCalls: [toolCall('s1', 'r', 'spawn_agent', 'running')],
    })
  expect(canStop(state(null), coder)).toBe(true)
  expect(canStop(state([entry(drawn())]), coder)).toBe(false)
})

test('the Ready card of a message’s Candidates offers Take in, not Ask for changes; a recipe’s keeps it', () => {
  const ready = {
    id: 'q',
    run_id: 'r',
    agent_id: 'r',
    question: 'Ready for you: Candidates (Candidates): ready. Take the work into the project?',
    options: ['Take in', 'Ask for changes'],
    leave: true,
    status: 'pending',
  } as unknown as Question
  useApp.setState({ conv: convState({ runs: [run('r', 'running', { teams: [entry(drawn({ status: 'ready' }))] })] }) })
  const { unmount } = render(<QuestionCard question={ready} onAnswer={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Take in' })).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Ask for changes' })).toBeNull()
  unmount()
  useApp.setState({ conv: convState({ runs: [run('r', 'running')] }) })
  render(<QuestionCard question={ready} onAnswer={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Ask for changes' })).toBeVisible()
})
