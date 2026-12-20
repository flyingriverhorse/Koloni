import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { agent, assistantMessage, command, convState, run, toolCall, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'

const handlers = { onRemoveQueued: vi.fn(), onOpenChange: vi.fn(), onDecide: vi.fn() }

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
      status: 'exited',
      exit_code: 0,
      ended_at: '2026-10-05T10:00:03Z',
      started_at: '2026-10-05T10:00:02Z',
    }),
    command('gh', 'r', {
      tool_call_id: 't',
      command: "gh pr create --head koloni/fix --base main '--title=Add slugify'",
      status: 'exited',
      exit_code: 0,
      ended_at: '2026-10-05T10:00:06Z',
      started_at: '2026-10-05T10:00:05Z',
      created_at: '2026-10-05T10:00:04Z',
      danger: SHOWN,
    }),
  ],
})

test('G77: a call with two commands shows both in the chat, with the body the pull request sent (0.2.1: no card)', () => {
  render(<MessageList {...handlers} state={twoAsks} />)
  expect(screen.queryByRole('button', { name: /Run once|Allow once/ })).toBeNull()
  const commands = screen.getAllByText(/^(git push|gh pr create)/).map(one => one.textContent)
  expect(commands).toContain('git push origin koloni/fix')
  expect(commands.some(one => one?.startsWith('gh pr create'))).toBe(true)
  expect(screen.getByText(/Turns a title into a slug\./)).toBeInTheDocument()
  // Both ran: neither is "working", nor waiting for a place among the agents.
  expect(screen.queryByText('working')).not.toBeInTheDocument()
  expect(screen.queryByText(/a place among the agents at work/)).not.toBeInTheDocument()
})

test('D1: the pull request gh sends is quoted apart from KOLONİ’s one line, said once', () => {
  render(<MessageList {...handlers} state={twoAsks} />)
  // (0.2.1: no card - its row quotes what it sent, under it)
  const sent = screen.getByLabelText('The pull request it sends')
  expect(sent.tagName).toBe('PRE')
  expect(sent.textContent).toContain(SAID_BY_MODEL) // (the model's words: quoted, never KOLONİ's note)
  for (const note of screen.queryAllByRole('note')) expect(note.textContent).not.toContain(SAID_BY_MODEL)
})
