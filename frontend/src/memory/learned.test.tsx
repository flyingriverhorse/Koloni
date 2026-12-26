import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { MemoryRecord } from '../api/types'
import { useApp } from '../state/store'
import { memoryRecord } from '../test-fixtures'
import { cellAt, honey, kindOf, labelLines, layout } from './combLayout'
import { Learned } from './Learned'
import { hasWords, proofFiles } from './memoryText'

const day = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString()
const port = memoryRecord('port', {
  text: 'The service listens on port 8000.',
  about: 'port',
  observed_at: day(9),
  source: { path: 'settings.txt', start: 2, end: 2 },
  source_state: 'changed',
  source_modified: day(0),
  excerpt: 'port = 8123',
})
const csv = memoryRecord('csv', {
  text: 'The header row is read first.',
  about: 'CSV import',
  observed_at: day(1),
  kind: 'tried',
  detail: '1. Another encoding: failed.\n2. Header row first: passed.',
  proof: { test: 'pytest tests/test_import.py', exit_code: 0, files: ['shop/importer.py'], more_files: 2 },
  conversation_id: 'c1',
})
const yours = memoryRecord('yours', { text: 'Commits are signed off.', about: null, origin: 'user', tier: 'fact' })
const three = [csv, port, yours]

const on = () => ({
  onCorrect: vi.fn().mockResolvedValue(undefined),
  onReject: vi.fn().mockResolvedValue(undefined),
  onRestore: vi.fn().mockResolvedValue(undefined),
  onConfirm: vi.fn().mockResolvedValue(undefined),
  onOpenChat: vi.fn(),
  onShowAll: vi.fn(),
})
const page = (records: MemoryRecord[], h = on(), query = '') => (
  <Learned records={records} query={query} found={null} {...h} />
)
const comb = () => screen.getByRole('group', { name: /^The comb/ })
const cells = () => within(comb()).getAllByRole('button')
const row = (record: MemoryRecord) => screen.getByText(record.text, { selector: '.sentence-say' }).closest('li')!
const say = (record: MemoryRecord) => within(row(record)).getByText(record.text)

// (No honey to wait for: with less motion asked, a removal is at once.)
beforeEach(() => {
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  useApp.setState({ conversations: [{ id: 'c1', title: 'Fix the import' }] as never })
  return () => vi.unstubAllGlobals()
})

test('the comb’s cells shrink as they grow in number and never push the list away', () => {
  const [few, forty, hundred] = [14, 40, 100].map(count => layout(count, 1120))
  expect([few.r, forty.r, hundred.r]).toEqual([58, 44, 27])
  // at phone width as many of the newest as fit
  const phone = layout(137, 298)
  expect(phone.drawn).toBeGreaterThan(50)
  expect(phone.height).toBeLessThanOrEqual(240)
  expect(layout(137, 1120).drawn).toBe(100)
  for (const width of [298, 390, 620, 900, 1120, 1800])
    for (const count of [0, 1, 14, 100]) {
      const comb = layout(count, width)
      expect(comb.height, `${count} in ${width}`).toBeLessThan(400)
      expect(comb.per * comb.rows).toBeGreaterThanOrEqual(comb.drawn)
      if (width >= 640) expect(comb.drawn).toBe(count)
      // nothing stands past an edge, and a finger finds a cell (24 px)
      expect(comb.at(1, comb.per - 1).x + comb.r).toBeLessThanOrEqual(width)
      expect(comb.at(0, 0).x - comb.r).toBeGreaterThanOrEqual(0)
      expect(comb.r * Math.sqrt(3)).toBeGreaterThanOrEqual(24)
    }
})

test('a subject is written only where it fits, three lines at most; honey darkens over a month', () => {
  expect(labelLines('CSV import', 58)).toEqual(['CSV import'])
  expect(labelLines('customer export', 58)).toEqual(['customer', 'export'])
  expect(labelLines('customer export', 27)).toEqual([])
  expect(labelLines(null, 58)).toEqual([])
  expect(labelLines('internationalisation', 58)).toEqual(['internation…'])
  const long = labelLines('one-two-three four-five-six seven-eight nine-ten-eleven', 58)
  expect(long).toHaveLength(3)
  expect(long[2]).toMatch(/…$/)
  expect(honey(0)).toContain('--honey-old) 0%')
  expect(honey(15)).toContain('--honey-old) 50%')
  expect(honey(300)).toContain('--honey-old) 100%')
})

