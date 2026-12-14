import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Message } from '../api/types'
import { assistantMessage, convState } from '../test-fixtures'
import { checkedOf } from './checked'
import { CheckedSection } from './CheckedSection'

type Row = NonNullable<Message['checked']>[number]
const row = (state: Row['state'], text: string, more: Partial<Row> = {}): Row => ({
  kind: 'tests',
  state,
  text,
  command: null,
  started_at: null,
  ...more,
})
const checked = (rows: Row[]): Message => ({
  ...assistantMessage('k', 'r', rows.map(one => one.text).join('\n')),
  role: 'checked',
  agent_id: null,
  checked: rows,
})

const FAILED = row('failed', 'Tests failed: pytest -q - 1 failed, 3 passed', { command: 'pytest -q' })

test('renders one line a row with its state', () => {
  render(
    <CheckedSection
      message={checked([
        row('passed', 'Tests passed: pytest -q - 4 passed'),
        FAILED,
        row('not_run', 'No test command: nothing was run'),
        row('note', 'Sent back to fix: 1 of 2 rounds', { kind: 'rounds' }),
      ])}
      over
      latest={false}
    />,
  )
  const section = screen.getByRole('region', { name: 'Checked' })
  const lines = Array.from(section.querySelectorAll('li'))
  expect(lines.map(line => [line.dataset.state, line.textContent])).toEqual([
    ['passed', '✓Tests passed: pytest -q - 4 passed'],
    ['failed', '✗Tests failed: pytest -q - 1 failed, 3 passed'],
    ['not_run', '–No test command: nothing was run'],
    ['note', '–Sent back to fix: 1 of 2 rounds'],
  ])
})

test('a whole suite gone on after the answer ticks its clock, and Stop this check stops it', async () => {
  vi.useFakeTimers({ now: Date.parse('2026-11-22T10:02:14Z'), toFake: ['Date', 'setInterval', 'clearInterval'] })
  try {
    const post = vi.spyOn(api, 'post').mockResolvedValue({} as never)
    const running = row('running', 'Full tests running: pytest -q', {
      command: 'pytest -q',
      started_at: '2026-11-22T10:00:00+00:00',
    })
    render(
      <CheckedSection
        message={checked([row('passed', 'Related tests passed: pytest -q t.py - 3 passed'), running])}
        over
        latest
      />,
    )
    const line = () => screen.getByRole('region', { name: 'Checked' }).querySelector('[data-state=running]')
    expect(line()).toHaveTextContent('…Full tests running: pytest -q (2:14)')
    act(() => vi.advanceTimersByTime(3000))
    expect(line()).toHaveTextContent('(2:17)')
    await userEvent.click(screen.getByRole('button', { name: 'Stop this check' }), {
      advanceTimers: vi.advanceTimersByTime,
    })
    expect(post).toHaveBeenCalledWith('/runs/r/check/stop')
  } finally {
    vi.useRealTimers()
    vi.restoreAllMocks()
  }
})

test('waiting for the machine it has no clock; with nothing running, no Stop', () => {
  const { rerender } = render(
    <CheckedSection
      message={checked([row('running', 'Full tests waiting for another test run to end: pytest -q')])}
      over
      latest
    />,
  )
  expect(screen.getByRole('region', { name: 'Checked' })).not.toHaveTextContent('(0:')
  expect(screen.getByRole('button', { name: 'Stop this check' })).toBeVisible()
  rerender(<CheckedSection message={checked([FAILED])} over latest />)
  expect(screen.queryByRole('button', { name: 'Stop this check' })).toBeNull()
})

test('nothing without a checked message, or while the turn runs', () => {
  const { container, rerender } = render(<CheckedSection message={undefined} over latest />)
  expect(container).toBeEmptyDOMElement()
  rerender(<CheckedSection message={checked([FAILED])} over={false} latest />)
  expect(container).toBeEmptyDOMElement()
  const state = convState({ messages: [assistantMessage('a', 'r', 'done'), checked([FAILED])] })
  expect(checkedOf(state, 'r')?.id).toBe('k')
  expect(checkedOf(state, 'other')).toBeUndefined()
})

