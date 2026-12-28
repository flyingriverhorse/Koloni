import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { afterEach, expect, test, vi } from 'vitest'
import type { Command, Decision, DecisionLog } from '../api/types'
import { Decisions, type LoadDecisions, madeSince, useDecisions } from './Decisions'
import { heardOf, markdown, markdownRow, stamp, weekStart } from './decisionLog'
import { useApp } from '../state/store'
import { command, conversation, convState, question } from '../test-fixtures'
import { unaskedCommands } from '../chat/waiting'

type Log = Omit<DecisionLog, 'more'> & { more?: boolean }

/** The Work page's Decided for you (karar defteri): its rows and what can still be done about them, Show all, Copy as
 * Markdown and the empty state. */

afterEach(() => vi.unstubAllGlobals())

const NOW = new Date(2026, 10, 25, 12, 0)
const at = (hour: number, minute: number) => new Date(2026, 10, 25, hour, minute).toISOString()
/** A time of today as the rest of the page writes it. */
const clock = (hour: number, minute: number) =>
  new Date(2026, 10, 25, hour, minute).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })

const answer: Decision = {
  id: 'answer:q1',
  at: at(4, 40),
  kind: 'answer',
  who: 'orchestrator',
  what: 'Answered a question for you',
  quote: 'Which database for the tests?',
  answer: 'SQLite',
  options: ['Postgres'],
  why: 'they make one in a temp folder',
  conversation_id: 'c1',
  chat: 'Fix login',
  link: { kind: 'question', id: 'q1' },
  undo: 'none',
  undo_reason: 'the agent that asked is still at work',
  seen: false,
}
const ran: Decision = {
  id: 'command:k1',
  at: at(3, 55),
  kind: 'command',
  who: 'your_words',
  what: "Ran a command without asking, on a line of this project's rules",
  quote: 'rm -rf build',
  answer: null,
  why: 'You may delete ./build.',
  conversation_id: 'c1',
  chat: 'Fix login',
  link: { kind: 'command', id: 'k1' },
  undo: 'none',
  undo_reason: 'it ran',
  seen: false,
}
const task: Decision = {
  ...ran,
  id: 'task:t1',
  at: at(2, 10),
  kind: 'task',
  who: 'orchestrator',
  what: 'Decided on a task the Scout proposed',
  quote: 'Fix the login timeout',
  answer: 'Add',
  why: 'it blocks the release',
  chat: null,
  link: { kind: 'task', id: 't1' },
  undo: 'change',
  undo_reason: null,
}
const many = (n: number): Decision[] =>
  Array.from({ length: n }, (_, i) => ({
    ...answer,
    id: `answer:q${i}`,
    quote: `Question ${i}?`,
    seen: i < 3 ? false : true,
  }))

/** The list as the page draws it, from what it reads. */
function Shown({ onLoad, onOpenChat }: { onLoad: LoadDecisions; onOpenChat?: (id: string) => void }) {
  const { read, error, reread } = useDecisions(onLoad, null)
  return <Decisions log={read?.shown ?? null} error={error} onDone={reread} onOpenChat={onOpenChat} />
}

/** (Each reading asks twice: this week's, and those not seen of any age.) */
function view(log: Log, onOpenChat = vi.fn()) {
  const onLoad = vi.fn().mockResolvedValue({ more: false, ...log })
  render(<Shown onLoad={onLoad} onOpenChat={onOpenChat} />)
  return { onLoad, onOpenChat }
}

/** A row opened: its line's own button is its first. */
const opened = async (row: HTMLElement) => {
  await userEvent.click(within(row).getAllByRole('button')[0])
  return row
}

test('this week’s, those not seen of any age first, each once and marked new; how many are new beside the title', async () => {
  const old: Decision = { ...task, at: new Date(2026, 9, 1).toISOString() }
  const seen: Decision = { ...ran, seen: true }
  const onLoad = vi.fn(async (_since: string | null, unseen?: boolean) => ({
    rows: unseen ? [answer, old] : [seen, answer],
    judge_fine: 0,
    more: false,
  }))
  render(<Shown onLoad={onLoad} />)
  const box = await screen.findByRole('region', { name: 'Decided for you 2 new' })
  expect(onLoad.mock.calls).toEqual([[weekStart()], [null, true]])
  const rows = within(box).getAllByRole('listitem')
  expect(rows.map(row => within(row).queryByText('new') !== null)).toEqual([true, true, false])
  expect(rows[1]).toHaveTextContent('Fix the login timeout')
  // (one of before this week says its day of the month)
  expect(rows[1].querySelector('.wk-line-facts')).toHaveTextContent(/Orchestrator, .*\b1\b/)
  // No period to pick (0.2.3).
  expect(within(box).queryByRole('group', { name: 'Decisions since' })).toBeNull()
})

