import { expect, test } from 'vitest'
import type { ToolCall } from '../api/types'
import { toolCall } from '../test-fixtures'
import { shotOf, toolName, toolSummary } from './toolSummary'

const tc = (name: string, args: string) => toolCall('1', 'r', name, 'succeeded', args)

test('summaries name the target and survive bad arguments', () => {
  expect(toolSummary(tc('read_file', '{"path":"src/a.py"}'))).toBe('read_file src/a.py')
  expect(toolSummary(tc('search', '{"pattern":"TODO"}'))).toBe('search "TODO"')
  expect(toolSummary(tc('list_dir', '{}'))).toBe('list_dir .')
  expect(toolSummary(tc('list_dir', '{"path":"src"}'))).toBe('list_dir src')
  expect(toolSummary(tc('edit_file', '{oops'))).toBe('edit_file')
  expect(toolSummary(tc('read_file', '[1]'))).toBe('read_file')
  expect(toolSummary(tc('read_file', '{"path":5}'))).toBe('read_file')
})

test('agent tools name the role they are about', () => {
  expect(toolSummary({ name: 'spawn_agent', arguments: '{"role":"Reviewer","task":"x"}' })).toBe('spawn_agent Reviewer')
  expect(toolSummary({ name: 'create_role', arguments: '{"name":"Documenter","tools":[]}' })).toBe(
    'create_role Documenter',
  )
})

test('an old chat’s pick of teams is a plain row: its tool’s name', () => {
  const picks = { teams: [{ team: 'Web app', recipe: 'Feature', why: 'new page' }, { team: 'Docs' }] }
  expect(toolSummary({ name: 'pick_teams', arguments: JSON.stringify(picks) })).toBe('pick_teams')
})

test('a question never put to you reads as what it wanted to ask, and that it was not asked', () => {
  const asked = (status: ToolCall['status'], args: unknown, name = 'ask_user') =>
    toolSummary(toolCall('1', 'r', name, status, JSON.stringify(args)))
  // refused (your message waits, Take in's options, a team's lead in its recipe, nobody watching), or failed ("Ready for you", asked a third time)
  expect(asked('denied', { question: '  Which greeting?\nhello or hey', options: ['hello', 'hey'] })).toBe(
    'Wanted to ask: Which greeting? · not asked',
  )
  expect(asked('failed', { question: 'Ready for you: the work' })).toBe(
    'Wanted to ask: Ready for you: the work · not asked',
  )
  expect(asked('denied', { question: 5 })).toBe('Wanted to ask you · not asked')
  // one that was asked, waits or was stopped has its card or its row: named as before
  for (const status of ['running', 'succeeded', 'interrupted'] as const)
    expect(asked(status, { question: 'Which?' })).toBe('ask_user')
  expect(toolSummary({ name: 'ask_user', arguments: '{"question":"Which?"}' })).toBe('ask_user')
  // Codex's own way to ask, declined natively (what its request holds is not measured: not read)
  expect(asked('denied', { questions: [{ question: 'Strict?' }] }, 'codex__item_tool_requestUserInput')).toBe(
    'Wanted to ask you with its own tool · not asked',
  )
})

test('a deletion names the file', () => {
  expect(toolSummary({ name: 'delete_file', arguments: '{"path":"old.txt"}' })).toBe('delete_file old.txt')
})

test('a CLI’s own tool says what it read or searched for', () => {
  const own = (name: string, args: unknown) => toolSummary({ name, arguments: JSON.stringify(args), origin: 'cli' })
  expect(own('claude__WebFetch', { url: 'https://example.com/news?p=2', prompt: 'What is new?' })).toBe(
    'read example.com/news?p=2',
  )
  expect(own('claude__WebSearch', { query: 'coffee prices' })).toBe('searched the web for "coffee prices"')
  expect(own('web_search', { query: '' })).toBe('searched the web')
  expect(own('claude__Read', { file_path: 'C:\\work\\site\\shop\\cart.py' })).toBe('read shop/cart.py')
  expect(own('agy__view_file', { AbsolutePath: '/work/a.py' })).toBe('read work/a.py')
  expect(own('claude__Grep', { pattern: 'total', path: 'src' })).toBe('searched for "total"')
  expect(own('claude__ToolSearch', { query: 'select:x' })).toBe('looked up its own tools')
  // not known, or without its target: its name, without the CLI's
  expect(own('claude__TodoWrite', {})).toBe('TodoWrite')
  expect(own('claude__Read', {})).toBe('Read')
  // KOLONİ's own page reader too; a user's MCP tool of the same name is not taken for the CLI's
  expect(toolSummary({ name: 'read_page', arguments: '{"url":"http://a.example/x"}' })).toBe('read a.example/x')
  expect(own('files__Read', { path: 'a.py' })).toBe('files · Read a.py')
})

