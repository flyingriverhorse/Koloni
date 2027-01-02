import { expect, test } from 'vitest'
import type { Command, ToolCall } from '../api/types'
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
  [
    'WebFetch',
    { url: 'https://docs.example.com/a/very/long/way/night-ferry?x=1' },
    'Reads docs.example.com/…/night-ferry',
  ],
  ['http_request', { url: 'https://api.example.com/orders' }, 'Reads api.example.com/orders'],
  ['http_request', { url: 'https://api.example.com/orders', method: 'POST' }, 'Sends to api.example.com/orders'],
  ['list_dir', { path: '.' }, 'Looks through the folder'],
  ['list_dir', { path: './' }, 'Looks through the folder'],
  ['message_agent', { to: 'Coder 2', message: 'x' }, 'Writes to Coder 2'],
  // (Its command is not on record yet: nothing runs.)
  ['run_command', { command: 'npm run build' }, 'Is about to run npm run build'],
  ['claude__Bash', { command: 'python -m pytest -q' }, 'Is about to run the tests'],
  ['run_command', {}, 'Is about to run a command'],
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

test('a command runs once it does: before, it is judged or waits for a place; over, it is no longer said', () => {
  const said = (status: Command['status'], line = 'rm -rf dist') =>
    toolNow(
      me,
      of([call('run_command', {})], { commands: [command('k', 'r', { tool_call_id: '1', status, command: line })] }),
    )
  expect((['approved', 'running', 'exited'] as const).map(one => said(one))).toEqual([
    'Is about to run rm -rf dist',
    'Runs rm -rf dist',
    null,
  ])
  expect(said('running', 'cd app && npx vitest run')).toBe('Runs the tests')
  expect(said('running', 'pip install pytest')).toBe('Runs pip install pytest')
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
    'Writes nobet.html, 1 line',
    'Writes nobet.html, 120 lines',
  ])
  expect(written({ tool: 'claude__Bash', arguments: '{}' })).toBe('Writes a command')
  expect(written({ tool: 'claude__Bash', arguments: '{"description":"Count rows"}' })).toBe(
    'Writes a command: Count rows',
  )
  expect(beingWritten({ tool: 'run_command', origin: 'koloni', lines: 120 })).toBe('Writes a command, 120 lines')
  expect(written({ tool: 'claude__Bash', arguments: '{"path":"page.html","description":"Make it"}', lines: 9 })).toBe(
    'Writes page.html, 9 lines',
  )
  expect(written({ tool: 'claude__ToolSearch' })).toBeNull()
  expect(beingWritten({ does: 'thinks' })).toBe('Thinks')
  expect([beingWritten({ does: 'says' }), beingWritten({})]).toEqual(['Writes its answer', null])
})

test('what it did before: the last two things that went, several alike counted', () => {
  const did = (calls: ToolCall[], over = {}) => didBefore(me, of(calls, over))
  const done = (id: string, name: string, args = {}) => call(name, args, 'succeeded', id)
  expect(did([])).toBeNull()
  expect(did([done('1', 'read_file', { path: 'notlar.md' }), call('read_file', { path: 'b' }, 'running', '2')])).toBe(
    'before: read notlar.md',
  )
  const ran = (id: string) => done(id, 'run_command', { command: 'dir' })
  expect(
    did([done('0', 'web_search', { query: 'x' }), done('1', 'read_file', { path: 'notlar.md' }), ran('2'), ran('3')]),
  ).toBe('before: read notlar.md, ran 2 commands')
  // (A search leaves the line to what stands beside it; alone, and as it runs, it says what for.)
  const query = 'night ferry timetable Thessaloniki winter 2027'
  expect(did([done('1', 'web_search', { query }), done('2', 'write_file', { path: 'b.py' })])).toBe(
    'before: searched the web, wrote b.py',
  )
  expect(did([done('1', 'web_search', { query })])).toBe(`before: searched the web: ${query}`)
  expect(toolNow(me, of([call('web_search', { query })]))).toBe(`Searches the web: ${query}`)
  // One file edited twice is one file; what failed or is its own affair is not told.
  expect(
    did([
      done('1', 'edit_file', { path: 'a.py' }),
      done('2', 'claude__ToolSearch'),
      call('read_file', { path: 'gone.md' }, 'failed', '3'),
      done('4', 'edit_file', { path: 'a.py' }),
    ]),
  ).toBe('before: edited a.py')
  expect(did([done('1', 'edit_file', { path: 'a.py' }), done('2', 'write_file', { path: 'b.py' })])).toBe(
    'before: edited a.py, wrote b.py',
  )
  const tests = { commands: [command('k', 'r', { tool_call_id: '2' })] }
  expect(did([ran('2')], tests)).toBe('before: ran the tests')
  // A change seen in the project beside its work is not known to be its own.
  const beside = [fileChange('f', 'r', { tool_call_id: '1', origin: 'beside' })]
  expect(did([done('1', 'write_file', { path: 'a' })], { fileChanges: beside })).toBeNull()
})
