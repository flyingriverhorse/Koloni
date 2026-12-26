import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import { memoryRecord, projectMemory } from '../test-fixtures'
import { MemoryPage } from './MemoryPage'
import { ago, alsoSaid, learnedBy, meter, notGiven, sourceOf, testEnded, triedLines, whereOf } from './memoryText'
import { TestRun } from './TestRun'
import { Ways } from './Ways'

const handlers = () => ({
  onReject: vi.fn().mockResolvedValue(undefined),
  onRestore: vi.fn().mockResolvedValue(undefined),
  onConfirm: vi.fn().mockResolvedValue(undefined),
  onCorrect: vi.fn().mockResolvedValue(undefined),
  onWrite: vi.fn().mockResolvedValue(undefined),
  onSaveRules: vi.fn().mockResolvedValue(undefined),
  onSaveProjectNotes: vi.fn().mockResolvedValue(undefined),
  onSavePreferences: vi.fn().mockResolvedValue(undefined),
  onAddPreference: vi.fn().mockResolvedValue(undefined),
  onReload: vi.fn().mockResolvedValue(undefined),
  onOlder: vi.fn().mockResolvedValue(undefined),
})

const BOX = 'Search what KOLONİ knows here'
const tabs = () => screen.getAllByRole('tab').map(one => one.textContent)
/** One of More's items. */
async function more(item: string | RegExp) {
  await userEvent.click(screen.getByRole('button', { name: 'More' }))
  await userEvent.click(screen.getByRole('menuitem', { name: item }))
}

const fact = memoryRecord('f1', {
  tier: 'fact',
  origin: 'user',
  text: 'The greeting is spelled merhaba.',
  source: { path: 'notes.md', start: 3, end: 4 },
})
const stale = memoryRecord('f2', {
  text: 'The port is 8790.',
  about: 'port',
  source: { path: 'config.ini', start: 2, end: 2 },
  source_state: 'changed',
  source_modified: '2026-10-05T12:00:00Z',
})

test('the words for a source, a test run and a day say what is known and no more', () => {
  expect(whereOf(fact)).toBe('notes.md:3-4')
  expect(sourceOf(fact)).toBe('source unchanged since noted')
  expect(sourceOf(stale)).toBe('source changed since noted: check again')
  expect(sourceOf({ source_state: 'none' })).toBe('no source')
  expect(meter(1240, 4000)).toBe('1 240 / 4 000 characters')
  const ran = { test: 'pytest -q', files: [], more_files: 0 }
  expect(testEnded({ ...ran, exit_code: 0 })).toBe('passed')
  expect(testEnded({ ...ran, exit_code: 2 })).toBe('failed (exit code 2)')
  expect(testEnded({ ...ran, exit_code: null })).toBe('how it ended is not known')
  const now = new Date(2026, 9, 20, 0, 30).getTime()
  const before = (days: number) => ago(new Date(2026, 9, 20 - days, 23, 0).toISOString(), now)
  expect([0, 1, 5, 21].map(before)).toEqual(['today', 'yesterday', '5 days ago', '3 weeks ago'])
  expect(before(90)).toMatch(/^on .*2026/)
})

test('a long test command is one line that opens to the whole; a short one stands as it is', async () => {
  const long = `cd shop &&\n${'export PORT=1 && '.repeat(9)}pytest -q`
  const { container, rerender } = render(<TestRun proof={{ test: long, exit_code: 0, files: [], more_files: 0 }} />)
  const whole = container.querySelector('pre')!
  expect(whole).not.toBeVisible()
  await userEvent.click(screen.getByText(/, passed/))
  expect(whole).toBeVisible()
  expect(whole.textContent).toBe(long)
  rerender(<TestRun proof={{ test: 'pytest -q', exit_code: 1, files: [], more_files: 0 }} />)
  expect(container).toHaveTextContent('pytest -q, failed (exit code 1)')
  expect(container.querySelector('details')).toBeNull()
})

test('a sentence’s line says whose it is, from when, what you said of it - and why it is not given', () => {
  const now = new Date('2026-10-06T10:00:00Z').getTime()
  const said = (over: object) => {
    const record = memoryRecord('n', over)
    return [learnedBy(record, now), ...alsoSaid(record, now)].join(', ')
  }
  expect(said({})).toBe('Orchestrator learned this yesterday')
  expect(said({ agent_name: 'Coder', tier: 'fact', unattended: true })).toBe(
    'Coder learned this yesterday, kept by you, with nobody watching',
  )
  expect(said({ origin: 'user', tier: 'fact' })).toBe('You wrote this yesterday')
  expect(said({ origin: 'user', tier: 'fact', decided_how: 'feedback' })).toBe('You said this at a card yesterday')
  expect(said({ origin: 'auto' })).toBe('KOLONİ’s summariser noted this yesterday')
  expect(said({ decided_how: 'confirmed', decided_at: '2026-10-06T09:00:00Z' })).toBe(
    'Orchestrator learned this yesterday, still true, you said today',
  )
  const word = { ...stale, source_state: 'confirmed' as const, decided_how: 'restored' as const }
  expect(said({ ...word, checked_how: 'the user said on 2026-10-05 that it is still true' })).toMatch(
    /, you said on .*5.* that it is still true$/,
  )
  expect(notGiven(stale)).toBe('config.ini changed since. Agents are not given this at the start until you look.')
  expect(notGiven({ ...stale, not_in_project: true })).toMatch(
    /^It rests on an agent’s work that is not in the project/,
  )
  expect(notGiven(memoryRecord('n'))).toBeNull()
})

