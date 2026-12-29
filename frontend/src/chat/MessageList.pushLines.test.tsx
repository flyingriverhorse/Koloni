import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import type { Message } from '../api/types'
import { agent, assistantMessage, convState, run, toolCall, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'

// KOLONİ's own lines that stay in sight beside an answer's fold (`UNFOLDED`): a push not sent (`push_ask.NOT_PUSHED`),
// a force push that dropped commits of the remote's branch (`DROPPED_LINE`), and what the candidates at work are
// compared by, which the user may change while they work (`chat_candidates.STARTED`, `LOOKS`, `LOOKS_NOW`), and KOLONİ's
// word on a round of them (`ORDER`, `UNORDERED`, `ONE_OF_ROUND`) or that none was opened (`NOT_OPENED`, `OTHERS_OPENED`).

const handlers = { onRemoveQueued: vi.fn(), onOpenChange: vi.fn(), onDecide: vi.fn(), onDecideCommand: vi.fn() }

const done = () =>
  convState({
    runs: [run('r', 'completed', { ended_at: '2026-10-05T10:00:32Z' })],
    agents: [agent('r', 'completed')],
    messages: [
      userMessage('r', 'look at a.py'),
      assistantMessage('m', 'r', 'I read it first.'),
      assistantMessage('m2', 'r', 'It greets twice.'),
    ],
    toolCalls: [toolCall('1', 'r', 'read_file', 'succeeded', '{"path":"a.py"}', { message_id: 'm' })],
  })

test.each([
  "Not pushed: feature/login → origin - KOLONİ's judge read no ask for it in your messages. Ask for it in a new message to push it.",
  'Force pushed main to origin: it dropped 1 commit origin\'s main held: "README: a line from someone else".',
  "A force push of main to origin did not end well, but this repository's record of origin's branch shows it there: if it went, it dropped 1 commit origin's main held: \"theirs\".",
  'Force pushed main to origin: it dropped at least 1 commit origin\'s main held (this repository is a shallow clone: it cannot count further back): "theirs".',
  'Candidates started by the Orchestrator. It looks for: 1. "tags can be added". Write here to add or change one.',
  'Evolve started by the Orchestrator.',
  'The Orchestrator looks for: 1. "tags can be added". Write here to add or change one.',
  'What it looks for now: 1. "tags can be added"; 2. "it works on a phone".',
  "KOLONİ's order of the 2 candidates - by score, then the smaller change, then the one opened first: 1. Coder 2 (score 30).",
  "KOLONİ's facts on the 2 candidates, as they were opened: Coder (1 file, +3 −0); Coder 2 (1 file, +1 −0).",
  'This round had 1 candidate: KOLONİ has no order to give for one.',
  'Candidates were not opened in this answer: the Orchestrator answered without them.',
  'Candidates were not opened in this answer: an agent that only looks at work, or gets no branch of its own, is none.',
])('KOLONİ’s line stays in sight beside the fold: %s', line => {
  const state = done()
  const said: Message = { ...assistantMessage('k1', 'r', line), role: 'koloni', agent_id: null }
  const { container } = render(<MessageList {...handlers} state={{ ...state, messages: [...state.messages, said] }} />)
  const fold = container.querySelector('details.turn-steps') as HTMLElement
  expect(fold).toBeInTheDocument()
  expect(fold).not.toContainElement(screen.getByText(line))
})
