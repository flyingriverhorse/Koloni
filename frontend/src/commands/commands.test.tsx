import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Command } from '../api/types'
import { useSettings } from '../state/settings'
import { useApp } from '../state/store'
import { appSettings, command, convState } from '../test-fixtures'
import { AllowList } from './AllowList'
import { CommandApproval } from './CommandApproval'
import { CommandRow } from './CommandRow'
import { commandStatus, timeLimit } from './commandStatus'
import { outputPreview } from './outputPreview'

const lines = (n: number) => Array.from({ length: n }, (_, i) => `line ${i + 1}`).join('\n') + '\n'

test('short output is shown whole; long output keeps its first 20 and last 40 lines', () => {
  expect(outputPreview(lines(60))).toEqual({ head: lines(60).trimEnd(), tail: '', omitted: 0 })
  const preview = outputPreview(lines(200))
  expect(preview.omitted).toBe(140)
  expect(preview.head.split('\n')).toHaveLength(20)
  expect(preview.tail.split('\n')).toHaveLength(40)
  expect(preview.head.startsWith('line 1\n')).toBe(true)
  expect(preview.tail.endsWith('line 200')).toBe(true)
  expect(outputPreview('')).toEqual({ head: '', tail: '', omitted: 0 })
})

test.each<[Partial<Command>, string, string]>([
  [{ status: 'proposed', exit_code: null }, 'waits for you', 'warn'],
  [{ status: 'approved', exit_code: null }, 'approved — not started yet', 'muted'],
  [{ status: 'running', exit_code: null }, 'working', 'accent'],
  [{ status: 'exited', exit_code: 0 }, 'exit 0', 'ok'],
  [{ status: 'exited', exit_code: 1 }, 'exit 1', 'del'],
  [{ status: 'timed_out', exit_code: null }, 'timed out', 'del'],
  [{ status: 'killed', exit_code: null }, 'killed', 'muted'],
  [{ status: 'rejected', exit_code: null }, 'rejected', 'muted'],
  [{ status: 'failed_to_start', exit_code: null }, 'did not start', 'del'],
  // K-48: Codex's read-only sandbox refused its write, and it still exited 0
  [{ status: 'blocked', exit_code: 0 }, 'blocked: its read-only sandbox refused a write', 'del'],
  [{ status: 'interrupted', exit_code: null, started_at: '2026-10-11T10:00:00Z' }, 'interrupted', 'warn'],
  [{ status: 'interrupted', exit_code: null, started_at: null }, 'approved — the work ended before it ran', 'muted'],
])('status label for %o is "%s"', (over, label, tone) => {
  expect(commandStatus(command('k', 'r', over))).toEqual({ label, tone })
})

test('a command row shows the command and status and reveals its output', async () => {
  render(<CommandRow command={command('k', 'r', { output: lines(200), exit_code: 1 })} />)
  expect(screen.getByText('pytest -q')).toBeInTheDocument()
  expect(screen.getByText('exit 1')).toBeInTheDocument()
  expect(screen.queryByText(/line 200/)).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /^(?!Stop ).*pytest -q/ }))
  expect(screen.getByText(/line 200/)).toBeInTheDocument()
  expect(screen.getByText(/^140 lines omitted/)).toBeInTheDocument()
  // all of it a click further (the canvas's Command node had it)
  expect(screen.queryByText(/line 100\b/)).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Show all' }))
  expect(screen.getByText(/line 100\b/)).toBeInTheDocument()
  expect(screen.queryByText(/lines omitted/)).not.toBeInTheDocument()
})

