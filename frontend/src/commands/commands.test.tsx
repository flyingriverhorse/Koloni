import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Command } from '../api/types'
import { command } from '../test-fixtures'
import { AllowList } from './AllowList'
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

/** A card of Full auto's judge from before 0.2.1, as the server sends it: its sentence the card's reason. */
const judgeCard = (over: Partial<Command> = {}) =>
  command('k', 'r', {
    status: 'proposed',
    command: 'python gen.py',
    suggested_prefix: '',
    danger: "KOLONİ's judge: It sends .env away.",
    judged: judged({ kind: 'risk', verdict: 'risky', why: 'It sends .env away.', model: 'Local · quick' }),
    ...over,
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

test('an old chat’s command that ran on your Allow on Not done (before 0.2.1) still says so on its row', () => {
  const ran = judgeCard({ status: 'exited', danger: '', judged: judged({ kind: 'risk', verdict: 'allowed' }) })
  render(<CommandRow command={{ ...ran, judged: { ...ran.judged!, by: 'you', why: '' } }} />)
  expect(screen.getByText('Ran on your Allow (Not done, before 0.2.1)')).toBeInTheDocument()
  expect(screen.queryByText(/KOLONİ's judge refused/)).toBeNull()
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

test('an old chat’s card that still waits reads as its row - no buttons, the judge’s sentence once it is decided (0.2.1)', () => {
  const line = "KOLONİ's judge: It sends .env away."
  const { rerender } = render(<CommandRow command={judgeCard()} />)
  expect(screen.queryByRole('button', { name: 'Run once' })).toBeNull()
  expect(screen.getByText(line)).toBeInTheDocument()
  rerender(
    <CommandRow
      command={judgeCard({ status: 'exited', exit_code: 0, judged: judged({ kind: 'risk', verdict: 'fine' }) })}
    />,
  )
  expect(screen.queryByText(/KOLONİ's judge/)).toBeNull()
})

test('a command a code limit kept from running says “Not run” and why; what KOLONİ saw is under a judged one', () => {
  const limited = judged({ kind: 'risk', verdict: 'refuse', why: 'it changes .koloni', not_run: true })
  const { rerender } = render(<CommandRow command={command('k', 'r', { status: 'refused', judged: limited })} />)
  expect(screen.getByText('Not run: it changes .koloni')).toBeInTheDocument()
  const saw = judged({
    kind: 'risk',
    verdict: 'refuse',
    why: 'It reads a key.',
    facts: ['it names a file named like a secret: [".env"]'],
  })
  rerender(<CommandRow command={command('k', 'r', { status: 'refused', judged: saw })} />)
  expect(screen.getByText("KOLONİ's judge refused: It reads a key.")).toBeInTheDocument()
  expect(screen.getByText('KOLONİ saw: it names a file named like a secret: [".env"]')).toBeInTheDocument()
  const unlooked = judged({
    kind: 'risk',
    verdict: 'unasked',
    why: "KOLONİ's judge could not look (it did not answer in time): it ran on the agent's own reading",
  })
  rerender(<CommandRow command={command('k', 'r', { status: 'exited', exit_code: 0, judged: unlooked })} />)
  expect(
    screen.getByText(/could not look \(it did not answer in time\): it ran on the agent's own reading/),
  ).toBeInTheDocument()
})
