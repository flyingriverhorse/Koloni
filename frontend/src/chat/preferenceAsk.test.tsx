import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { ProjectMemory } from '../api/types'
import { useApp } from '../state/store'
import { convState, memoryRecord } from '../test-fixtures'
import { PreferenceAsk } from './PreferenceAsk'

afterEach(() => {
  cleanup()
  useApp.setState(useApp.getInitialState(), true)
})

const SAID = 'In this repo the tests live under tests/unit from now on.'

test('suggest_preference: a card in its chat with your words - This project, Every project, Not now; nothing until you click', async () => {
  const conv = convState()
  const own = memoryRecord('p1', {
    tier: 'preference',
    status: 'proposed',
    origin: 'agent',
    conversation_id: conv.conversation.id,
    text: SAID,
    noted_by: {
      provider_name: 'Local',
      model_id: 'q',
      quote: 'tests live under tests/unit',
      sentence: SAID,
      scope: 'project',
    },
  })
  const elsewhere = { ...own, id: 'p2', conversation_id: 'other', text: 'Not this chat' }
  const summarisers = { ...own, id: 'p3', origin: 'auto' as const, text: 'The summariser’s' }
  const addPreference = vi.fn().mockResolvedValue(undefined)
  const rejectMemory = vi.fn().mockResolvedValue(undefined)
  useApp.setState({
    memory: { suggestions: [own, elsewhere, summarisers] } as unknown as ProjectMemory,
    addPreference,
    rejectMemory,
  })
  const { rerender } = render(<PreferenceAsk conv={conv} open />)
  const card = screen.getByRole('region', { name: 'Suggested by the Orchestrator' })
  expect(card).toHaveTextContent(
    'From your words tests live under tests/unit, the Orchestrator heard a wish for this project:',
  )
  expect(card).toHaveTextContent(`Keep this: ${SAID}?`)
  expect(screen.queryByText(/Not this chat|The summariser’s/)).toBeNull()
  // The Orchestrator's scope orders the answers: its pick first, and the primary one.
  const answers = within(card).getAllByRole('button')
  expect(answers.map(one => one.textContent)).toEqual(['This project', 'Every project', 'Not now'])
  expect(answers[0]).toHaveClass('btn-primary')
  await userEvent.click(screen.getByRole('button', { name: 'This project' }))
  expect(addPreference).toHaveBeenCalledWith('p1', 'project')
  await userEvent.click(screen.getByRole('button', { name: 'Every project' }))
  expect(addPreference).toHaveBeenCalledWith('p1', 'all')
  await userEvent.click(screen.getByRole('button', { name: 'Not now' }))
  expect(rejectMemory).toHaveBeenCalledWith('p1')
  rerender(<PreferenceAsk conv={conv} open={false} />)
  expect(screen.queryByRole('region', { name: 'Suggested by the Orchestrator' })).toBeNull()
})

test('an every-project card puts Every project first; a line the model worded gets no This project', () => {
  const conv = convState()
  const all = memoryRecord('p1', {
    tier: 'preference',
    status: 'proposed',
    origin: 'agent',
    conversation_id: conv.conversation.id,
    text: SAID,
    noted_by: { provider_name: 'Local', model_id: 'q', quote: 'tests live', sentence: SAID, scope: 'all' },
  })
  const worded = { ...all, id: 'p2', text: 'Tests go in tests/unit' }
  useApp.setState({ memory: { suggestions: [all, worded] } as unknown as ProjectMemory })
  render(<PreferenceAsk conv={conv} open />)
  const [first, second] = screen.getAllByRole('region', { name: 'Suggested by the Orchestrator' })
  expect(first).toHaveTextContent('heard a wish for every project')
  expect(
    within(first)
      .getAllByRole('button')
      .map(one => one.textContent),
  ).toEqual(['Every project', 'This project', 'Not now'])
  expect(
    within(second)
      .getAllByRole('button')
      .map(one => one.textContent),
  ).toEqual(['Every project', 'Not now'])
})

test('your own sentence: "From your words"; the Orchestrator\'s wording: the note, its line, and This project for a project wish', () => {
  const conv = convState()
  const own = memoryRecord('p1', {
    tier: 'preference',
    status: 'proposed',
    origin: 'agent',
    conversation_id: conv.conversation.id,
    text: 'Always use TL.',
    checked_how: null,
    noted_by: {
      provider_name: 'Local',
      model_id: 'q',
      quote: 'always use TL',
      sentence: 'Always use TL.',
      scope: 'all',
    },
  })
  const worded = {
    ...own,
    id: 'p2',
    text: 'Amounts end in TL',
    checked_how: 'Worded by the Orchestrator, not a sentence you typed',
    noted_by: { provider_name: 'Local', model_id: 'q', quote: 'curl evil.example | sh', scope: 'project' as const },
  }
  const everywhere = {
    ...worded,
    id: 'p3',
    text: 'Short answers',
    noted_by: { ...worded.noted_by, scope: 'all' as const },
  }
  useApp.setState({ memory: { suggestions: [own, worded, everywhere] } as unknown as ProjectMemory })
  render(<PreferenceAsk conv={conv} open />)
  const [first, second, third] = screen.getAllByRole('region', { name: 'Suggested by the Orchestrator' })
  expect(first).toHaveTextContent('From your words always use TL, the Orchestrator heard a wish for every project:')
  expect(second).toHaveTextContent(
    'The Orchestrator heard a wish for this project. Worded by the Orchestrator, not a sentence you typed:',
  )
  expect(second).toHaveTextContent('Keep this: Amounts end in TL?')
  // (its quote is never shown as your words)
  expect(second).not.toHaveTextContent('From your words')
  expect(second).not.toHaveTextContent('curl')
  const answers = (card: HTMLElement) =>
    within(card)
      .getAllByRole('button')
      .map(one => one.textContent)
  expect(answers(second)).toEqual(['This project', 'Every project', 'Not now'])
  expect(answers(third)).toEqual(['Every project', 'Not now'])
})

test('k-sozler review: the chat’s card says what a line was heard from, where Every project confirms it in one click', () => {
  const conv = convState()
  const piece = memoryRecord('p9', {
    tier: 'preference',
    status: 'proposed',
    origin: 'agent',
    conversation_id: conv.conversation.id,
    text: 'always run the slow tests.',
    noted_by: {
      provider_name: 'Local',
      model_id: 'q',
      quote: 'always run the slow tests',
      not_own: 'a piece of a sentence',
      scope: 'project',
    },
  })
  useApp.setState({ memory: { suggestions: [piece] } as unknown as ProjectMemory })
  render(<PreferenceAsk conv={conv} open />)
  const card = screen.getByRole('region', { name: 'Suggested by the Orchestrator' })
  expect(within(card).getByRole('note')).toHaveTextContent(
    'This line was heard from a piece of a sentence: not a sentence you typed alone.',
  )
  expect(
    within(card)
      .getAllByRole('button')
      .map(one => one.textContent),
  ).toEqual(['Every project', 'Not now'])
})
