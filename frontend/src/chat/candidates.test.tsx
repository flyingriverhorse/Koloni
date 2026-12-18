import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { ChatTeam, ChatTeamState, Question, Role, Team } from '../api/types'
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
  // Ended - stopped by its frame, taken in, failed: the line says what the Orchestrator does again.
  for (const status of ['stopped', 'in', 'failed', 'ready'] as const)
    expect((at([entry(drawn({ status }))]) as { what: string }).what).not.toMatch(/^Candidates ·/)
  const evolve = (rounds?: number) =>
    drawn({
      team: 'Evolve',
      recipe: 'Evolve',
      steps: [step({ name: 'Evolve it', round: 1, best: 71, rounds })] as never,
    })
  expect(candidatesLine(evolve(4))).toBe('Evolve · 3 × Coder · Round 2 of 4 · best 71 · target 80')
  expect(candidatesLine(evolve())).toBe('Evolve · 3 × Coder · Round 2 · best 71 · target 80') // (an old turn: no total)
  // The Judge's number says so, in the server's words.
  const judged = drawn({
    team: 'Evolve',
    recipe: 'Evolve',
    steps: [step({ name: 'Evolve it', round: 1, best: 71, best_said: '71 by the Judge', rounds: 4 })] as never,
  })
  expect(candidatesLine(judged)).toBe('Evolve · 3 × Coder · Round 2 of 4 · best 71 by the Judge · target 80')
})

test('in a chat run by its leads the line says the team’s row that runs them; its waiting entry is not drawn', () => {
  const web = (over: Partial<ChatTeamState> = {}) =>
    ({ ...entry(drawn({ team: 'Web app', ...over })), team_id: 'w' }) as ChatTeam
  const waiting = entry(drawn({ status: 'waiting', recipe: '', steps: [] }))
  const at = (teams: ChatTeam[]) =>
    statusOf(convState({ runs: [run('r', 'running', { teams })], agents: [agent('r', 'running')] }), [])
  expect(candidatesOf([web(), waiting])?.team_id).toBe('w')
  expect(at([web(), waiting])).toMatchObject({ tone: 'running', what: 'Candidates · Web app · 3 × Coder' })
  // A row running a recipe of its own beside a wish not opened yet is not theirs; a turn with no entry has none.
  expect(candidatesOf([web({ recipe: 'Feature' }), waiting])).toBeNull()
  expect(candidatesOf([web()])).toBeNull()
  const evolving = web({ recipe: 'Evolve', steps: [step({ name: 'Evolve it', round: 0, rounds: 4 })] as never })
  expect(candidatesLine(evolving.state as ChatTeamState)).toBe(
    'Evolve · Web app · 3 × Coder · Round 1 of 4 · target 80',
  )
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
  // A helper of the same turn, not one of the candidates, keeps its own Stop.
  expect(canStop(state([entry(drawn({ agents: ['other'] }))]), coder)).toBe(true)
})

test('the Ready card of a message’s Candidates offers Ask for changes, as a recipe’s: the candidates go again', () => {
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
  render(<QuestionCard question={ready} onAnswer={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Take in' })).toBeVisible()
  expect(screen.getByRole('button', { name: 'Ask for changes' })).toBeVisible()
})

test('More and the menu: no number before Settings are read; Candidates and Evolve offered in a chat run by its leads', async () => {
  const lead = { id: 'Lead', name: 'Lead', tools: ['spawn_agent'] } as unknown as Role
  const team = (id: string, name: string) => ({ id, name, lead_on: true }) as unknown as Team
  const led = convState()
  led.conversation = {
    ...led.conversation,
    project_id: 'p',
    teams_mode: 'manual',
    teams: [{ team_id: 'w' }, { team_id: 'd' }] as never,
  }
  useApp.setState({ conv: led, projectId: 'p', roles: [lead], teams: [team('w', 'Web app'), team('d', 'Docs')] })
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
