import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { useApp } from '../state/store'
import { agent, conversation, convState, question, run } from '../test-fixtures'
import { decidedOf, waitingOf } from './waiting'
import { decidedSentence } from '../ready/decisionLog'
import { DECIDED, OPEN_WORK } from '../ready/ready'
import { DecidedChip } from './DecidedChip'

/** What was decided for you, as the chat says it beside its tabs: the rows are the Work page's (ready/decisions.test.tsx). */
const plainChat = { ...conversation, project_id: null }
const boxState = (over: Parameters<typeof convState>[0] = {}) => convState({ conversation: plainChat, ...over })

const lead = agent('r', 'running', { id: 'lead', name: 'Lead', depth: 0 })
const writer = agent('r', 'running', {
  id: 'spec',
  name: 'Spec writer',
  role_name: 'Spec writer',
  depth: 1,
  parent_agent_id: 'lead',
})
const tester = agent('r', 'completed', {
  id: 'tester',
  name: 'Tester',
  role_name: 'Tester',
  depth: 1,
  parent_agent_id: 'lead',
})
const decided = (id: string, over: Parameters<typeof question>[2]) =>
  question(id, 'r', {
    status: 'answered',
    answered_at: '2026-10-27T02:10:00Z',
    lead_why: 'The spec says newest first; by date matches it.',
    ...over,
  })
const state = boxState({
  runs: [run('r', 'running')],
  agents: [lead, writer, tester],
  questions: [
    decided('sort', {
      agent_id: 'spec',
      question: 'sort the list by date or by name?',
      options: ['by date', 'by name'],
      answer: 'by date',
    }),
    decided('ask', {
      agent_id: 'lead',
      leave: true,
      question: 'Ask me · Write the spec: Go on or Ask for changes?',
      options: ['Go on', 'Ask for changes', 'Stop'],
      answer: 'Go on',
      answered_at: '2026-10-27T02:40:00Z',
    }),
    decided('slow', { agent_id: 'tester', question: 'run the slow tests too?', options: ['Yes', 'No'], answer: 'No' }),
    decided('seen', { agent_id: 'spec', seen_at: '2026-10-27T08:00:00Z' }),
  ],
})
afterEach(() => vi.restoreAllMocks())

test('what the Lead decided and you did not say OK to is to look at, not waiting', () => {
  expect(decidedOf(state).map(q => q.id)).toEqual(['sort', 'ask', 'slow'])
  // (answered only: one cut short, or asked again since - a Go on superseded - is no decision)
  const cut = boxState({
    ...state,
    questions: ['pending', 'interrupted', 'superseded'].map(status => decided(status, { status: status as 'pending' })),
  })
  expect(decidedOf(cut)).toEqual([])
  expect(waitingOf(state)).toEqual([])
})

test('beside the chat’s tabs it is "5 decided for you": the whole sentence its title and description; only a project’s chat, with something decided', async () => {
  const board = { limit: null, running: 0, conversations: [], conflicts: [], backlog_waiting: 0, decided: 5 }
  useApp.setState({ board })
  const inProject = convState({ ...state, conversation })
  const { container, rerender } = render(<DecidedChip conv={inProject} />)
  const chip = screen.getByRole('button', { name: '5 decided for you' })
  const said = '5 decisions made for you in this project wait for your OK. Open in Work'
  expect(chip).toHaveAttribute('title', said)
  expect(chip).toHaveAccessibleDescription(said)
  const asked = vi.fn()
  window.addEventListener(OPEN_WORK, asked)
  await userEvent.click(chip)
  window.removeEventListener(OPEN_WORK, asked)
  expect((asked.mock.calls[0][0] as CustomEvent).detail).toBe(DECIDED)
  expect(decidedSentence(1)).toBe('1 decision made for you in this project waits for your OK.')
  // A chat with no folder has no decision log to open: nothing; nor where nothing was decided.
  rerender(<DecidedChip conv={state} />)
  expect(container).toBeEmptyDOMElement()
  act(() => useApp.setState({ board: { ...board, decided: 0 } }))
  rerender(<DecidedChip conv={inProject} />)
  expect(container).toBeEmptyDOMElement()
})