test('what was tried is told a step a line, marked only where a line’s own last word says how it ended', () => {
  const told =
    '1. Another encoding: the same test failed.\n\n2. Header row first: the test passed.\n- Nothing else worked.\nTen files.'
  expect(triedLines(told)).toEqual([
    { text: 'Another encoding: the same test failed.', ended: 'bad' },
    { text: 'Header row first: the test passed.', ended: 'ok' },
    { text: 'Nothing else worked.', ended: null },
    { text: 'Ten files.', ended: null },
  ])
})

test('three tabs: how many sentences, what waits in your rules, which sources may be old; arrows go round; what is typed in one stays', async () => {
  const onPart = vi.fn()
  const suggested = memoryRecord('s1', { tier: 'preference', status: 'proposed', text: 'short answers' })
  const props = {
    ...handlers(),
    memory: projectMemory({ core: [fact], journal: [stale], suggestions: [suggested] }),
    onPart,
    old: 2,
    sourcesPart: <p>the sources</p>,
  }
  const { rerender } = render(<MemoryPage {...props} />)
  expect(tabs()).toEqual(['Learned 2', 'Your rules 1 waits', 'Sources 2 may be old'])
  const [learned, rules, sources] = screen.getAllByRole('tab')
  expect(learned).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByText('the sources')).not.toBeVisible()
  learned.focus()
  await userEvent.keyboard('{ArrowRight}')
  expect(rules).toHaveFocus()
  expect(rules).toHaveAttribute('aria-selected', 'true')
  await userEvent.type(screen.getByLabelText('Rules'), 'Sign off.')
  rules.focus()
  await userEvent.keyboard('{End}')
  expect(onPart).toHaveBeenLastCalledWith(true)
  expect(sources).toHaveFocus()
  rerender(<MemoryPage {...props} sources />)
  expect(screen.getByRole('tabpanel', { name: /^Sources/ })).toHaveTextContent('the sources')
  expect(screen.getByLabelText('Rules')).not.toBeVisible()
  await userEvent.keyboard('{ArrowRight}')
  expect(onPart).toHaveBeenLastCalledWith(false)
  expect(learned).toHaveFocus()
  rerender(<MemoryPage {...props} />)
  await userEvent.click(rules)
  expect(screen.getByLabelText('Rules')).toHaveValue('Sign off.')
  // nothing waits, none may be old: no words on those tabs; no sources given: no such tab
  rerender(<MemoryPage {...props} memory={projectMemory()} old={null} />)
  expect(tabs()).toEqual(['Learned 0', 'Your rules', 'Sources'])
  rerender(<MemoryPage {...props} memory={projectMemory()} sourcesPart={undefined} />)
  expect(tabs()).toEqual(['Learned 0', 'Your rules'])
})

test('an empty memory says so in plain words, and one not read yet says that instead', () => {
  const { rerender } = render(<MemoryPage memory={projectMemory()} {...handlers()} />)
  expect(screen.getByText('Nothing learned yet')).toBeInTheDocument()
  expect(within(screen.getByRole('list', { name: 'What the project learned' })).queryAllByRole('listitem')).toEqual([])
  rerender(<MemoryPage memory={null} {...handlers()} />)
  expect(screen.getByText('Reading the project’s memory…')).toBeInTheDocument()
  expect(screen.queryByText('Nothing learned yet')).toBeNull()
  expect(screen.queryByRole('button', { name: 'More' })).toBeNull()
  rerender(<MemoryPage memory={null} error="Failed to fetch" {...handlers()} />)
  expect(screen.getByRole('alert')).toHaveTextContent('Failed to fetch')
})

