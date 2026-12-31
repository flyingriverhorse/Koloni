import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { FileChange, ToolCall } from '../api/types'
import { AgentSteps } from '../agents/AgentSteps'
import { agent, assistantMessage, convState, fileChange, run, toolCall } from '../test-fixtures'
import { HeapRows } from './HeapRows'
import { heapsOf } from './heaps'
import { MessageList } from './MessageList'

/** One look at the folder after a command: a call and a change for each file it found. */
function look(message: string, kind: FileChange['kind'], paths: string[], origin: FileChange['origin'] = 'cli') {
  const name = { create: 'write_file', modify: 'edit_file', delete: 'delete_file' }[kind]
  const calls = paths.map(path =>
    toolCall(`${message}-${path}`, 'r', name, 'succeeded', JSON.stringify({ path }), { message_id: message }),
  )
  return {
    calls,
    changes: calls.map((c, i) => fileChange(c.id, 'r', { tool_call_id: c.id, path: paths[i], kind, origin })),
  }
}
const many = (folder: string, n: number) => Array.from({ length: n }, (_, i) => `${folder}/${i}`)
const profile = [...many('check.tmp/prof/Default', 100), ...many('check.tmp/prof/Cache', 30)]
/** What the list shows: a heap's line, or the file of the call. */
const shown = (calls: ToolCall[], changes: FileChange[]) =>
  heapsOf(calls, changes).map(one => ('line' in one ? one.line : (JSON.parse(one.arguments) as { path: string }).path))

test('K359: files made at one go are one line, those deleted another; the few elsewhere keep their names', () => {
  const made = look('m1', 'create', ['bill.pdf', ...profile, 'src/print.js'])
  const gone = look('m2', 'delete', profile)
  expect(shown([...made.calls, ...gone.calls], [...made.changes, ...gone.changes])).toEqual([
    'bill.pdf',
    'made 130 files in check.tmp/prof',
    'src/print.js',
    'deleted 130 files in check.tmp/prof',
  ])
})

test.each([
  [[...many('src', 12), ...many('tests', 8)], 'made 20 files in src, tests'],
  [[...many('src', 10), ...many('tests', 10)], 'made 20 files in src, tests'],
  [[...profile, ...many('src', 12)], 'made 142 files in check.tmp, src'],
  [['a', 'b', 'c', 'd', 'e'].flatMap(top => many(top, 5)), 'made 25 files in a, b, c and 2 more'],
  [Array.from({ length: 20 }, (_, i) => `${i}.txt`), 'made 20 files in the project folder'],
])('a heap of no one folder says its top folders', (paths, line) => {
  const { calls, changes } = look('m1', 'create', paths)
  expect(shown(calls, changes)).toEqual([line])
})

test('a handful of files, those of several steps, edits, and files by whom is not known keep a row each', () => {
  const each = [
    look('m1', 'create', many('src', 19)),
    {
      calls: many('a', 30).flatMap(p => look(p, 'create', [p]).calls),
      changes: many('a', 30).flatMap(p => look(p, 'create', [p]).changes),
    },
    look('m2', 'modify', many('b', 30)),
    look('m3', 'create', many('c', 30), 'beside'),
  ]
  for (const { calls, changes } of each) expect(heapsOf(calls, changes)).toEqual(calls)
})

test('a heap opens to a row for each of its files', async () => {
  const { calls, changes } = look('m1', 'create', many('out', 25))
  render(
    <HeapRows calls={calls} fileChanges={changes}>
      {call => <p key={call.id}>{call.id}</p>}
    </HeapRows>,
  )
  expect(screen.queryByText('m1-out/7')).toBeNull()
  await userEvent.click(screen.getByText('made 25 files in out'))
  expect(screen.getByText('m1-out/7')).toBeInTheDocument()
})

test('so it is in the chat, where its line of steps is opened, and among the steps of an agent', async () => {
  const { calls, changes } = look('m1', 'create', many('check.tmp/prof', 130))
  const state = convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed')],
    messages: [assistantMessage('m1', 'r', '')],
    toolCalls: calls,
    fileChanges: changes,
  })
  const line = 'made 130 files in check.tmp/prof'
  const chat = render(<MessageList state={state} onRemoveQueued={vi.fn()} onOpenChange={vi.fn()} onDecide={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: /130 calls/ }))
  expect(screen.getByText(line)).toBeInTheDocument()
  chat.unmount()
  render(<AgentSteps state={state} agent={state.agents[0]} onOpenChange={vi.fn()} onSelectAgent={vi.fn()} />)
  expect(screen.getByText(line)).toBeInTheDocument()
})