test('off for this chat: one line says so, nothing else', () => {
  render(
    <CheckedSection
      message={checked([row('note', 'Not checked: off for this chat', { kind: 'chat_off' })])}
      over
      latest
    />,
  )
  const lines = Array.from(screen.getByRole('region', { name: 'Checked' }).querySelectorAll('li'))
  expect(lines.map(li => li.textContent)).toEqual(['–Not checked: off for this chat'])
  expect(screen.queryByRole('button', { name: 'Fix it' })).toBeNull()
})

test('S2: a plain answer whose change no check ran on says so in sight, one line, no Fix it', () => {
  const said = "Not checked: no check ran after this answer's change (run_checks was not called)"
  render(<CheckedSection message={checked([row('note', said, { kind: 'not_checked' })])} over latest />)
  const lines = Array.from(screen.getByRole('region', { name: 'Checked' }).querySelectorAll('li'))
  expect(lines.map(li => li.textContent)).toEqual([`–${said}`])
  expect(screen.queryByRole('button', { name: 'Fix it' })).toBeNull()
})

test('CI commands offered: Run these approves them, on the latest turn only', async () => {
  const post = vi.spyOn(api, 'post').mockResolvedValue({ approved: 2 } as never)
  try {
    const name = 'a'.repeat(64)
    const offer = row(
      'note',
      'CI commands found: ruff check app, pytest -q - not run until you approve them once (Run these); a change to a workflow asks again',
      { kind: 'ci_offer', offer: name },
    )
    const { rerender } = render(<CheckedSection message={checked([offer])} over latest={false} />)
    expect(screen.queryByRole('button', { name: 'Run these' })).toBeNull()
    rerender(<CheckedSection message={checked([offer])} over latest />)
    await userEvent.click(screen.getByRole('button', { name: 'Run these' }))
    expect(post).toHaveBeenCalledWith('/runs/r/ci/approve', { offer: name }) // (exactly the lines this row showed)
    expect(await screen.findByRole('status')).toHaveTextContent('Approved: they run at the next check.')
  } finally {
    vi.restoreAllMocks()
  }
})

test('CL-329: a file changed while KOLONİ’s run went on - Put back is the user’s click, and says what it did', async () => {
  const post = vi.spyOn(api, 'post').mockResolvedValue({
    put_back: ['calc.py'],
    refused: [{ path: 'b.py', why: 'b.py changed again since KOLONİ’s run' }],
  } as never)
  try {
    render(
      <CheckedSection
        message={checked([
          row('note', 'Changed while KOLONİ’s run of ruff check . went on: calc.py, b.py', { kind: 'changed_during' }),
        ])}
        over
        latest={false}
      />,
    )
    expect(post).not.toHaveBeenCalled()
    // (CL-340: an older turn's button too - it is its own run's, said on it)
    expect(screen.getByRole('button', { name: 'Put back' })).toHaveAttribute(
      'title',
      expect.stringContaining('this check’s run'),
    )
    await userEvent.click(screen.getByRole('button', { name: 'Put back' }))
    expect(post).toHaveBeenCalledWith('/runs/r/check/put-back')
    expect(await screen.findByRole('status')).toHaveTextContent(
      'Put back: calc.py. Not put back: b.py changed again since KOLONİ’s run.',
    )
  } finally {
    vi.restoreAllMocks()
  }
})