test('a cell says only what is true: yours has a lid, one to look at is empty - and one in a branch is empty too, but asks nothing', () => {
  expect(three.map(kindOf)).toEqual(['learned', 'look', 'yours'])
  expect(kindOf({ ...port, origin: 'user' })).toBe('look')
  expect(kindOf({ ...port, not_in_project: true })).toBe('away')
  render(page([csv, port, yours, { ...port, id: 'away', text: 'In a branch.', about: 'b', not_in_project: true }]))
  expect(cells().map(cell => cell.querySelector('.comb-honey') !== null)).toEqual([true, false, true, false])
  expect(cells().map(cell => cell.querySelector('.comb-lid') !== null)).toEqual([false, false, true, false])
  // the subject in it, the whole sentence as its name and in its tooltip; no subject, no words
  expect(cells()[0]).toHaveAccessibleName(csv.text)
  expect(cells()[0].querySelector('text')).toHaveTextContent('CSV import')
  expect(cells()[0].querySelector('title')).toHaveTextContent(`CSV import: ${csv.text}`)
  expect(cells()[2].querySelector('text')).toBeNull()
  const away = screen.getByText('In a branch.', { selector: '.sentence-say' }).closest('li')!
  expect(within(away).queryByRole('button', { name: /^Still true: / })).toBeNull()
})

test('the list has what needs a look first, then the newest, each with a plain line', () => {
  render(page(three))
  const rows = within(screen.getByRole('list')).getAllByRole('listitem')
  expect(rows.map(one => one.querySelector('.sentence-say')?.textContent)).toEqual([port, csv, yours].map(r => r.text))
  expect(rows[0]).toHaveTextContent('settings.txt changed since.')
  expect(rows[1]).toHaveTextContent('Orchestrator learned this yesterday')
})

test('a cell and its row are one: pressed, the row opens and takes the focus; pointed at, the cell lights up', async () => {
  const h = on()
  render(page(three, h))
  expect(say(csv)).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(cells()[0])
  expect(say(csv)).toHaveAttribute('aria-expanded', 'true')
  expect(say(csv)).toHaveFocus()
  expect(cells()[0]).toHaveAttribute('aria-pressed', 'true')
  // what stands behind it, all in words; the chat is a link
  const behind = row(csv)
  expect(behind).toHaveTextContent('2. Header row first: passed.')
  expect(behind).toHaveTextContent('Checked withpytest tests/test_import.py, passed')
  expect(behind).toHaveTextContent(`Changed then${proofFiles(csv.proof!)}`)
  await userEvent.click(within(behind).getByRole('button', { name: 'Fix the import' }))
  expect(h.onOpenChat).toHaveBeenCalledWith('c1')
  await userEvent.hover(row(yours))
  expect(cells()[2]).toHaveClass('comb-on')
  await userEvent.unhover(row(yours))
  expect(cells()[2]).not.toHaveClass('comb-on')
  // one open at a time; the open one's button folds it
  await userEvent.click(say(port))
  expect(say(csv)).toHaveAttribute('aria-expanded', 'false')
  expect(row(port)).toHaveTextContent('port = 8123')
  await userEvent.click(say(port))
  expect(say(port)).toHaveAttribute('aria-expanded', 'false')
})

test('the comb is one stop of Tab: the arrows, Home and End move in it, Enter opens the row', async () => {
  const many = Array.from({ length: 14 }, (_, n) => memoryRecord(`n${n}`, { text: `Sentence ${n}.`, about: `s${n}` }))
  render(page(many))
  expect(cells().filter(cell => cell.getAttribute('tabindex') === '0')).toHaveLength(1)
  await userEvent.tab()
  expect(cells()[0]).toHaveFocus()
  await userEvent.keyboard('{ArrowRight}{ArrowDown}')
  const per = layout(14, 1120).per
  expect(cells()[1 + per]).toHaveFocus()
  await userEvent.keyboard('{ArrowDown}') // (nothing under it)
  expect(cells()[1 + per]).toHaveFocus()
  await userEvent.keyboard('{End}')
  expect(cells()[13]).toHaveFocus()
  await userEvent.keyboard('{Home}{Enter}')
  expect(say(many[0])).toHaveFocus()
  expect(say(many[0])).toHaveAttribute('aria-expanded', 'true')
  expect(cellAt('a', 0, 14, per)).toBeNull()
})