test('a server’s row has Stop while it runs (slice 42b), and a CLI’s own command’s, which ends its turn (B-357)', async () => {
  const asked = vi.fn(async () => new Response('{}', { status: 200 }))
  vi.stubGlobal('fetch', asked)
  const serving = command('k1', 'r', { command: 'npm run dev', status: 'running', exit_code: null, keep_running: true })
  const { unmount } = render(<CommandRow command={serving} />)
  await userEvent.click(screen.getByRole('button', { name: 'Stop npm run dev' }))
  expect(asked).toHaveBeenCalledWith('/api/commands/k1/stop', expect.objectContaining({ method: 'POST' }))
  vi.unstubAllGlobals()
  unmount()
  const { unmount: over } = render(<CommandRow command={{ ...serving, id: 'k2', status: 'killed' }} />)
  expect(screen.queryByRole('button', { name: /^Stop/ })).not.toBeInTheDocument()
  over()
  // 0.1.11: a running command of an agent's own - it has no time limit by default - is stopped alone, from its row
  const { unmount: foreground } = render(
    <CommandRow command={command('k3', 'r', { status: 'running', exit_code: null })} />,
  )
  expect(screen.getByRole('button', { name: 'Stop pytest -q' })).toHaveAttribute(
    'title',
    'Stops this command, with everything it started; its agent goes on',
  )
  foreground()
  render(<CommandRow command={command('k4', 'r', { origin: 'cli', status: 'approved', exit_code: null })} />)
  expect(screen.getByRole('button', { name: 'Stop pytest -q' })).toHaveAttribute(
    'title',
    'Ends the CLI’s current answer',
  )
})

test('a running command says so when it has printed nothing yet', async () => {
  render(<CommandRow command={command('k', 'r', { status: 'running', exit_code: null, output: '' })} />)
  await userEvent.click(screen.getByRole('button', { name: /^(?!Stop ).*pytest -q/ }))
  expect(screen.getByText('(no output yet)')).toBeInTheDocument()
})

test('the approval card names the command, the place and the rule, and sends each decision', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const proposed = command('k', 'r', {
    status: 'proposed',
    exit_code: null,
    command: 'git status --short',
    suggested_prefix: 'git status',
  })
  render(<CommandApproval command={proposed} onDecide={onDecide} />)
  expect(screen.getByText('git status --short')).toBeInTheDocument()
  expect(screen.getByText('This machine')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Run once' }))
  await userEvent.click(screen.getByRole('button', { name: 'Always run git status' }))
  await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
  expect(onDecide.mock.calls.map(c => c[0])).toEqual(['once', 'always', 'reject'])
})

test('a row from before 0.2.1 still shows the Docker image it was to run in; a non-root folder is shown', () => {
  const proposed = command('k', 'r', { status: 'proposed', location: 'docker', image: 'python:3.12', cwd: 'pkg' })
  render(<CommandApproval command={proposed} onDecide={vi.fn()} />)
  expect(screen.getByText('Docker · python:3.12')).toBeInTheDocument()
  expect(screen.getByText('in pkg')).toBeInTheDocument()
})

test('the approval card of a command whose folder is not known names no folder', () => {
  // A CLI ran it with its own shell: where, KOLONİ was not told (cwd is null, not ".").
  const unknown = command('k', 'r', {
    status: 'proposed',
    origin: 'cli',
    cwd: null,
    command: 'npm test',
    suggested_prefix: '',
  })
  const { container, unmount } = render(<CommandApproval command={unknown} onDecide={vi.fn()} />)
  const where = container.querySelector('.cmd-approval-where')
  expect(where).toHaveTextContent(/^This machine\s*run by the CLI itself, with its own shell$/)
  expect(screen.queryByText(/^in\b/)).not.toBeInTheDocument()
  expect(container).not.toHaveTextContent(/\bin (null|undefined|\.)/)
  unmount()
  // the project folder itself is known, and needs no line either
  const { container: root, unmount: rootGone } = render(
    <CommandApproval command={command('k', 'r', { status: 'proposed' })} onDecide={vi.fn()} />,
  )
  expect(root.querySelector('.cmd-approval-where')).toHaveTextContent(/^This machine\s*stops after 120s$/)
  rootGone()
  // 0.1.11: 0 is no limit - never "stops after 0s"
  const { container: none } = render(
    <CommandApproval command={command('k', 'r', { status: 'proposed', timeout_seconds: 0 })} onDecide={vi.fn()} />,
  )
  expect(none.querySelector('.cmd-approval-where')).toHaveTextContent(/^This machine\s*no time limit$/)
})