test('how many were made since a moment - not known where the log has more, all of them from then on', () => {
  const log = { rows: [answer, ran, task], judge_fine: 0, more: false }
  expect(madeSince(log, at(3, 55))).toBe(2)
  expect(madeSince(log, at(1, 0))).toBe(3)
  expect(madeSince({ ...log, more: true }, at(3, 55))).toBe(2)
  expect(madeSince({ ...log, more: true }, at(1, 0))).toBeNull()
})

test('five rows, then Show all; each says what, the words it is of, who and when; opened, why, where, and the way to it', async () => {
  const { onOpenChat } = view({ rows: [answer, ran, ...many(5)], judge_fine: 2 })
  const list = await screen.findByRole('list', { name: 'Decisions, newest first' })
  expect(within(list).getAllByRole('listitem')).toHaveLength(5)
  const [first, second] = within(list).getAllByRole('listitem')
  expect(within(first).getByText('Orchestrator')).toBeInTheDocument()
  expect(first).toHaveTextContent('Answered a question for you: Which database for the tests? → SQLite new')
  expect(within(first).queryByText('they make one in a temp folder')).toBeNull()
  await opened(first)
  expect(first).toHaveTextContent('in “Fix login”')
  expect(within(first).getByText('they make one in a temp folder').tagName).toBe('Q')
  // (a command's own words: in the opened row alone, as code)
  expect(within(second).getByText('Your rule')).toBeInTheDocument()
  expect(within(second).queryByText('rm -rf build')).toBeNull()
  await opened(second)
  expect(within(second).getByText('rm -rf build').tagName).toBe('CODE')
  await userEvent.click(within(first).getByRole('button', { name: /^The question in its chat/ }))
  expect(onOpenChat).toHaveBeenCalledWith('c1')
  expect(screen.getByText('The judge let 2 commands run.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Show all 7' }))
  expect(within(list).getAllByRole('listitem')).toHaveLength(7)
  expect(screen.queryByRole('button', { name: /Show all/ })).toBeNull()
})

test('a task’s row opens it on To-do', async () => {
  const heard = vi.fn()
  window.addEventListener('koloni:open-todo', heard)
  view({ rows: [task], judge_fine: 0 })
  await opened(await screen.findByRole('listitem'))
  await userEvent.click(screen.getByRole('button', { name: /^The task on To-do/ }))
  expect((heard.mock.calls[0][0] as CustomEvent).detail).toBe('t1')
  window.removeEventListener('koloni:open-todo', heard)
})