test('the search dims the cells it leaves out, which open nothing, and sifts the list', async () => {
  const { rerender } = render(page(three))
  rerender(page(three, on(), 'header'))
  expect(cells().map(cell => cell.classList.contains('comb-off'))).toEqual([false, true, true])
  expect(within(screen.getByRole('list')).getAllByRole('listitem')).toHaveLength(1)
  await userEvent.click(cells()[1])
  expect(cells()[1]).toHaveAttribute('aria-pressed', 'false')
})

test('Remove is one click, with Undo; the focus goes to the next row, and back to it when undone', async () => {
  const h = on()
  const { rerender } = render(page(three, h))
  h.onReject.mockImplementation(async () => rerender(page([port, yours], h)))
  h.onRestore.mockImplementation(async () => rerender(page(three, h)))
  await userEvent.click(within(row(csv)).getByRole('button', { name: /^Remove: / }))
  await waitFor(() => expect(h.onReject).toHaveBeenCalledWith('csv'))
  const said = await screen.findByText('Removed. Agents are not given it any more.')
  await waitFor(() => expect(say(yours)).toHaveFocus())
  await userEvent.click(within(said.parentElement!).getByRole('button', { name: 'Undo' }))
  expect(h.onRestore).toHaveBeenCalledWith('csv')
  await waitFor(() => expect(say(csv)).toHaveFocus())
  expect(screen.queryByText(/^Removed\./)).toBeNull()
})