test('a command the server offers no rule for cannot be remembered', () => {
  const proposed = command('k', 'r', { status: 'proposed', command: 'pytest && rm -rf build', suggested_prefix: '' })
  render(<CommandApproval command={proposed} onDecide={vi.fn()} />)
  expect(screen.queryByRole('button', { name: /Always run/ })).not.toBeInTheDocument()
  expect(screen.getByText('This command is asked every time.')).toBeInTheDocument()
})

test('a command asked because web is off offers no rule, and says it is asked every time while web is off (K-web-komut)', () => {
  // The server's flag, with no rule offered: never read off the reason's words, which a CLI could write.
  const why =
    'web is off on the Tools page (http_request is off); this command reaches the internet: curl - asked at every level'
  const proposed = command('k', 'r', {
    status: 'proposed',
    command: 'curl https://example.com',
    suggested_prefix: '',
    web_off: true,
  })
  render(<CommandApproval command={proposed} why={why} onDecide={vi.fn()} />)
  expect(screen.getByRole('note')).toHaveTextContent(why)
  expect(screen.queryByRole('button', { name: /Always run/ })).not.toBeInTheDocument()
  expect(screen.getByText('This command is asked every time while web is off.')).toBeInTheDocument()
  // the same words from a CLI, without the flag, change nothing
  cleanup()
  render(
    <CommandApproval
      command={{ ...proposed, suggested_prefix: 'curl', web_off: false }}
      why={why}
      onDecide={vi.fn()}
    />,
  )
  expect(screen.getByRole('button', { name: 'Always run curl' })).toBeInTheDocument()
})

test('a command that cannot be taken back says what it does', () => {
  const proposed = command('k', 'r', {
    status: 'proposed',
    command: 'rm -rf build',
    suggested_prefix: '',
    danger: 'Deletes files or disks.',
  })
  render(<CommandApproval command={proposed} onDecide={vi.fn()} />)
  expect(screen.getByRole('note')).toHaveTextContent('Deletes files or disks.')
  expect(screen.queryByRole('button', { name: /Always run/ })).not.toBeInTheDocument()
})

test('an ordinary command shows no warning', () => {
  render(<CommandApproval command={command('k', 'r', { status: 'proposed' })} onDecide={vi.fn()} />)
  expect(screen.queryByRole('note')).not.toBeInTheDocument()
})

test.each<[Partial<Command>, string, string]>([
  [{ status: 'running', exit_code: null, preview_url: null }, 'starting…', 'accent'],
  [{ status: 'running', exit_code: null, preview_url: 'http://localhost:5173/' }, 'running', 'accent'],
  [{ status: 'killed', exit_code: null }, 'stopped', 'muted'],
  [{ status: 'exited', exit_code: 1 }, 'exited 1', 'del'],
  [{ status: 'interrupted', exit_code: null }, 'stopped when KOLONİ closed', 'muted'],
])('a server (slice 42b): %o reads "%s"', (over, label, tone) => {
  expect(commandStatus(command('k', 'r', { keep_running: true, ...over }))).toEqual({ label, tone })
})

test('the card of a command that keeps running says so, and offers no rule: it is asked every time', () => {
  const server = command('k', 'r', {
    status: 'proposed',
    command: 'npm run dev',
    keep_running: true,
    suggested_prefix: '',
  })
  const { container } = render(<CommandApproval command={server} onDecide={vi.fn()} />)
  expect(container.querySelector('.cmd-approval-where')).toHaveTextContent(
    /^This machine\s*keeps running, serves a page$/,
  )
  expect(screen.queryByRole('button', { name: /Always run/ })).not.toBeInTheDocument()
  expect(screen.getByText('This command is asked every time.')).toBeInTheDocument()
})