test('you add a sentence yourself, with or without the file lines it rests on; a refusal keeps what you typed', async () => {
  const h = handlers()
  render(<MemoryPage memory={projectMemory({ core: [fact] })} {...h} />)
  const open = screen.getByRole('button', { name: 'Add a sentence' })
  // (from another tab too)
  await userEvent.click(screen.getByRole('tab', { name: 'Your rules' }))
  await userEvent.click(open)
  const box = screen.getByRole('form', { name: 'Add a sentence' })
  expect(box).toHaveTextContent('It takes the place of your sentence on the same subject.')
  expect(box).toHaveTextContent('32 / 4 000 characters')
  const words = within(box).getByLabelText('Sentence')
  expect(words).toHaveFocus()
  expect(words).toHaveAttribute('maxlength', '500')
  const add = within(box).getByRole('button', { name: 'Add' })
  expect(add).toBeDisabled()
  await userEvent.type(words, 'The host is example.')
  await userEvent.type(within(box).getByLabelText('Subject'), 'host')
  await userEvent.click(within(box).getByText('It rests on lines of a file'))
  await userEvent.type(within(box).getByLabelText('File'), 'config.ini')
  await userEvent.type(within(box).getByLabelText('First line'), '3')
  h.onWrite.mockRejectedValueOnce(new ApiError(422, 'config.ini has 2 lines: there are no lines 3-3'))
  await userEvent.click(add)
  expect(await within(box).findByRole('alert')).toHaveTextContent('there are no lines 3-3')
  expect(words).toHaveValue('The host is example.')
  for (const field of ['File', 'First line']) await userEvent.clear(within(box).getByLabelText(field))
  await userEvent.click(add)
  expect(h.onWrite).toHaveBeenLastCalledWith({
    text: 'The host is example.',
    about: 'host',
    file: null,
    start_line: null,
    end_line: null,
  })
  // written: the form goes, the focus is back where it was opened
  expect(screen.queryByRole('form', { name: 'Add a sentence' })).toBeNull()
  expect(open).toHaveFocus()
})

test('More has what is seldom needed: the sources read again, the export with its refusal said, the linked projects', async () => {
  const h = handlers()
  const onExport = vi.fn().mockRejectedValueOnce(new Error('project not found')).mockResolvedValue(undefined)
  const onLinked = vi.fn()
  const props = { memory: projectMemory({ core: [fact] }), ...h }
  const { rerender } = render(<MemoryPage {...props} onExport={onExport} linked={['docs']} onLinked={onLinked} />)
  await more('Look at the sources again')
  expect(h.onReload).toHaveBeenCalled()
  await more('Export')
  expect(await screen.findByRole('alert')).toHaveTextContent('project not found')
  await more('Export')
  expect(onExport).toHaveBeenCalledTimes(2)
  expect(screen.queryByRole('alert')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'More' }))
  const links = screen.getByRole('menuitem', { name: 'Linked projects…' })
  expect(links).toHaveAttribute('title', 'Search deeper and Recall also look in the memory of docs.')
  await userEvent.click(links)
  expect(onLinked).toHaveBeenCalled()
  // no project, nothing to export or to link
  rerender(<MemoryPage {...props} />)
  await userEvent.click(screen.getByRole('button', { name: 'More' }))
  expect(screen.getAllByRole('menuitem').map(item => item.textContent)).toEqual([
    'History (0)',
    'Look at the sources again',
  ])
})

test('History, under More: what was removed or replaced can be taken back, and the last decisions are listed with their day', async () => {
  const h = handlers()
  const at = '2026-10-07T09:30:00Z'
  const past = [
    memoryRecord('f9', { text: 'The port is 8000.', status: 'rejected', decided_by: 'user', decided_at: at }),
    memoryRecord('n9', { text: 'Tests: pytest.', status: 'superseded', decided_by: 'agent' }),
    memoryRecord('n7', { text: 'Not that.', status: 'rejected', decided_by: 'user', decided_how: 'rejected' }),
    memoryRecord('n8', { text: 'Offered.', status: 'rejected', decided_by: 'auto', decided_how: 'waited' }),
  ]
  const kinds = ['rules', 'approved', 'rejected', 'removed', 'restored', 'corrected', 'confirmed', 'written'] as const
  const decisions = kinds.map((kind, n) => ({ kind, at, memory_id: `m${n}`, text: 'It is so.', about: null }))
  render(<MemoryPage memory={projectMemory({ core: [fact], past, past_total: 120, decisions })} {...h} />)
  expect(screen.queryByText('The port is 8000.')).toBeNull()
  await more('History (128)')
  const history = screen.getByRole('region', { name: 'History' })
  expect(screen.getByText(fact.text)).not.toBeVisible() // in the hive's place
  const [first, second, turned, third] = within(history).getAllByRole('article')
  expect(first).toHaveTextContent('removed by you')
  expect(second).toHaveTextContent('replaced by an agent’s newer note')
  expect(turned).toHaveTextContent('turned down by you')
  expect(third).toHaveTextContent('was still waiting for your word')
  // (116 older ones are not loaded)
  await userEvent.click(within(history).getByRole('button', { name: 'Show older (116 more)' }))
  expect(h.onOlder).toHaveBeenCalled()
  const items = within(within(history).getByRole('region', { name: 'Recent decisions' })).getAllByRole('listitem')
  expect(items.map(item => item.textContent?.split(' · ')[0])).toEqual([
    'This project’s rules changed',
    'Approved',
    'Turned down',
    'Removed',
    'Restored',
    'Corrected',
    'Said to be still true',
    'Written',
  ])
  for (const item of items) expect(item).toHaveTextContent(/2026/)
  // nobody is said to have made them
  expect(history).toHaveTextContent('if one was not yours, look into it')
  h.onRestore.mockRejectedValueOnce(new ApiError(409, 'you have another sentence on this subject'))
  await userEvent.click(within(first).getByRole('button', { name: 'Take back' }))
  expect(h.onRestore).toHaveBeenCalledWith('f9')
  expect(await within(first).findByRole('alert')).toHaveTextContent('another sentence')
  // left and come back to: the refusal is still there
  await userEvent.click(within(history).getByRole('button', { name: 'Back to the hive' }))
  expect(screen.getByText(fact.text)).toBeVisible()
  await more('History (128)')
  expect(within(history).getByRole('alert')).toBeVisible()
})

