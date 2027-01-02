import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import type { Message } from '../api/types'
import { agent, assistantMessage, convState, run, toolCall, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'

// KOLONİ's own lines that stay in sight beside an answer's fold (`UNFOLDED`): a push not sent (`push_ask.NOT_PUSHED`),
// a force push that dropped commits of the remote's branch (`DROPPED_LINE`), and what the ways at work are
// compared by, which the user may change while they work (`best_way.STARTED`, `LOOKS`, `LOOKS_NOW`), and KOLONİ's
// word on a round of them (`ROUND`) or that none was opened (`NOT_OPENED`, `OTHERS_OPENED`).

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
  'Best way started by the Orchestrator. It looks for: 1. "tags can be added". Write here to add or change one.',
  'The Orchestrator looks for: 1. "tags can be added". Write here to add or change one.',
  'What it looks for now: 1. "tags can be added"; 2. "it works on a phone".',
  'Best way: round 1, two ways tried. "Search time": "1.8 s" before; Coder "0.9 s", Coder 2 "0.2 s".',
  'Best way: round 2 of 3 opened by the Orchestrator - why.',
  'Best way ended after round 1 of 3.',
  "You threw Coder 2's work away, so nothing goes on by itself. 3 steps are left: write “go on” for the rest.",
  'The work did not go on by itself: it is over its monthly budget.',
  'The Orchestrator stopped Coder 2 (at work for 6 minutes): what it had done so far is kept.',
  'Best way did not begin: the Orchestrator answered without opening any.',
  'KOLONİ ended the command Orchestrator had left in the background, and the answer it kept open: nothing was printed or said for 15 minutes, and next to no processor time was used here.',
])('KOLONİ’s line stays in sight beside the fold: %s', line => {
  const state = done()
  const said: Message = { ...assistantMessage('k1', 'r', line), role: 'koloni', agent_id: null }
  const { container } = render(<MessageList {...handlers} state={{ ...state, messages: [...state.messages, said] }} />)
  const fold = container.querySelector('details.turn-steps') as HTMLElement
  expect(fold).toBeInTheDocument()
  expect(fold).not.toContainElement(screen.getByText(line))
})