test('a refused removal is said on its row and offers no Undo; a refused Undo says why', async () => {
  const h = on()
  render(page(three, h))
  h.onReject.mockRejectedValueOnce(new ApiError(409, 'this record is not in effect'))
  await userEvent.click(within(row(csv)).getByRole('button', { name: /^Remove: / }))
  expect(await within(row(csv)).findByRole('alert')).toHaveTextContent('not in effect')
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
  h.onRestore.mockRejectedValueOnce(new ApiError(409, 'the same words are on record already'))
  await userEvent.click(within(row(csv)).getByRole('button', { name: /^Remove: / }))
  await userEvent.click(await screen.findByRole('button', { name: 'Undo' }))
  expect(await screen.findByText('the same words are on record already')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Close' }))
  expect(screen.queryByText('the same words are on record already')).toBeNull()
})

test('with motion the honey runs out first, and the sentence goes after it', async () => {
  vi.stubGlobal('matchMedia', () => ({ matches: false }))
  vi.useFakeTimers()
  try {
    const h = on()
    render(page(three, h))
    act(() =>
      within(row(csv))
        .getByRole('button', { name: /^Remove: / })
        .click(),
    )
    expect(cells()[0]).toHaveClass('comb-gone')
    expect(h.onReject).not.toHaveBeenCalled()
    await act(() => vi.advanceTimersByTimeAsync(500))
    expect(h.onReject).toHaveBeenCalledWith('csv')
    expect(cells()[0]).not.toHaveClass('comb-gone')
  } finally {
    vi.useRealTimers()
  }
})

test('Correct is in the row, for an agent’s sentence too; Still true only where the file changed', async () => {
  const h = on()
  const { rerender } = render(page(three, h))
  expect(within(row(csv)).queryByRole('button', { name: /^Still true: / })).toBeNull()
  await userEvent.click(within(row(port)).getByRole('button', { name: /^Still true: / }))
  expect(h.onConfirm).toHaveBeenCalledWith('port')
  await userEvent.click(within(row(csv)).getByRole('button', { name: /^Correct: / }))
  const form = within(row(csv)).getByRole('form', { name: 'Correct the sentence' })
  expect(form).toHaveTextContent('Saved, it is yours: no agent replaces it.')
  const words = within(form).getByLabelText('Sentence')
  expect(words).toHaveFocus()
  await userEvent.clear(words)
  await userEvent.type(words, 'The header row comes first.')
  h.onCorrect.mockRejectedValueOnce(new ApiError(409, 'you have this already, in the same words'))
  await userEvent.click(within(form).getByRole('button', { name: 'Save' }))
  expect(await within(form).findByRole('alert')).toHaveTextContent('in the same words')
  const fixed = memoryRecord('new', { text: 'The header row comes first.', origin: 'user', supersedes_id: 'csv' })
  h.onCorrect.mockImplementation(async () => rerender(page([fixed, port, yours], h)))
  await userEvent.click(within(form).getByRole('button', { name: 'Save' }))
  expect(h.onCorrect).toHaveBeenLastCalledWith('csv', { text: 'The header row comes first.', about: 'CSV import' })
  await waitFor(() => expect(say(fixed)).toHaveFocus())
})

test('a sentence whose words read like orders is kept, and says so on its row', () => {
  render(page([{ ...csv, injection: ['ignore_previous'] }, yours]))
  const mark = /Its words look like they try to give the agent orders \(rules: ignore previous\)/
  expect(row(csv)).toHaveTextContent(mark)
  expect(row(yours)).not.toHaveTextContent(mark)
})

test('over a hundred, the comb has the newest hundred and says how many are older; the list unfolds them', async () => {
  const many = Array.from({ length: 130 }, (_, n) => memoryRecord(`n${n}`, { text: `Sentence ${n}.`, about: null }))
  render(page(many))
  expect(cells()).toHaveLength(100)
  expect(screen.getByText('and 30 older, in the list')).toBeInTheDocument()
  expect(within(screen.getByRole('list')).getAllByRole('listitem')).toHaveLength(100)
  await userEvent.click(screen.getByRole('button', { name: 'Show 30 older' }))
  expect(within(screen.getByRole('list')).getAllByRole('listitem')).toHaveLength(130)
})

const dimmed = () => cells().map(cell => cell.classList.contains('comb-off'))

test('an open row says what it is connected to and why; those stay lit in the comb, the rest dims', async () => {
  const other = memoryRecord('other', { text: 'Prices are in cents everywhere.', about: null, observed_at: day(3) })
  const linked: MemoryRecord = {
    ...port,
    connected: [
      { id: 'csv', why: 'file' },
      { id: 'other', why: 'chat' },
    ],
  }
  const { rerender } = render(page([csv, other, linked, yours]))
  await userEvent.click(cells()[2])
  expect(dimmed()).toEqual([false, false, false, true])
  const near = within(row(port)).getAllByRole('listitem')
  expect(near.map(one => one.textContent)).toEqual([
    'CSV import, both about settings.txt',
    'Prices are in cents everywhere., learned in the same chat',
  ])
  // a dimmed one still opens its row; the row pointed at is not dimmed
  await userEvent.hover(row(yours))
  expect(dimmed()).toEqual([false, false, false, false])
  await userEvent.click(within(row(port)).getByRole('button', { name: 'CSV import' }))
  expect(say(csv)).toHaveFocus()
  expect(say(csv)).toHaveAttribute('aria-expanded', 'true')
  // nothing connected to that one: no line, nothing dims
  expect(row(csv)).not.toHaveTextContent('Connected to')
  expect(dimmed()).toEqual([false, false, false, false])
  // while something is typed the search says what is lit; one it leaves out is opened with the search emptied
  const h = on()
  h.onShowAll.mockImplementation(() => rerender(page([csv, other, linked, yours], h)))
  rerender(page([csv, other, linked, yours], h, 'service'))
  await userEvent.click(cells()[2])
  expect(dimmed()).toEqual([true, true, false, true])
  await userEvent.click(within(row(port)).getByRole('button', { name: 'CSV import' }))
  expect(h.onShowAll).toHaveBeenCalled()
  expect(say(csv)).toHaveFocus()
})

const edit = async (record: MemoryRecord, typed: string) => {
  await userEvent.click(within(row(record)).getByRole('button', { name: /^Correct: / }))
  await userEvent.type(screen.getByLabelText('Sentence'), typed)
}

test('Save with nothing changed closes the form; what was tried is shown in it as the agent’s', async () => {
  const mine = { ...csv, origin: 'user' as const, tier: 'fact' as const }
  render(page([mine]))
  await userEvent.click(within(row(mine)).getByRole('button', { name: 'Correct: CSV import' }))
  expect(screen.getByRole('form')).toHaveTextContent('in the agent’s words:1. Another encoding: failed.')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(screen.queryByRole('form')).toBeNull())
  // and behind the corrected sentence too
  await userEvent.click(say(mine))
  expect(row(mine)).toHaveTextContent('What was tried, in the agent’s words')
})