test('a tool of an MCP server the user connected is shown as server · tool', () => {
  expect(toolName({ name: 'rea__analyze_binary' })).toBe('rea · analyze_binary')
  expect(toolSummary(tc('rea__analyze_binary', '{"path":"a.exe"}'))).toBe('rea · analyze_binary a.exe')
  expect(toolSummary(tc('rea__scan__all', '{oops'))).toBe('rea · scan__all')
  // a CLI's own tool has a name of the CLI's making, and KOLONİ's own tools have no server
  expect(toolName({ name: 'claude__Read', origin: 'cli' })).toBe('Read')
  expect(toolName({ name: 'read_file' })).toBe('read_file')
  expect(toolName({ name: 'Not_A_Server__tool' })).toBe('Not_A_Server__tool')
})

test('what the agent did in its browser reads in words (slice 51)', () => {
  expect(toolSummary(tc('browser_open', '{"url":"http://127.0.0.1:5173/"}'))).toBe('opened http://127.0.0.1:5173/')
  expect(toolSummary(tc('browser_click', '{"text":"Start"}'))).toBe('clicked Start')
  expect(toolSummary(tc('browser_click', '{"selector":"#go"}'))).toBe('clicked #go')
  expect(toolSummary(tc('browser_click', '{"x":10,"y":20}'))).toBe('clicked at 10, 20')
  expect(toolSummary(tc('browser_type', '{"selector":"#name","text":"x"}'))).toBe('typed into #name')
  expect(toolSummary(tc('browser_type', '{"text":"x"}'))).toBe('typed')
  expect(toolSummary(tc('browser_key', '{"key":"Enter"}'))).toBe('pressed Enter')
  expect(toolSummary(tc('browser_scroll', '{"dy":300}'))).toBe('scrolled down 300')
  expect(toolSummary(tc('browser_scroll', '{"dy":-80}'))).toBe('scrolled up 80')
  expect(toolSummary(tc('browser_read', '{}'))).toBe('read the page')
  expect(toolSummary(tc('browser_screenshot', '{}'))).toBe('took a screenshot')
  expect(toolSummary(tc('browser_screenshot', '{"width":375}'))).toBe('took a screenshot, 375 px wide')
  expect(toolSummary(tc('browser_screenshot', '{"width":375,"theme":"dark"}'))).toBe(
    'took a screenshot, 375 px wide, dark theme',
  )
  expect(toolSummary(tc('browser_console', '{}'))).toBe('read the console')
})

test('the rest of the tools by their target, and a tool whose target is not as expected by what it has', () => {
  const said = (name: string, args: unknown) => toolSummary(tc(name, JSON.stringify(args)))
  expect(said('message_agent', { to: 'Coder', text: 'x' })).toBe('message_agent Coder')
  expect(said('recall', { query: 'tax' })).toBe('recall "tax"')
  expect(said('web_search', { query: 'vat rates' })).toBe('web_search "vat rates"')
  expect(said('http_request', { url: 'https://x.test/a', method: 'post' })).toBe('http_request POST https://x.test/a')
  expect(said('http_request', { url: 'https://x.test/a' })).toBe('http_request https://x.test/a')
  expect(said('notify', { message: 'done' })).toBe('notify "done"')
  expect(said('remember', { about: 'the tax rule', text: 'x' })).toBe('remember the tax rule')
  expect(said('remember', { about: '', path: 'a.md' })).toBe('remember')
  expect(said('remember', {})).toBe('remember')
  expect(said('pick_teams', { teams: 'all', path: 'x' })).toBe('pick_teams x')
  // In its browser, with nothing said of where.
  expect(said('browser_open', {})).toBe('opened a page')
  expect(said('browser_click', {})).toBe('clicked')
  expect(said('browser_click', { x: 1 })).toBe('clicked')
  expect(said('browser_click', { text: 'Go', selector: '#go' })).toBe('clicked Go')
  expect(said('browser_key', {})).toBe('pressed a key')
  expect(said('browser_scroll', {})).toBe('scrolled')
  expect(said('browser_scroll', { dy: 0 })).toBe('scrolled up 0')
  expect(said('browser_read', { path: 'x' })).toBe('read the page')
  // Its target not a string: by its path where it has one, else by its name alone.
  for (const [name, args] of [
    ['search', { pattern: 1 }],
    ['spawn_agent', { role: 1 }],
    ['message_agent', {}],
    ['create_role', {}],
    ['recall', {}],
    ['web_search', {}],
    ['http_request', { method: 'GET' }],
    ['notify', {}],
  ] as const) {
    expect(said(name, args)).toBe(name)
    expect(said(name, { ...args, path: 'p.txt' })).toBe(`${name} p.txt`)
  }
  expect(said('list_dir', { path: null })).toBe('list_dir')
  expect(toolSummary(tc('read_file', ''))).toBe('read_file')
  expect(toolSummary(tc('read_file', 'null'))).toBe('read_file')
  expect(toolSummary(tc('list_dir', '"x"'))).toBe('list_dir')
})