test('a long section: a summary first, what ran and asks in sight, the notes folded a kind a line - each opens and closes', async () => {
  const post = vi.spyOn(api, 'post').mockResolvedValue({} as never)
  try {
    const offer = row('note', 'CI commands found: ruff check src - not run until you approve them once (Run these)', {
      kind: 'ci_offer',
      offer: 'o'.repeat(64),
    })
    const running = row('running', 'Full tests running: npm test', { command: 'npm test', started_at: null })
    const rows = [
      row('note', 'CI step Install: not run: it installs', { kind: 'ci' }),
      row('note', 'e2e not run: Browser tests', { kind: 'ci' }),
      row('note', 'and 12 more CI steps left out', { kind: 'ci' }),
      offer,
      row('passed', 'Tests passed: pytest -q - 4 passed', { command: 'pytest -q' }),
      FAILED,
      running,
      row('passed', 'notes/a.md: 5 links, all found', { kind: 'docs' }),
      row('passed', 'notes/b.md: 2 links, all found', { kind: 'docs' }),
      row('note', 'Coverage: not measured (no report)', { kind: 'coverage' }),
      row('note', 'No review: a small change (60 lines, 3 files)', { kind: 'review' }),
      row('note', 'New tests: tests/test_widget.py', { kind: 'test' }),
    ]
    render(<CheckedSection message={{ ...checked(rows), id: 'k-long' }} over latest />)
    const section = screen.getByRole('region', { name: 'Checked' })
    expect(section.querySelector('.checked-summary')?.textContent).toBe(
      '4 ran · 1 failed · 1 running · 1 waits for you · 6 notes',
    )
    expect(section.querySelector('.checked-failed')).toHaveTextContent('1 failed')
    // (in sight: what ran, runs and asks - in the server's order; the links one line)
    const shown = Array.from(section.querySelectorAll(':scope > ul > li.checked-row')).map(li => li.textContent)
    expect(shown).toEqual([
      `–${offer.text}`,
      '✓Tests passed: pytest -q - 4 passed',
      `✗${FAILED.text}`,
      `…${running.text}`,
      '–New tests: tests/test_widget.py',
    ])
    const folds = within(section).getAllByRole('button', { expanded: false })
    expect(folds.map(one => one.textContent)).toEqual([
      '✓ Links: 2 files, all found',
      'CI steps not run · 14',
      'Not checked · 2',
    ])
    expect(section).not.toHaveTextContent('it installs')
    // (a group of one is its row, as it is)
    expect(section).toHaveTextContent('New tests: tests/test_widget.py')
    await userEvent.click(folds[1])
    expect(folds[1]).toHaveAttribute('aria-expanded', 'true')
    const ci = Array.from(folds[1].closest('li')?.querySelectorAll('li') ?? []).map(li => li.textContent)
    expect(ci).toEqual([
      '–CI step Install: not run: it installs',
      '–e2e not run: Browser tests',
      '–and 12 more CI steps left out',
    ])
    await userEvent.click(folds[1])
    expect(folds[1]).toHaveAttribute('aria-expanded', 'false')
    expect(section).not.toHaveTextContent('it installs')
    // (the buttons at its foot still work)
    await userEvent.click(within(section).getByRole('button', { name: 'Run these' }))
    expect(post).toHaveBeenCalledWith('/runs/r/ci/approve', { offer: 'o'.repeat(64) })
    await userEvent.click(within(section).getByRole('button', { name: 'Stop this check' }))
    expect(post).toHaveBeenCalledWith('/runs/r/check/stop')
  } finally {
    vi.restoreAllMocks()
  }
})

test('a short section has no summary line; an opened group stays open while the chat is open', async () => {
  const rows = [
    row('passed', 'Tests passed: pytest -q - 2 passed', { command: 'pytest -q' }),
    row('note', 'No review: a small change (1 lines, 1 files)', { kind: 'review' }),
    row('note', 'Not checked: a test for the change switched off in Settings', { kind: 'kinds' }),
  ]
  const message = { ...checked(rows), id: 'k-short' }
  const { unmount } = render(<CheckedSection message={message} over latest={false} />)
  expect(document.querySelector('.checked-summary')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Not checked · 2' }))
  unmount()
  render(<CheckedSection message={message} over latest={false} />)
  expect(screen.getByRole('button', { name: 'Not checked · 2' })).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByRole('region', { name: 'Checked' })).toHaveTextContent('No review: a small change')
})

