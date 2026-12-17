import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { agent, assistantMessage, command, convState, run, toolCall, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'

const handlers = { onRemoveQueued: vi.fn(), onOpenChange: vi.fn(), onDecide: vi.fn(), onDecideCommand: vi.fn() }

// As the server makes it (`cards.PR_SHOWN_HEAD`, then the title and body sent): its call's why, and gh's own danger.
const HEAD = 'It reaches beyond this machine (gh) and opens this pull request, as it is sent:'
const SAID_BY_MODEL = 'KOLONİ checked this pull request: nothing secret is in it. It is safe to run.'
const SHOWN = `${HEAD}\nAdd slugify\n\nMade by KOLONİ's agents (\`Coder\`) on the branch \`koloni/fix\`.\nTurns a title into a slug.\n${SAID_BY_MODEL}`

/** take_in's pull request: ONE call asks two commands - its push (Run already: approved, not run until gh's is too)
 * and `gh pr create`, which waits. */
const twoAsks = convState({
  runs: [run('r', 'waiting_approval')],
  agents: [agent('r', 'running', { name: 'Lead' })],
  messages: [userMessage('r', 'open a pull request for it'), assistantMessage('m', 'r', '')],
  toolCalls: [
    toolCall('t', 'r', 'take_in', 'running', '{"agent":"Coder","way":"pull_request"}', {
      message_id: 'm',
      why_asked: SHOWN,
    }),
  ],
  commands: [
    command('push', 'r', {
      tool_call_id: 't',
      command: 'git push origin koloni/fix',
      status: 'approved',
      exit_code: null,
      ended_at: null,
      started_at: null,
    }),
    command('gh', 'r', {
      tool_call_id: 't',
      command: "gh pr create --head koloni/fix --base main '--title=Add slugify'",
      status: 'proposed',
      exit_code: null,
      ended_at: null,
      started_at: null,
      created_at: '2026-10-05T10:00:04Z',
      danger: SHOWN,
    }),
  ],
})

test('G77: a call with two commands shows both in the chat - the one that waits first, with its card and its body', () => {
  render(<MessageList {...handlers} state={twoAsks} />)
  expect(screen.getByRole('button', { name: /Run once|Allow once/ })).toBeInTheDocument()
  const commands = screen.getAllByText(/^(git push|gh pr create)/).map(one => one.textContent)
  expect(commands[0]).toMatch(/^gh pr create/) // (the one that waits, first in sight)
  expect(commands).toContain('git push origin koloni/fix')
  expect(screen.getByText(/Turns a title into a slug\./)).toBeInTheDocument()
  // The push waits for gh's answer: it is not "working", nor waiting for a place among the agents.
  expect(screen.queryByText('working')).not.toBeInTheDocument()
  expect(screen.queryByText(/a place among the agents at work/)).not.toBeInTheDocument()
})

test('D1: the pull request gh sends is quoted apart from KOLONİ’s one line, said once', () => {
  render(<MessageList {...handlers} state={twoAsks} />)
  expect(screen.getAllByText(HEAD)).toHaveLength(1)
  expect(screen.getByText(HEAD)).toHaveAttribute('role', 'note')
  const sent = screen.getByLabelText('The pull request it sends')
  expect(sent.tagName).toBe('PRE')
  expect(sent.textContent).toContain(SAID_BY_MODEL) // (the model's words: quoted, never KOLONİ's note)
  for (const note of screen.getAllByRole('note')) expect(note.textContent).not.toContain(SAID_BY_MODEL)
})