test('buttons lock while a decision is sent and a refusal is shown', async () => {
  const onDecide = vi.fn().mockRejectedValue({ detail: 'this command is no longer waiting for a decision' })
  render(<CommandApproval command={command('k', 'r', { status: 'proposed' })} onDecide={onDecide} />)
  await userEvent.click(screen.getByRole('button', { name: 'Run once' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('no longer waiting')
  expect(screen.getByRole('button', { name: 'Run once' })).toBeEnabled()
})

test('the allow list shows the rules and removes one', async () => {
  const onRemove = vi.fn()
  const rules = [
    { id: 'a', conversation_id: 'c', prefix: 'pytest', danger: '', created_at: 't' },
    { id: 'b', conversation_id: 'c', prefix: 'git status', danger: '', created_at: 't' },
  ]
  render(<AllowList rules={rules} onRemove={onRemove} />)
  expect(screen.getByText('pytest')).toBeInTheDocument()
  expect(screen.queryByText(/covers nothing now/)).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Remove rule git status' }))
  expect(onRemove).toHaveBeenCalledWith('b')
})

test('a rule kept for a command that deletes says it covers nothing now, and can be removed', async () => {
  const onRemove = vi.fn()
  const rules = [{ id: 'a', conversation_id: 'c', prefix: 'rm', danger: 'Deletes files or disks.', created_at: 't' }]
  render(<AllowList rules={rules} onRemove={onRemove} />)
  expect(screen.getByText('covers nothing now - it deletes or names a secret')).toHaveAttribute(
    'title',
    'Deletes files or disks.',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Remove rule rm' }))
  expect(onRemove).toHaveBeenCalledWith('a')
})

test('with no rules the allow list draws nothing', () => {
  const { container } = render(<AllowList rules={[]} onRemove={vi.fn()} />)
  expect(container).toBeEmptyDOMElement()
})

test('a CLI’s own command whose call failed reads as failed, not "exit code not reported"', () => {
  const ended = command('k', 'r', { origin: 'cli', status: 'exited', exit_code: null })
  const { rerender } = render(<CommandRow command={ended} failed />)
  expect(screen.getByText('failed (its CLI said so)')).toBeInTheDocument()
  rerender(<CommandRow command={ended} />)
  expect(screen.getByText('ended · exit code not reported')).toBeInTheDocument()
})

// K-yargıç: at Full auto a harmful-looking command is first checked against what the user wrote.
const RULE = 'You may delete build/ and dist/.'
const judged = (over: Partial<NonNullable<Command['judged']>>) => ({
  kind: '' as const,
  verdict: 'run' as const,
  quote: '',
  source: '' as const,
  why: '',
  model: 'Fast · quick',
  seen: false,
  ...over,
})

test('a command the check of your words let run says so, with your line and where it is', () => {
  render(
    <CommandRow
      command={command('k', 'r', {
        command: 'rm -rf build',
        judged: judged({ quote: RULE, source: 'rules', why: 'It names build/.' }),
      })}
    />,
  )
  expect(screen.getByText(`Ran without asking · your rule: “${RULE}” (This project’s rules)`)).toBeInTheDocument()
})

test('a command a line of yours forbids says it was not run, with that line and where it is', () => {
  const quote = 'Never push to main.'
  render(
    <CommandRow
      command={command('k', 'r', {
        status: 'refused',
        command: 'git push origin main',
        judged: judged({ verdict: 'refuse', quote, source: 'rules' }),
      })}
    />,
  )
  expect(screen.getByText(`Not run · your rule: “${quote}” (This project’s rules)`)).toBeInTheDocument()
  expect(screen.getByText('refused')).toBeInTheDocument()
})

// (Its line says what happened, by the record's kind: a push let go on the push question, on the judge's reading, with the
// judge's why - it was never "Not run"; an old record of the words check reads as it was kept; an old card's record on
// a row that ran says nothing.)
test.each([
  [
    judged({ kind: 'risk', verdict: 'fine', quote: 'Push it.', source: 'message', why: 'They asked for it.' }),
    'exited',
    "Ran on KOLONİ's judge's reading - it quoted: “Push it.” · judge: They asked for it.",
  ],
  [
    judged({ kind: 'words', verdict: 'refuse', quote: 'Never push to main.', source: 'rules' }),
    'refused',
    'Not run · your rule: “Never push to main.” (This project’s rules)',
  ],
  [judged({ kind: 'said', verdict: 'ask', quote: 'Push it.', source: 'message', model: '' }), 'exited', null],
  // (a record of a push on a command that was not let go - refused, turned down, on its card - says nothing of a word)
  [judged({ kind: 'risk', verdict: 'fine', quote: 'Push it.', source: 'message' }), 'refused', null],
] as const)('a record’s line under its row says what happened (%#)', (record, status, line) => {
  render(<CommandRow command={command('k', 'r', { status, command: 'git push', judged: record })} />)
  if (line) expect(screen.getByText(line)).toBeInTheDocument()
  expect(screen.queryAllByText(/your rule|it quoted/)).toHaveLength(line ? 1 : 0)
})

// (20 Dec 2026: a pull request's row says so, a sub-agent's push names it, and a yes that quoted no sentence says that
// - an ordinary command's "fine" says nothing)
test.each([
  [
    judged({ kind: 'risk', verdict: 'fine', unjudged: 'no judge model', pr: { branch: 'x', into: 'main' } }),
    "KOLONİ's judge could not look at this pull request (no judge model): it went on the Orchestrator's own reading of the user's words",
  ],
  [
    judged({ kind: 'risk', verdict: 'fine', quote: 'Push it.', source: 'message', why: 'Asked.', by: 'Coder' }),
    "Ran on KOLONİ's judge's reading - it quoted: “Push it.” · judge: Asked. · by Coder",
  ],
  [judged({ kind: 'risk', verdict: 'fine', quote: '', source: 'message' }), "Ran on KOLONİ's judge's yes"],
  [judged({ kind: 'risk', verdict: 'fine' }), null],
] as const)('a push’s or a pull request’s line under its row (%#)', (record, line) => {
  const view = render(<CommandRow command={command('k', 'r', { command: 'git push', judged: record })} />)
  if (line) expect(screen.getByText(line)).toBeInTheDocument()
  else expect(view.container.querySelector('.tool-row-note')).toBeNull()
})

// (0.2.1: where the judge could not look, the push went on the Orchestrator's own reading - said plainly; a push
// refused says why, in KOLONİ's words)
test('a push the judge could not look at, and one refused, say so under the row', () => {
  const view = render(
    <CommandRow
      command={command('k', 'r', {
        command: 'git push',
        judged: judged({ kind: 'risk', verdict: 'fine', unjudged: 'it did not answer in time, or its request failed' }),
      })}
    />,
  )
  expect(
    screen.getByText(
      "KOLONİ's judge could not look at this push (it did not answer in time, or its request failed): it went on the Orchestrator's own reading of the user's words",
    ),
  ).toBeInTheDocument()
  view.unmount()
  render(
    <CommandRow
      command={command('k', 'r', {
        status: 'refused',
        command: 'git push',
        judged: judged({
          kind: 'risk',
          verdict: 'refuse',
          not_pushed: true,
          why: 'the user’s sentence says not to push',
        }),
      })}
    />,
  )
  expect(screen.getByText('Not pushed: the user’s sentence says not to push')).toBeInTheDocument()
  expect(screen.queryByText(/KOLONİ's judge refused/)).toBeNull()
})

test('a pull request’s row shows its title and body as they were sent, once it is decided', () => {
  const said =
    'It reaches beyond this machine (gh) and opens this pull request, as it is sent:\nAdd halve\n\nWhat it does.'
  const one = (status: Command['status']) =>
    command('k', 'r', { status, command: 'gh pr create --head x --base main', danger: said })
  const view = render(<CommandRow command={one('exited')} />)
  expect(screen.getByLabelText('The pull request it sends')).toHaveTextContent('Add halve What it does.')
  view.unmount()
  render(<CommandRow command={one('proposed')} />)
  expect(screen.queryByLabelText('The pull request it sends')).toBeNull()
})

test('a card is “Run this command?” with Run once', () => {
  render(
    <CommandApproval command={command('k', 'r', { status: 'proposed', command: 'git push' })} onDecide={vi.fn()} />,
  )
  expect(screen.getByText('Run this command?')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Run once' })).toBeInTheDocument()
})

// (0.2.0: Check what I said first is gone - a card kept from before with its record, quoting your sentence or saying
// nothing of yours covered it, is the plain card)
test.each([
  judged({ kind: 'said', verdict: 'ask', quote: 'Push it.', source: 'message', model: '' }),
  judged({ kind: 'words', verdict: 'ask', why: 'Run it: the user surely meant it.' }),
])('an old card of the words check is the plain card', judgedThen => {
  render(
    <CommandApproval
      command={command('k', 'r', { status: 'proposed', command: 'git push', judged: judgedThen })}
      onDecide={vi.fn()}
    />,
  )
  expect(screen.getByText('Run this command?')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Run once' })).toBeInTheDocument()
  expect(screen.queryByText(/Nothing you said|You said|surely meant it/)).not.toBeInTheDocument()
})

test('a delete KOLONİ found disposable offers Allow such deletes in every project, until the app allows them', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const asked = command('k', 'r', {
    status: 'proposed',
    command: 'rm -rf build',
    suggested_prefix: '',
    danger: 'Deletes files or disks.',
    disposable: { what: 'build folder build', unasked: false },
  })
  const projectAllows = (allows: boolean) => {
    useApp.setState({ conv: convState({ conversation: { ...convState().conversation, project_id: 'p' } }) })
    useSettings.setState({ settings: { ...appSettings, disposable_deletes: allows } })
  }
  projectAllows(false)
  const { unmount } = render(<CommandApproval command={asked} onDecide={onDecide} />)
  await userEvent.click(screen.getByRole('button', { name: 'Allow such deletes in every project' }))
  expect(onDecide).toHaveBeenCalledWith('disposable')
  // (it says what it turns on: every project's, and where it is turned off)
  expect(screen.getByText(/^KOLONİ checked build folder build: disposable\./)).toHaveTextContent(
    /Allow such deletes in every project runs this one, and from now on, in every project, .* Settings › When you’re asked \(under More\) turns it off\./,
  )
  unmount()
  projectAllows(true)
  render(<CommandApproval command={asked} onDecide={onDecide} />)
  expect(screen.queryByRole('button', { name: /Allow such deletes/ })).not.toBeInTheDocument()
  cleanup()
  // (one KOLONİ did not find disposable has no such button, whatever its words)
  projectAllows(false)
  render(<CommandApproval command={{ ...asked, disposable: null }} onDecide={onDecide} />)
  expect(screen.queryByRole('button', { name: /Allow such deletes/ })).not.toBeInTheDocument()
  expect(screen.getByText('This command is asked every time.')).toBeInTheDocument()
})

test('Allow such deletes is sent as the approval’s own word, and the app’s settings are read again', async () => {
  const post = vi.spyOn(api, 'post').mockResolvedValue({} as never)
  const get = vi.spyOn(api, 'get').mockResolvedValue([] as never)
  await useApp.getState().decideCommand('k', 'disposable')
  expect(post).toHaveBeenCalledWith('/commands/k/approve', { remember: false, disposable: true })
  expect(get).toHaveBeenCalledWith('/settings')
  await useApp.getState().decideCommand('k', 'once')
  expect(post).toHaveBeenLastCalledWith('/commands/k/approve', { remember: false, disposable: false })
  post.mockRestore()
  get.mockRestore()
})

test('a test command the Orchestrator named asks “Use it?” with two answers, and says what Use it means', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const asked = command('k', 'r', {
    status: 'proposed',
    command: 'npm test',
    cwd: 'web',
    suggested_prefix: '',
    use_it: true,
  })
  const { container, unmount } = render(<CommandApproval command={asked} onDecide={onDecide} />)
  expect(container.querySelector('.cmd-approval-kicker')).toHaveTextContent(
    'The Orchestrator says this project’s tests run with npm test (in web/). Use it?',
  )
  expect(screen.getAllByRole('button').map(one => one.textContent)).toEqual(['Use it', 'Not this'])
  expect(
    screen.getByText(
      'Use it: it becomes this project’s test command, and runs without asking whenever the tests are run, in every chat of this project. You can change that on the Project page.',
    ),
  ).toBeInTheDocument()
  expect(screen.queryByText(/Always run|Run once|Reject/)).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Use it' }))
  expect(onDecide).toHaveBeenLastCalledWith('always')
  await userEvent.click(screen.getByRole('button', { name: 'Not this' }))
  expect(onDecide).toHaveBeenLastCalledWith('reject')
  unmount()
  // (at the root no folder is said; what went wrong is said on it)
  render(<CommandApproval command={{ ...asked, cwd: '.' }} onDecide={vi.fn().mockRejectedValue(new Error('gone'))} />)
  expect(document.querySelector('.cmd-approval-kicker')).toHaveTextContent(
    /^The Orchestrator says this project’s tests run with npm test\. Use it\?$/,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Use it' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('gone')
})

test('Use it is sent as Always run is, Not this as Reject - the server keeps no rule for its card', async () => {
  const post = vi.spyOn(api, 'post').mockResolvedValue({} as never)
  await useApp.getState().decideCommand('k', 'always')
  expect(post).toHaveBeenCalledWith('/commands/k/approve', { remember: true, disposable: false })
  await useApp.getState().decideCommand('k', 'reject')
  expect(post).toHaveBeenLastCalledWith('/commands/k/reject')
  post.mockRestore()
})

/** A card of Full auto's judge (0.1.9), as the server sends it: its sentence the card's reason, no rule offered. */
const judgeCard = (over: Partial<Command> = {}) =>
  command('k', 'r', {
    status: 'proposed',
    command: 'python gen.py',
    suggested_prefix: '',
    danger: "KOLONİ's judge: It sends .env away.",
    judged: judged({ kind: 'risk', verdict: 'risky', why: 'It sends .env away.', model: 'Local · quick' }),
    keeps_line: true,
    ...over,
  })

test('a card of Full auto’s judge says its sentence, offers no Always run, and its box keeps the line here', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const { unmount } = render(<CommandApproval command={judgeCard()} onDecide={onDecide} />)
  expect(screen.getByText("KOLONİ's judge: It sends .env away.")).toHaveAttribute('role', 'note')
  expect(screen.queryByRole('button', { name: /^Always run/ })).toBeNull()
  expect(screen.getByText('No rule lets a command past Full auto’s judge, so none is offered.')).toBeInTheDocument()
  expect(screen.queryByText('This command is asked every time.')).toBeNull()
  const keep = screen.getByRole('checkbox', { name: 'Don’t ask about this line again here' })
  expect(keep).not.toBeChecked()
  await userEvent.click(screen.getByRole('button', { name: 'Run once' }))
  expect(onDecide).toHaveBeenLastCalledWith('once')
  await userEvent.click(keep)
  await userEvent.click(screen.getByRole('button', { name: 'Run once' }))
  expect(onDecide).toHaveBeenLastCalledWith('line')
  unmount()
  // (no box where the server keeps nothing for the line: the judge did not look, or KOLONİ does not know all the
  // line runs)
  render(<CommandApproval command={judgeCard({ keeps_line: false, judged: null })} onDecide={onDecide} />)
  expect(screen.queryByRole('checkbox', { name: /Don’t ask about this line/ })).toBeNull()
  expect(screen.getByText('No rule lets a command past Full auto’s judge, so none is offered.')).toBeInTheDocument()
})

test('Don’t ask about this line again here is sent as the approval’s own word', async () => {
  const post = vi.spyOn(api, 'post').mockResolvedValue({} as never)
  await useApp.getState().decideCommand('k', 'line')
  expect(post).toHaveBeenCalledWith('/commands/k/approve', { remember: false, disposable: false, remember_line: true })
  post.mockRestore()
})

test('once its card is answered, the judge’s sentence stays under the row - not while it waits, nor for a fine', () => {
  const line = "KOLONİ's judge: It sends .env away."
  const { rerender } = render(<CommandRow command={judgeCard()} />)
  expect(screen.queryByText(line)).toBeNull()
  rerender(<CommandRow command={judgeCard({ status: 'exited', exit_code: 0 })} />)
  expect(screen.getByText(line)).toHaveAttribute('title', 'Local · quick')
  rerender(<CommandRow command={judgeCard({ status: 'rejected' })} />)
  expect(screen.getByText(line)).toBeInTheDocument()
  rerender(
    <CommandRow
      command={judgeCard({ status: 'exited', exit_code: 0, judged: judged({ kind: 'risk', verdict: 'fine' }) })}
    />,
  )
  expect(screen.queryByText(/KOLONİ's judge/)).toBeNull()
})

test('a command Full auto’s judge refused says so under its row, with its sentence', () => {
  const refused = judgeCard({ status: 'refused', danger: '', judged: judged({ kind: 'risk', verdict: 'refuse' }) })
  const { rerender } = render(
    <CommandRow command={{ ...refused, judged: { ...refused.judged!, why: 'It sends .env away.' } }} />,
  )
  expect(screen.getByText("KOLONİ's judge refused: It sends .env away.")).toBeInTheDocument()
  expect(screen.getByText('refused')).toBeInTheDocument()
  rerender(<CommandRow command={refused} />)
  expect(screen.getByText("KOLONİ's judge refused: it gave no reason")).toBeInTheDocument()
})

test('a delete that ran with no card as disposable says so on its row', () => {
  const { unmount } = render(
    <CommandRow
      command={command('k', 'r', {
        command: 'rm -rf build',
        disposable: { what: 'build folder build', unasked: true },
      })}
    />,
  )
  expect(screen.getByText('Ran without asking · disposable: build folder build')).toBeInTheDocument()
  unmount()
  render(
    <CommandRow
      command={command('k', 'r', {
        command: 'rm -rf build',
        disposable: { what: 'build folder build', unasked: false },
      })}
    />,
  )
  expect(screen.queryByText(/Ran without asking/)).not.toBeInTheDocument()
})

test('a delete that ran with no card as disposable and failed says it failed, not that it deleted', () => {
  const free = { what: 'build folder build', unasked: true }
  const { unmount } = render(
    <CommandRow command={command('k', 'r', { command: 'rm -rf build', disposable: free, exit_code: 1 })} />,
  )
  expect(
    screen.getByText('Ran without asking as disposable (build folder build) and failed: exit 1'),
  ).toBeInTheDocument()
  unmount()
  const view = render(
    <CommandRow
      command={command('k', 'r', {
        command: 'rm -rf build',
        disposable: free,
        status: 'failed_to_start',
        exit_code: null,
      })}
    />,
  )
  expect(
    screen.getByText('Ran without asking as disposable (build folder build) and did not start'),
  ).toBeInTheDocument()
  view.unmount()
  // (a CLI's that did not report its exit code: not said to have failed)
  render(
    <CommandRow
      command={command('k', 'r', { command: 'rm -rf build', disposable: free, origin: 'cli', exit_code: null })}
    />,
  )
  expect(screen.getByText('Ran without asking · disposable: build folder build')).toBeInTheDocument()
})

test('a time limit is said as the Inspector says it: seconds, none (0.1.11), or a CLI’s own', () => {
  expect(timeLimit(command('k', 'r', { timeout_seconds: 120 }))).toBe('120s')
  expect(timeLimit(command('k', 'r', { timeout_seconds: 0 }))).toBe('none')
  expect(timeLimit(command('k', 'r', { timeout_seconds: 0, origin: 'cli' }))).toBe('its CLI’s own')
})
