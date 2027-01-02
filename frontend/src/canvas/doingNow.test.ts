import { expect, test } from 'vitest'
import type { ToolCall } from '../api/types'
import type { AgentNow } from '../state/applyEvent'
import { agent, command, convState, fileChange, run, toolCall } from '../test-fixtures'
import { beingWritten, didBefore, toolNow } from './doingNow'

const me = agent('r')
const of = (toolCalls: ToolCall[], over = {}) => convState({ runs: [run('r')], agents: [me], toolCalls, ...over })
const call = (name: string, args: object, status: ToolCall['status'] = 'running', id = '1') =>
  toolCall(id, 'r', name, status, JSON.stringify(args), name.includes('__') ? { origin: 'cli' } : {})

test.each([
  ['read_file', { path: 'data/gonulluler.csv' }, 'Reads gonulluler.csv'],
  ['claude__Read', { file_path: 'C:\\work\\notlar.md' }, 'Reads notlar.md'],
  ['copilot__view', {}, 'Reads a file'],
  ['claude__Write', { file_path: '/home/me/nobet.html' }, 'Writes nobet.html'],
  ['browser_screenshot', { width: 390 }, 'Looks at the page'],
  ['browser_click', { text: 'Send' }, 'Tries the page'],
  ['claude__WebSearch', { query: 'night  ferry' }, 'Searches the web: night ferry'],
  ['read_page', { url: 'https://www.example.com/news/?a=1' }, 'Reads example.com/news'],
  ['message_agent', { to: 'Coder 2', message: 'x' }, 'Writes to Coder 2'],
  ['run_command', { command: 'npm run build' }, 'Runs npm run build'],
  ['run_command', { command: 'python -m pytest -q' }, 'Runs the tests'],
  ['use_skill', { name: 'letters' }, 'Uses the skill letters'],
  // A server's tool is that server's, whatever it is called.
  ['claude__mcp__files__Read', { file_path: 'a' }, 'Uses files · Read'],
  ['note_decision', {}, 'Uses note decision'],
  // Nothing to read for who watches.
  ['claude__ToolSearch', { query: 'select:Read' }, null],
  ['update_plan', {}, null],
])('%s %j is said as what it does', (name, args, said) => {
  expect(toolNow(me, of([call(name, args)]))).toBe(said)
})

test('a look-up of its own hides no work beside it', () => {
  expect(toolNow(me, of([call('claude__ToolSearch', {}), call('read_file', { path: 'a.md' }, 'running', '2')]))).toBe(
    'Reads a.md',
  )
})

test('a call being written is said by the name it has so far', () => {
  const written = (now: AgentNow) => beingWritten({ origin: 'cli', ...now })
  expect(written({ tool: 'claude__Write', arguments: '{}' })).toBe('Writes a file')
  const page = { tool: 'claude__Write', arguments: '{"file_path":"nobet.html"}' }
  expect([written(page), written({ ...page, lines: 1 }), written({ ...page, lines: 120 })]).toEqual([
    'Writes nobet.html',
    'Writes nobet.html, 1 line so far',
    'Writes nobet.html, 120 lines so far',
  ])
  expect(written({ tool: 'claude__Bash', arguments: '{}' })).toBe('Writes a command')
  expect(written({ tool: 'claude__Bash', arguments: '{"description":"Count rows"}' })).toBe(
    'Writes a command: Count rows',
  )
  expect(beingWritten({ tool: 'run_command', origin: 'koloni' })).toBe('Writes a command')
  expect(written({ tool: 'claude__ToolSearch' })).toBeNull()
  expect(beingWritten({ does: 'thinks' })).toBe('Thinks')
  expect([beingWritten({ does: 'says' }), beingWritten({})]).toEqual(['Writes its answer', null])
})

test('what it did before: the last two things that went, several alike counted', () => {
  const did = (calls: ToolCall[], over = {}) => didBefore(me, of(calls, over))
  const done = (id: string, name: string, args = {}) => call(name, args, 'succeeded', id)
  expect(did([])).toBeNull()
  expect(did([done('1', 'read_file', { path: 'notlar.md' }), call('read_file', { path: 'b' }, 'running', '2')])).toBe(
    'read notlar.md',
  )
  const ran = (id: string) => done(id, 'run_command', { command: 'dir' })
  expect(
    did([done('0', 'web_search', { query: 'x' }), done('1', 'read_file', { path: 'notlar.md' }), ran('2'), ran('3')]),
  ).toBe('read notlar.md, ran 2 commands')
  // One file edited twice is one file; what failed or is its own affair is not told.
  expect(
    did([
      done('1', 'edit_file', { path: 'a.py' }),
      done('2', 'claude__ToolSearch'),
      call('read_file', { path: 'gone.md' }, 'failed', '3'),
      done('4', 'edit_file', { path: 'a.py' }),
    ]),
  ).toBe('edited a.py')
  expect(did([done('1', 'edit_file', { path: 'a.py' }), done('2', 'write_file', { path: 'b.py' })])).toBe(
    'edited a.py, wrote b.py',
  )
  const tests = { commands: [command('k', 'r', { tool_call_id: '2' })] }
  expect(did([ran('2')], tests)).toBe('ran the tests')
  // A change seen in the project beside its work is not known to be its own.
  const beside = [fileChange('f', 'r', { tool_call_id: '1', origin: 'beside' })]
  expect(did([done('1', 'write_file', { path: 'a' })], { fileChanges: beside })).toBeNull()
})