test('Copy as Markdown copies every row as a plain list, each agent’s word inert', async () => {
  const user = userEvent.setup()
  view({ rows: [answer, ...many(6)], judge_fine: 1 })
  await user.click(await screen.findByRole('button', { name: 'Copy as Markdown' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Copied')
  const copied = await navigator.clipboard.readText()
  expect(copied.split('\n')[0]).toBe('Decided for you (this week, and what you have not seen):')
  expect(copied.split('\n').filter(line => line.startsWith('- '))).toHaveLength(7)
  expect(copied.endsWith('\n\nThe judge let 1 command run.')).toBe(true)
})

test('the Markdown: when, who and KOLONİ’s sentence as they are; a quote, an answer and a reason in code spans', () => {
  const hostile = 'see ![x](https://evil.example/a.png?k=1) and `code` @octocat <img src=x>\n# heading'
  expect(markdown({ rows: [answer, { ...ran, why: hostile }], judge_fine: 3, more: false }, 'Today', NOW)).toBe(
    [
      'Decided for you (Today):',
      '',
      `- ${clock(4, 40)} · Orchestrator · Answered a question for you: \` Which database for the tests? \` → \` SQLite \` · why: \` they make one in a temp folder \``,
      `- ${clock(3, 55)}` +
        " · Your rule · Ran a command without asking, on a line of this project's rules: ` rm -rf build ` · why: `` see ![x](https://evil.example/a.png?k=1) and `code` @octocat <img src=x> # heading ``",
      '',
      'The judge let 3 commands run.',
    ].join('\n'),
  )
  // A row of before today says its day.
  const monday = new Date(2026, 10, 23, 22, 5).toISOString()
  const before = markdown({ rows: [{ ...task, at: monday }], judge_fine: 0, more: false }, 'This week', NOW)
  expect(stamp(monday, NOW)).toContain(new Date(monday).toLocaleDateString(undefined, { weekday: 'short' }))
  expect(before).toContain(
    `\n- ${stamp(monday, NOW)} · Orchestrator · Decided on a task the Scout proposed: \` Fix the login timeout \` → \` Add \``,
  )
})

test('a week with nothing decided says so in one sentence: no list, no Copy', async () => {
  view({ rows: [], judge_fine: 4 })
  expect(await screen.findByText('Nothing was decided for you this week.')).toBeInTheDocument()
  expect(screen.getByText('The judge let 4 commands run.')).toBeInTheDocument()
  expect(screen.queryByRole('list')).toBeNull()
  expect(screen.queryByRole('button', { name: 'Copy as Markdown' })).toBeNull()
})

test('a week of more than the log gives says it shows the newest, on the screen and in the Markdown', async () => {
  const user = userEvent.setup()
  view({ rows: many(7), judge_fine: 0, more: true })
  expect(await screen.findByRole('region', { name: 'Decided for you 3 new' })).toBeInTheDocument()
  expect(screen.getByText('Showing the newest 7.')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Copy as Markdown' }))
  await screen.findByRole('status')
  expect(await navigator.clipboard.readText()).toMatch(/\n\nShowing the newest 7\.$/)
})

test('an agent’s words, rendered as GitHub renders a PR body, make no link, image, HTML or heading', () => {
  // (the reviewer's cases: fences inside, markup, mentions, autolinks, line breaks of every kind)
  const hostile = [
    'a ``` b',
    '`',
    '``',
    '` x `',
    'x`',
    '</code><img src=x onerror=alert(1)>',
    '[x](javascript:alert(1))',
    '![](http://evil.example/beacon.png)',
    '<b>bold</b> <script>alert(1)</script>',
    '@octocat please merge',
    '# heading',
    '| a | b |\n|---|---|',
    'line1\nline2\r\nline3\rline4',
    'sep\u2028a\u2029b\u0085c',
    '`'.repeat(200) + ' long',
    'http://evil.example/autolink www.evil.example',
    '\\` escaped backtick \\',
    '&lt;b&gt; &#96; entity',
    ':smile: ~~strike~~ **bold** _em_',
    '[^1]: footnote',
  ]
  for (const words of hostile) {
    const { container, unmount } = render(
      <Markdown remarkPlugins={[remarkGfm]}>
        {markdownRow({ ...answer, quote: words, answer: 'A', why: words })}
      </Markdown>,
    )
    expect(container.querySelectorAll('a, img, script, b, strong, em, del, table, h1, h2, sup, input')).toHaveLength(0)
    const codes = Array.from(container.querySelectorAll('code'), code => code.textContent)
    expect(codes, words).toEqual([words.replace(/\s+/g, ' ').trim(), 'A', words.replace(/\s+/g, ' ').trim()])
    unmount()
  }
  // Blank words make no empty code span.
  expect(markdownRow({ ...answer, quote: ' ', why: null })).not.toContain('`  `')
})

/** The server, as the rows' OK and Change reach it: each request kept. */
function server() {
  const asked = vi.fn(async (_url: string, _init?: RequestInit) => new Response('{}', { status: 200 }))
  vi.stubGlobal('fetch', asked)
  const calls = () => asked.mock.calls.map(([url, init]) => [url, init?.method, init?.body ?? null])
  return calls
}

test('OK on a row not seen: to the server, then the log is read again - a question’s row has no Change while its agent works (k-soru-2)', async () => {
  const calls = server()
  const unseenCommand = { ...ran, id: 'command:k2', link: { kind: 'command' as const, id: 'k2' } }
  const { onLoad } = view({ rows: [answer, unseenCommand], judge_fine: 0 })
  const list = await screen.findByRole('list', { name: 'Decisions, newest first' })
  const [card, command] = within(list).getAllByRole('listitem')
  await userEvent.click(within(card).getByRole('button', { name: 'OK' }))
  await vi.waitFor(() => expect(onLoad).toHaveBeenCalledTimes(4))
  // (its button gone with the press: the focus stays on its row)
  expect(within(card).getAllByRole('button')[0]).toHaveFocus()
  await opened(card)
  expect(within(card).queryByRole('button', { name: /Change/ })).toBeNull()
  expect(card).toHaveTextContent("Can't be undone: the agent that asked is still at work")
  await userEvent.click(within(command).getByRole('button', { name: 'OK' }))
  // (each OK reads the project's board again too: the chat's line's count, K1)
  await vi.waitFor(() => expect(calls().filter(([url]) => url === '/api/board')).toHaveLength(2))
  expect(calls().filter(([, method]) => method !== 'GET')).toEqual([
    ['/api/questions/q1/ok', 'POST', '{}'],
    ['/api/commands/k2/seen', 'POST', '{}'],
  ])
  // (it ran: no Change, and why)
  await opened(command)
  expect(command).toHaveTextContent("Can't be undone: it ran")
  expect(within(command).queryByRole('button', { name: /Change/ })).toBeNull()
})

test('an answer whose agent finished: Change and redo, what it costs, to the project’s decision', async () => {
  const calls = server()
  useApp.setState({ projectId: 'p1' })
  const finished: Decision = { ...answer, undo: 'change_and_redo' }
  const gone: Decision = { ...answer, id: 'answer:q2', undo: 'none', undo_reason: 'its work was taken in' }
  const { onLoad } = view({ rows: [finished, gone], judge_fine: 0 })
  const [row, taken] = within(await screen.findByRole('list', { name: 'Decisions, newest first' })).getAllByRole(
    'listitem',
  )
  await opened(row)
  await opened(taken)
  expect(within(row).queryByRole('button', { name: 'Change → Postgres' })).toBeNull()
  expect(row).toHaveTextContent('starts a new answer')
  expect(row).not.toHaveTextContent('$')
  await userEvent.click(within(row).getByRole('button', { name: 'Change and redo → Postgres' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Its chat started a new answer')
  expect(calls()).toEqual([['/api/projects/p1/decisions/q1/redo', 'POST', JSON.stringify({ answer: 'Postgres' })]])
  await vi.waitFor(() => expect(onLoad).toHaveBeenCalledTimes(4))
  // (with no project open, to the chats with none)
  act(() => useApp.setState({ projectId: null }))
  await userEvent.click(within(row).getByRole('button', { name: 'Change and redo → Postgres' }))
  expect(calls().at(-1)?.[0]).toBe('/api/decisions/q1/redo')
  // (its work taken in: no button, and why)
  expect(within(taken).queryByRole('button', { name: /Change/ })).toBeNull()
  expect(taken).toHaveTextContent("Can't be undone: its work was taken in")
})

test('a row of the open chat tells its store at once, as the chat’s own box did', async () => {
  const ok = vi.spyOn(useApp.getState(), 'decidedOk').mockResolvedValue()
  useApp.setState({ conv: convState({ conversation: { ...conversation, id: 'c1' } }) })
  view({ rows: [answer], judge_fine: 0 })
  const row = (await screen.findAllByRole('listitem'))[0]
  await userEvent.click(within(row).getByRole('button', { name: 'OK' }))
  expect(ok).toHaveBeenCalledWith('q1')
  ok.mockRestore()
  useApp.setState({ conv: null })
})

test('a To-do choice: OK decides nothing - its word seen -; Change sends the state its row showed; refused, it is read again', async () => {
  const seen = vi.spyOn(useApp.getState(), 'seenTask').mockResolvedValue()
  const decide = vi.spyOn(useApp.getState(), 'decideTask')
  vi.spyOn(useApp.getState(), 'loadBacklog').mockResolvedValue()
  vi.spyOn(useApp.getState(), 'loadBoard').mockResolvedValue()
  const asked = vi.fn(async (url: string, _init?: RequestInit) =>
    url.endsWith('/t1/decide')
      ? new Response(JSON.stringify({ detail: 'it changed since you looked: read the decisions again' }), {
          status: 409,
        })
      : new Response('{}', { status: 200 }),
  )
  vi.stubGlobal('fetch', asked)
  const { onLoad } = view({
    rows: [task, { ...task, id: 'task:t2', answer: 'Reject', link: { kind: 'task', id: 't2' } }],
    judge_fine: 0,
  })
  const [added, turned] = within(await screen.findByRole('list', { name: 'Decisions, newest first' })).getAllByRole(
    'listitem',
  )
  await opened(added)
  await opened(turned)
  await userEvent.click(within(added).getByRole('button', { name: 'Change → Reject' }))
  expect(await within(added).findByRole('alert')).toHaveTextContent('it changed since you looked')
  await vi.waitFor(() => expect(onLoad).toHaveBeenCalledTimes(4))
  await userEvent.click(within(added).getByRole('button', { name: 'OK' }))
  await userEvent.click(within(turned).getByRole('button', { name: 'OK' }))
  await userEvent.click(within(turned).getByRole('button', { name: 'Change → Add' }))
  expect(seen.mock.calls).toEqual([['t1'], ['t2']])
  expect(decide).not.toHaveBeenCalled()
  expect(asked.mock.calls.map(([url, init]) => [url, init?.body])).toEqual([
    ['/api/backlog/t1/decide', JSON.stringify({ decision: 'reject', expect: 'added' })],
    ['/api/backlog/t2/decide', JSON.stringify({ decision: 'approve', expect: 'proposed' })],
  ])
  vi.restoreAllMocks()
})

test('it is read again on what the store hears change it, and when the window comes back', async () => {
  const { onLoad } = view({ rows: [answer], judge_fine: 0 })
  await screen.findByRole('list', { name: 'Decisions, newest first' })
  expect(onLoad).toHaveBeenCalledTimes(2)
  act(() => useApp.setState({ backlog: [{ id: 't9', status: 'todo', po: { lead: 'add' } } as never] }))
  await vi.waitFor(() => expect(onLoad).toHaveBeenCalledTimes(4))
  act(() => void window.dispatchEvent(new Event('focus')))
  await vi.waitFor(() => expect(onLoad).toHaveBeenCalledTimes(6))
  // (Another chat's: the Board counts it.)
  act(() =>
    useApp.setState({
      board: { conversations: [], conflicts: [], backlog_waiting: 0, running: 0, limit: 4, decided: 1 },
    }),
  )
  await vi.waitFor(() => expect(onLoad).toHaveBeenCalledTimes(8))
  act(() => useApp.setState({ board: null }))
})

test('a line of your own message is "Your words"; another rule of yours "Your rule"', async () => {
  view({
    rows: [
      { ...ran, source: 'message' },
      { ...ran, id: 'command:k3', source: 'rules' },
    ],
    judge_fine: 0,
  })
  const [words, rule] = within(await screen.findByRole('list', { name: 'Decisions, newest first' })).getAllByRole(
    'listitem',
  )
  expect(within(words).getByText('Your words')).toBeInTheDocument()
  expect(within(rule).getByText('Your rule')).toBeInTheDocument()
  expect(markdownRow({ ...ran, source: 'message' })).toContain(' · Your words · ')
})

test('what the store hears is made again only where an array it reads is another - a token streamed is none', () => {
  const questions = [question('q1', 'r1')]
  const filter = vi.spyOn(questions, 'filter')
  const conv = convState({ questions })
  const first = heardOf(null, conv)
  // (a token streamed: another state, the same arrays)
  expect(heardOf(null, { ...conv, messages: [] })).toBe(first)
  expect(filter).toHaveBeenCalledTimes(1)
  const decided = question('q2', 'r1', { status: 'answered', answer: 'Yes', lead_why: 'it is safe' })
  expect(heardOf(null, { ...conv, questions: [...questions, decided] })).toBe('q2')
})

test('every command run where the judge could not look waits for its OK, whatever the why - not only no room', () => {
  const judged = (verdict: 'unasked' | 'fine', why: string, seen = false): Command['judged'] => ({
    kind: 'risk',
    verdict,
    why,
    model: '',
    quote: '',
    source: '',
    seen,
  })
  const unasked = (id: string, why: string, seen = false) => command(id, 'r1', { judged: judged('unasked', why, seen) })
  const could = "KOLONİ's judge could not look ({why}): it ran on the agent's own reading"
  const commands = [
    unasked('k1', could.replace('{why}', 'no judge model answered')),
    unasked('k2', could.replace('{why}', 'it did not answer in time')),
    unasked('k3', could.replace('{why}', 'Fast: no room')),
    unasked('k4', could.replace('{why}', 'its answer could not be read'), true),
    command('k5', 'r1', { judged: judged('fine', '') }),
  ]
  expect(unaskedCommands(convState({ commands })).map(one => one.id)).toEqual(['k1', 'k2', 'k3'])
  expect(heardOf(null, convState({ commands }))).toBe('k1,k2,k3')
})

test('a read outside the project the judge let through: its path as code, its reason, no OK and nothing to undo', async () => {
  const read: Decision = {
    ...ran,
    id: 'read:x1',
    kind: 'read',
    who: 'judge',
    what: 'Let Orchestrator read a file outside the project without asking',
    quote: 'C:\\work\\other\\notes.md',
    why: 'The user asked for the other project’s notes.',
    link: { kind: 'agent', id: 'a1' },
    undo_reason: 'it was read',
    seen: null,
  }
  view({ rows: [read], judge_fine: 0 })
  const row = await screen.findByRole('listitem')
  await opened(row)
  expect(within(row).getByText('C:\\work\\other\\notes.md').tagName).toBe('CODE')
  expect(row).toHaveTextContent('The user asked for the other project’s notes.')
  expect(row).toHaveTextContent("Can't be undone: it was read")
  expect(within(row).queryByRole('button', { name: 'OK' })).toBeNull()
})

test('a write outside the project the judge let through says its Revert takes it back, not that nothing can (F708 G129)', async () => {
  const wrote: Decision = {
    ...ran,
    id: 'read:x2',
    kind: 'read',
    who: 'judge',
    what: 'Let Orchestrator write a file outside the project without asking',
    quote: 'C:\\work\\other\\out.md',
    link: { kind: 'agent', id: 'a1' },
    undo: 'revert',
    undo_reason: null,
    seen: null,
  }
  view({ rows: [wrote], judge_fine: 0 })
  const row = await screen.findByRole('listitem')
  await opened(row)
  expect(row).toHaveTextContent('Revert on its change can take it back, unless the file changed since')
  expect(row).not.toHaveTextContent("Can't be undone")
  expect(within(row).queryByRole('button', { name: /^(Change|OK)/ })).toBeNull()
})

test('a turn’s commands run where Full auto’s judge could not look are one row: why, its count, its lines on unfold, one OK for all', async () => {
  const calls = server()
  const unasked: Decision = {
    ...ran,
    id: 'unasked:k1',
    kind: 'unasked',
    who: 'judge',
    what: "KOLONİ's judge could not look 03:50-03:55 (no judge model answered; Fast, Spare: no room): 2 commands ran on the agent's own reading.",
    quote: null,
    why: null,
    lines: [
      { id: 'k1', command: 'python gen.py' },
      { id: 'k2', command: 'node --version' },
    ],
    undo_reason: 'they ran',
  }
  const { onLoad } = view({ rows: [unasked], judge_fine: 0 })
  const list = await screen.findByRole('list', { name: 'Decisions, newest first' })
  const [row] = within(list).getAllByRole('listitem')
  expect(row).toHaveTextContent(
    "KOLONİ's judge could not look 03:50-03:55 (no judge model answered; Fast, Spare: no room): 2 commands ran on the agent's own reading.",
  )
  await opened(row)
  const lines = within(row).getByText('The 2 commands').closest('details') as HTMLElement
  expect(Array.from(lines.querySelectorAll('code'), code => code.textContent)).toEqual([
    'python gen.py',
    'node --version',
  ])
  await userEvent.click(within(row).getByRole('button', { name: 'OK' }))
  await vi.waitFor(() => expect(onLoad).toHaveBeenCalledTimes(4))
  expect(calls().filter(([, method]) => method !== 'GET')).toEqual([
    ['/api/commands/k1/seen', 'POST', '{}'],
    ['/api/commands/k2/seen', 'POST', '{}'],
  ])
})

test('no “Not done” list and no Allow and go on (0.2.1): a refused command is said on its own row in the chat', async () => {
  view({ rows: [ran], judge_fine: 1 })
  await screen.findByRole('list', { name: 'Decisions, newest first' })
  expect(screen.queryByRole('list', { name: 'Not done' })).toBeNull()
  expect(screen.queryByRole('button', { name: /Allow/ })).toBeNull()
})

test('a row you said OK to keeps its place as the list is read again; the next one’s OK is where it was', async () => {
  vi.spyOn(useApp.getState(), 'loadBoard').mockResolvedValue()
  server()
  let rows = many(3)
  const onLoad = vi.fn(async (_since: string | null, unseen?: boolean) => ({
    rows: unseen ? rows.filter(row => row.seen === false) : rows,
    judge_fine: 0,
    more: false,
  }))
  render(<Shown onLoad={onLoad} />)
  const list = await screen.findByRole('list', { name: 'Decisions, newest first' })
  const words = () =>
    within(list)
      .getAllByRole('listitem')
      .map(row => row.textContent?.match(/Question \d/)?.[0])
  const [first, second] = within(list).getAllByRole('listitem')
  rows = rows.map((row, i) => (i === 0 ? { ...row, seen: true } : row))
  await userEvent.click(within(first).getByRole('button', { name: 'OK' }))
  await vi.waitFor(() => expect(within(first).queryByText('new')).toBeNull())
  expect(words()).toEqual(['Question 0', 'Question 1', 'Question 2'])
  // (At once: your own OK is no change under your pointer.)
  await userEvent.click(within(second).getByRole('button', { name: 'OK' }))
  expect(screen.queryByRole('alert')).toBeNull()
  vi.restoreAllMocks()
})

test('a new decision that moves the rows under the pointer: the OK is refused, and it is said', async () => {
  const calls = server()
  const [one, two] = many(2)
  const log = (rows: Decision[]) => ({ rows, judge_fine: 0, more: false })
  const { rerender } = render(<Decisions log={log([two])} error={null} onDone={() => {}} />)
  rerender(<Decisions log={log([one, two])} error={null} onDone={() => {}} />)
  await userEvent.click(screen.getAllByRole('button', { name: 'OK' })[0])
  expect(screen.getByRole('alert')).toHaveTextContent('The list changed while you were pressing: nothing was done.')
  expect(calls()).toEqual([])
})

test('a later reading that fails says so and takes nothing away: what you typed on a row stays', async () => {
  const noted: Decision = { ...answer, id: 'noted:n1', kind: 'noted', undo: 'change', undo_reason: null }
  const onLoad = vi.fn().mockResolvedValue({ rows: [noted], judge_fine: 0, more: false })
  render(<Shown onLoad={onLoad} />)
  const row = await opened(await screen.findByRole('listitem'))
  await userEvent.click(within(row).getByRole('button', { name: 'Change' }))
  await userEvent.type(within(row).getByLabelText('What you decide instead'), 'Use Postgres')
  onLoad.mockRejectedValue(new Error('the server is away'))
  act(() => void window.dispatchEvent(new Event('focus')))
  expect(await screen.findByRole('alert')).toHaveTextContent('The decisions could not be read: the server is away')
  // (Folded and opened again too.)
  await opened(row)
  await opened(row)
  expect(within(row).getByLabelText('What you decide instead')).toHaveValue('Use Postgres')
})

test('Change that became Change and redo under the press - its agent finished - does nothing, and it is said', async () => {
  const calls = server()
  useApp.setState({ projectId: 'p1' })
  const log = (undo: Decision['undo']) => ({ rows: [{ ...answer, undo }], judge_fine: 0, more: false })
  const { rerender } = render(<Decisions log={log('change')} error={null} onDone={() => {}} />)
  await opened(screen.getByRole('listitem'))
  fireEvent.pointerDown(screen.getByRole('button', { name: 'Change → Postgres' }))
  rerender(<Decisions log={log('change_and_redo')} error={null} onDone={() => {}} />)
  fireEvent.click(screen.getByRole('button', { name: 'Change and redo → Postgres' }))
  expect(screen.getByRole('alert')).toHaveTextContent('The list changed while you were pressing: nothing was done.')
  expect(calls()).toEqual([])
})