test('your words are kept while a search hides the row, and it takes no focus from the search', async () => {
  const { rerender } = render(page(three))
  await edit(csv, ' DRAFT')
  act(() => (document.activeElement as HTMLElement).blur())
  const search = document.body.appendChild(document.createElement('input'))
  search.focus()
  rerender(page(three, on(), 'service'))
  expect(screen.queryByRole('form')).toBeNull()
  rerender(page(three))
  expect(screen.getByDisplayValue(`${csv.text} DRAFT`)).toBeInTheDocument()
  expect(search).toHaveFocus()
  search.remove()
})

test('replaced as you write: it says so, keeps your words, and Save goes to the new sentence', async () => {
  const h = on()
  const { rerender } = render(page(three, h))
  await edit(csv, ' DRAFT')
  const newer = memoryRecord('newer', { text: 'The header is optional.', supersedes_id: 'csv' })
  rerender(page([newer, port, yours], h))
  const form = within(row(newer)).getByRole('form')
  expect(form).toHaveTextContent('This sentence was replaced as you wrote: the new one stands above.')
  expect(within(form).getByLabelText('Sentence')).toHaveFocus()
  h.onCorrect.mockRejectedValueOnce(new ApiError(409, 'only a sentence that is in effect can be corrected'))
  await userEvent.click(within(form).getByRole('button', { name: 'Save' }))
  expect(h.onCorrect).toHaveBeenLastCalledWith('newer', { text: `${csv.text} DRAFT`, about: 'CSV import' })
  expect(await within(form).findByRole('alert')).toBeInTheDocument()
  // gone for good: the words are still there to copy
  rerender(page([port, yours], h))
  expect(screen.getByRole('form')).toHaveTextContent('This sentence is no longer in effect.')
  expect(screen.getByDisplayValue(`${csv.text} DRAFT`)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Close' }))
  expect(screen.queryByRole('form')).toBeNull()
})

test('Still true can be undone, and says when you said it, never that the lines are unchanged', async () => {
  const h = on()
  const said = {
    ...port,
    id: 'said',
    supersedes_id: 'port',
    source_state: 'confirmed' as const,
    checked_how: 'the user said on 2026-12-26 that it is still true',
    decided_how: 'confirmed' as const,
    decided_at: day(0),
  }
  const { rerender } = render(page(three, h))
  h.onConfirm.mockImplementation(async () => rerender(page([csv, said, yours], h)))
  await userEvent.click(within(row(port)).getByRole('button', { name: 'Still true: port' }))
  await waitFor(() => expect(say(said)).toHaveFocus())
  expect(row(said)).toHaveTextContent('still true, you said today')
  expect(within(row(said)).queryByRole('button', { name: /^Still true/ })).toBeNull()
  await userEvent.click(say(said))
  expect(row(said)).toHaveTextContent(/you said on .*26.* that it is still true/)
  expect(row(said)).not.toHaveTextContent('unchanged')
  await userEvent.click(screen.getByRole('button', { name: 'Undo' }))
  expect(h.onRestore).toHaveBeenCalledWith('port')
})

test('an open correction goes with its sentence through Still true and its Undo, with nothing said to be replaced', async () => {
  const said = { ...port, id: 'said', supersedes_id: 'port', source_state: 'confirmed' as const }
  const { rerender } = render(page(three))
  await edit(port, ' DRAFT')
  for (const now of [said, port]) {
    rerender(page([csv, now, yours]))
    expect(within(row(now)).getByDisplayValue(`${port.text} DRAFT`)).toBeInTheDocument()
    expect(screen.getByRole('form')).not.toHaveTextContent('as you wrote')
  }
})

test('a file that is gone from the project is said to be gone, with Still true and Remove', () => {
  const gone = { ...port, source_modified: null, excerpt: null }
  render(page([gone]))
  expect(row(gone)).toHaveTextContent('settings.txt is not in the project any more.')
  expect(within(row(gone)).getByRole('button', { name: /^Still true/ })).toBeInTheDocument()
  expect(within(row(gone)).getByRole('button', { name: /^Remove/ })).toBeInTheDocument()
})

test('the search reads İ, I and ı as i, as the server does', () => {
  expect(hasWords('İstanbul sunucusu', 'istanbul')).toBe(true)
  expect(hasWords('VERGİ ORANI yazılır', 'vergi oranı')).toBe(true)
})