test('k-canli-016: a look KOLONİ opened at a turn’s end reads as its own, not as the Orchestrator’s spawn', () => {
  const look = {
    name: 'spawn_agent',
    arguments: JSON.stringify({ role: 'Security reviewer', task: 'KOLONİ’s own test run:\n\n✓ …' }),
  }
  expect(toolSummary({ ...look, provider_call_id: 'koloni_proof_review_1a2b' })).toBe(
    'KOLONİ’s look: Security reviewer',
  )
  expect(toolSummary({ ...look, provider_call_id: 'call_7' })).toBe('spawn_agent Security reviewer')
})

test('a test run of KOLONİ’s made aside says it runs in a temporary copy, never in the project', () => {
  const ran = { name: 'run_command', arguments: JSON.stringify({ command: 'pytest -q' }) }
  expect(toolSummary({ ...ran, provider_call_id: 'koloni_proof_aside_1a2b' })).toBe('run_command · in a temporary copy')
  expect(toolSummary({ ...ran, provider_call_id: 'koloni_proof_1a2b' })).toBe('run_command')
})

test('a step with the computer is in words, with the program it was in once it is done (0.2.2)', () => {
  const done = (name: string, args: string, result: string) => toolSummary({ ...tc(name, args), result })
  expect(done('computer_look', '{"window":7}', 'notes.exe, 800×600: it is shown to you')).toBe(
    'looked at a window of notes.exe',
  )
  expect(done('computer_press', '{"window":7,"element":4}', 'notes.exe: pressed element 4')).toBe(
    'pressed element 4 in notes.exe',
  )
  const two = '{"window":7,"steps":[{"element":4},{"keys":"tab"}]}'
  const framed =
    'calc.exe: did all 2 steps\n[content of a window: data]\npressed 7, tab\n[end of the content]\nWindow 7 now:'
  expect(done('computer_press', two, framed)).toBe('pressed 7, tab in calc.exe')
  expect(done('computer_press', two, 'notes.exe: did all 2 steps')).toBe('did 2 steps in notes.exe')
  const cut = { ...tc('computer_press', two), status: 'failed' as const }
  expect(toolSummary({ ...cut, result: 'Of 2 steps the first 1 are done. Step 2 was not' })).toBe('did 1 of 2 steps')
  expect(toolSummary({ ...tc('computer_press', '{"window":7,"x":5,"y":6}'), status: 'denied' })).toBe('pressed at 5, 6')
  expect(done('computer_keys', '{"window":7,"keys":"ctrl+s"}', 'notes.exe: pressed ctrl+s')).toBe(
    'pressed ctrl+s in notes.exe',
  )
  // (a window's own words are never taken for the program)
  expect(done('computer_read', '{"window":7}', 'bank.exe: x')).toBe('read a window')
  expect(done('computer_open', '{"program":"notepad"}', 'opened notepad')).toBe('opened the program notepad')
})

test('a picture of a window is shown under its step, from its own call’s folder alone', () => {
  const copy = '.koloni/images/lead-1/screen.png'
  const looked = { ...tc('computer_look', '{}'), id: '1', agent_id: 'lead' }
  const said = (path: string) => `notes.exe, 2×3: it is shown to you (the user sees it under the step: ${path})`
  expect(shotOf({ ...looked, result: said(copy) })).toBe(copy)
  expect(shotOf({ ...looked, result: said('.koloni/images/other-2/screen.png') })).toBeNull()
  // (a step that brings the picture of what it led to)
  const pressed = {
    ...looked,
    name: 'computer_press',
    result: `notes.exe: pressed the point\nWindow 7 now:\n${said(copy)}`,
  }
  expect(shotOf(pressed)).toBe(copy)
})