test('as you type the list is sifted, what else on the page has it is a link away, and typing comes back from another tab', async () => {
  const gone = memoryRecord('f9', { text: 'The port is 8000.', status: 'rejected', decided_by: 'user' })
  const tried = memoryRecord('n1', { text: 'Staging moved.', about: 'deploy', detail: 'Another port was tried.' })
  const memory = projectMemory({
    core: [fact],
    journal: [stale, tried],
    past: [gone],
    rules: 'Never change the port.\nSign off.',
  })
  const onPart = vi.fn()
  const props = { ...handlers(), memory, onPart, sourcesPart: <p>the sources</p> }
  const { rerender } = render(<MemoryPage {...props} sources />)
  await userEvent.type(screen.getByLabelText(BOX), 'PORT')
  expect(onPart).toHaveBeenLastCalledWith(false)
  rerender(<MemoryPage {...props} />)
  const found = screen.getByRole('region', { name: 'Search' })
  expect(within(found).getByRole('status')).toHaveTextContent('2 sentences have “PORT”')
  const list = screen.getByRole('list', { name: 'What the project learned' })
  expect(within(list).getAllByRole('listitem')).toHaveLength(2)
  await userEvent.click(within(found).getByRole('button', { name: '1 in Your rules' }))
  expect(screen.getByRole('tab', { name: 'Your rules' })).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByLabelText('Rules')).toHaveFocus()
  await userEvent.click(screen.getByRole('tab', { name: 'Learned 3' }))
  await userEvent.click(within(found).getByRole('button', { name: '1 in History' }))
  expect(screen.getByText('The port is 8000.').closest('article')).toHaveFocus()
  // typing again brings the list back
  await userEvent.clear(screen.getByLabelText(BOX))
  await userEvent.type(screen.getByLabelText(BOX), 'zebra')
  expect(screen.getByText(/^Search again with another word/)).toBeVisible()
  expect(within(found).getByRole('status')).toHaveTextContent('0 sentences have “zebra”')
  expect(within(found).queryByRole('button')).toBeNull()
})

test('the ways behind a sentence: a place and a number only where one was measured, equal scores said, each round apart', () => {
  const way = (over: object) => ({
    ...{ round: 1, name: 'Coder', place: 1, score: 62, tied: false, why: null },
    ...{ change: '1 file, +5 −1', branch: 'koloni/coder-1', ...over },
  })
  const none = { place: null, score: null, change: null, branch: null }
  const items = () => screen.getAllByRole('listitem').map(one => one.textContent)
  const { container, rerender } = render(
    <Ways
      ways={[
        way({ tied: true }),
        way({ name: 'Coder 2', place: 2, tied: true }),
        way({ name: 'Coder 3', ...none, why: 'it failed' }),
      ]}
    />,
  )
  expect(items()).toEqual([
    '1.Coder: score 62, the same as another1 file, +5 −1 · branch koloni/coder-1',
    '2.Coder 2: score 62, the same as another1 file, +5 −1 · branch koloni/coder-1',
    '–Coder 3: no score, it failed',
  ])
  rerender(<Ways ways={[way({}), way({ round: 2, name: 'Coder 4' })]} />)
  expect(screen.getByRole('list', { name: 'Ways of round 2' })).toHaveTextContent('Coder 4')
  rerender(<Ways ways={[way({ ...none, why: 'no measure command' })]} />)
  expect(container).toHaveTextContent('None has a score, so KOLONİ puts none before another.')
  rerender(<Ways ways={[]} />)
  expect(container).toBeEmptyDOMElement()
})