test('two runs of green link checks apart are two Links lines, each opened on its own', async () => {
  const docs = (text: string, state: Row['state'] = 'passed') => row(state, text, { kind: 'docs' })
  const rows = [
    docs('a.md: 1 link, all found'),
    docs('b.md: 2 links, all found'),
    docs('c.md: link to x.md not found', 'failed'),
    docs('d.md: 3 links, all found'),
    docs('e.md: 4 links, all found'),
  ]
  render(<CheckedSection message={{ ...checked(rows), id: 'k-links' }} over latest={false} />)
  const [first, second] = screen.getAllByRole('button', { name: /Links: 2 files, all found/ })
  await userEvent.click(first)
  expect([first, second].map(one => one.getAttribute('aria-expanded'))).toEqual(['true', 'false'])
  expect(screen.getByRole('region', { name: 'Checked' })).toHaveTextContent('b.md: 2 links, all found')
  expect(screen.getByRole('region', { name: 'Checked' })).not.toHaveTextContent('d.md')
})

test('0.1.14: Keep N as the count - on the drop of work in the project alone, the user’s word, gone once kept', async () => {
  const post = vi.spyOn(api, 'post').mockResolvedValue({} as never)
  try {
    const passed = row('passed', 'Tests passed: pytest -q - 3 passed', {
      command: 'pytest -q',
      counts: { passed: 3, failed: 0, skipped: 0, unit: null },
    })
    const drop = row('failed', 'Tests went from 4 to 3 (1 removed)', { command: 'pytest -q', reason: 'removed' })
    const { rerender } = render(<CheckedSection message={checked([passed, drop])} over latest />)
    await userEvent.click(screen.getByRole('button', { name: 'Keep 3 as the count' }))
    expect(post).toHaveBeenCalledWith('/runs/r/green/keep')
    // (an old record's work kept in a copy: no Keep N as the count)
    const held = row('failed', 'Not taken in: fewer of its tests run', {
      kind: 'not_taken',
      merge_id: 'm1',
      reason: 'removed',
    })
    rerender(<CheckedSection message={checked([passed, drop, held])} over latest />)
    expect(screen.queryByRole('button', { name: /as the count/ })).toBeNull()
    // (an old record's work held in a copy: no button - nothing of it is offered now)
    expect(screen.queryByRole('button', { name: 'Take in anyway' })).toBeNull()
    // (kept: the row says so, a note - no button left)
    const kept = {
      ...drop,
      state: 'note' as const,
      text: 'Tests went from 4 to 3 (1 removed) - kept as the count at your word',
    }
    rerender(<CheckedSection message={checked([passed, kept])} over latest />)
    expect(screen.queryByRole('button', { name: /as the count/ })).toBeNull()
    // (a failing test is no drop; and not on a turn before the latest)
    rerender(<CheckedSection message={checked([passed, FAILED])} over latest />)
    expect(screen.queryByRole('button', { name: /as the count/ })).toBeNull()
    rerender(<CheckedSection message={checked([passed, drop])} over latest={false} />)
    expect(screen.queryByRole('button', { name: /as the count/ })).toBeNull()
  } finally {
    vi.restoreAllMocks()
  }
})

test('0.2.0: an old chat’s end check - its rounds, work not taken in - reads as history: no Fix it, no Take in anyway', () => {
  const rows = [
    FAILED,
    row('failed', 'Sent back to fix: round 1', { kind: 'rounds' }),
    row('failed', 'Not taken in: its tests still fail - you decide (Fix it)', {
      kind: 'not_taken',
      merge_id: 'm1',
      question: 'Fix it?',
      reason: 'on_hold',
    }),
  ]
  render(<CheckedSection message={checked(rows)} over latest />)
  const section = screen.getByRole('region', { name: 'Checked' })
  expect(within(section).getByText('Sent back to fix: round 1')).toBeInTheDocument()
  expect(within(section).queryByRole('button', { name: 'Fix it' })).toBeNull()
  expect(within(section).queryByRole('button', { name: 'Take in anyway' })).toBeNull()
})
