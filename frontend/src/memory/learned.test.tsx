import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { MemoryRecord } from '../api/types'
import { useApp } from '../state/store'
import { memoryRecord } from '../test-fixtures'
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
  source: { path: 'shop\\importer.py', start: 1, end: 3 },
  proof: { test: 'pytest tests/test_import.py', exit_code: 0, files: ['shop/importer.py'], more_files: 2 },
  conversation_id: 'c1',
  opened: 3,
})
const yours = memoryRecord('yours', { text: 'Commits are signed off.', about: null, origin: 'user', tier: 'fact' })
const three = [csv, port, yours]

const on = () => ({
  onCorrect: vi.fn().mockResolvedValue(undefined),
  onReject: vi.fn().mockResolvedValue(undefined),
  onRestore: vi.fn().mockResolvedValue(undefined),
  onConfirm: vi.fn().mockResolvedValue(undefined),
  onOpenChat: vi.fn(),
})
const page = (records: MemoryRecord[], h = on(), query = '', past: MemoryRecord[] = []) => (
  <Learned records={records} past={past} query={query} found={null} writing={null} {...h} />
)
const hive = () => within(screen.getByRole('group', { name: /^The hive/ }))
const reading = () => screen.getByRole('region', { name: 'Read' })
const title = () => within(reading()).getByRole('heading', { level: 3 })
const row = (record: MemoryRecord) => document.getElementById(`mem-${record.id}`)!
const say = (record: MemoryRecord) => document.getElementById(`say-${record.id}`)!
const light = (record: MemoryRecord) => document.querySelector<HTMLElement>(`[data-sentence="${record.id}"]`)!
const press = (name: string | RegExp) => userEvent.click(within(reading()).getByRole('button', { name }))
const back = () => press(/^‹ /)

/** The pointer on the middle of a sentence's light. */
const spotOf = (record: MemoryRecord) => {
  const [, x, y] = /translate\((.+?)px, ?(.+?)px\)/.exec(light(record).style.transform)!
  return { clientX: Number(x), clientY: Number(y) }
}
const pressLight = (record: MemoryRecord) => fireEvent.click(light(record), spotOf(record))

beforeEach(() => {
  useApp.setState({ conversations: [{ id: 'c1', title: 'Fix the import' }] as never })
})

test('each folder is a button with its name and how much is known there; pressed, it is read, and pressed again all is', async () => {
  render(page(three, on(), '', [memoryRecord('old', { source: { path: 'docs/a.md', start: 1, end: 1 } })]))
  const cells = hive().getAllByRole('button')
  expect(cells.map(cell => cell.getAttribute('aria-label'))).toEqual([
    'Whole project: 2 sentences',
    'docs: no sentences',
    'shop: 1 sentence',
  ])
  // (a long name is cut in its cell)
  expect(cells[2]).toHaveAttribute('title', 'shop')
  expect(title()).toHaveTextContent('3 sentences')
  expect(reading()).toHaveTextContent('in 2 places')
  await userEvent.click(cells[2])
  expect(cells[2]).toHaveAttribute('aria-pressed', 'true')
  expect(cells[2]).toHaveFocus()
  expect(title()).toHaveTextContent('shop')
  expect(reading()).toHaveTextContent('1 sentence, the last one yesterday')
  expect(within(reading()).getAllByRole('listitem')).toHaveLength(1)
  await userEvent.click(cells[2])
  expect(title()).toHaveTextContent('3 sentences')
  await userEvent.click(cells[1])
  expect(reading()).toHaveTextContent('Nothing is known here now.')
  await press('‹ All folders')
  expect(title()).toHaveTextContent('3 sentences')
  expect(title()).toHaveFocus()
})

test('the list asks first about what changed, then has the newest, each with its folder, its writer and its day', () => {
  render(page(three))
  const rows = within(reading()).getAllByRole('listitem')
  expect(rows.map(one => one.id)).toEqual(['mem-port', 'mem-csv', 'mem-yours'])
  expect(rows[0]).toHaveTextContent('Is this still true?')
  expect(rows[0]).toHaveTextContent('settings.txt changed since.')
  expect(rows[1]).toHaveTextContent('shop · Orchestrator, yesterday')
  expect(rows[2]).toHaveTextContent('Whole project · You, ')
})

test('a sentence is read whole: what was tried, what it was checked with, its chat; and back to the row it was opened from', async () => {
  const h = on()
  render(page(three, h))
  await userEvent.click(say(csv))
  expect(title()).toHaveTextContent(csv.text)
  expect(title()).toHaveFocus()
  expect(hive().getByRole('button', { name: /^shop/ })).toHaveAttribute('aria-pressed', 'true')
  const tried = within(reading()).getAllByRole('listitem')
  expect(tried.map(step => [step.textContent, step.className])).toEqual([
    ['Another encoding: failed.', 'tried-bad'],
    ['Header row first: passed.', 'tried-ok'],
  ])
  expect(reading()).toHaveTextContent('Checked withpytest tests/test_import.py, passed')
  expect(reading()).toHaveTextContent(`Changed then${proofFiles(csv.proof!)}`)
  expect(reading()).toHaveTextContent('Agents opened it 3 times.')
  await press('Open its chat')
  expect(h.onOpenChat).toHaveBeenCalledWith('c1')
  await back()
  expect(say(csv)).toHaveFocus()
  // its folder is a press away too, and back leads there
  await userEvent.click(say(csv))
  await press('shop')
  expect(title()).toHaveTextContent('shop')
  await userEvent.click(say(csv))
  await press('‹ shop')
  expect(title()).toHaveTextContent('shop')
})

test('a light and its row are one: pressed, its sentence is read, and again, all is; pointed at, it says it', async () => {
  render(page(three))
  await userEvent.hover(row(yours))
  expect(light(yours)).toHaveClass('hive-light-lit')
  await userEvent.unhover(row(yours))
  expect(light(yours)).not.toHaveClass('hive-light-lit')
  fireEvent.mouseMove(light(csv), spotOf(csv))
  expect(document.querySelector('.hive-tip')).toHaveTextContent(csv.text)
  fireEvent.mouseLeave(light(csv))
  expect(document.querySelector('.hive-tip')).toBeNull()
  pressLight(csv)
  expect(title()).toHaveTextContent(csv.text)
  pressLight(csv)
  expect(title()).toHaveTextContent('3 sentences')
})

test('a sentence says what it goes with and why, with a line to each; the rest dims, and pressed, that one is read', async () => {
  const other = memoryRecord('other', { text: 'Prices are in cents.', about: null, observed_at: day(3) })
  const linked: MemoryRecord = {
    ...port,
    connected: [
      { id: 'csv', why: 'file' },
      { id: 'other', why: 'chat' },
    ],
  }
  render(page([csv, other, linked, yours]))
  const spot = (id: string) => document.querySelectorAll(`.comb-light`)[['port', 'other', 'yours', 'csv'].indexOf(id)]
  pressLight(linked)
  const near = within(screen.getByRole('list', { name: 'Goes with' })).getAllByRole('listitem')
  expect(near.map(one => one.textContent)).toEqual([
    `${csv.text}both about settings.txt`,
    `${other.text}learned in the same chat`,
  ])
  expect(document.querySelectorAll('.comb-thread')).toHaveLength(2)
  expect(['port', 'other', 'yours', 'csv'].map(id => spot(id).classList.contains('comb-dim'))).toEqual([
    false,
    false,
    true,
    false,
  ])
  await userEvent.click(within(near[0]).getByRole('button'))
  expect(title()).toHaveTextContent(csv.text)
  expect(document.querySelectorAll('.comb-thread')).toHaveLength(0)
})

test('what is typed sifts the list and dims the rest of the hive; a cell pressed then shows what it has of it', async () => {
  const { rerender } = render(page(three))
  await userEvent.click(say(csv))
  rerender(page(three, on(), 'header'))
  expect(title()).toHaveTextContent('Found')
  expect(within(reading()).getAllByRole('listitem')).toHaveLength(1)
  expect(document.querySelectorAll('.comb-cell.comb-dim')).toHaveLength(1)
  await userEvent.click(hive().getByRole('button', { name: /^Whole project/ }))
  expect(within(reading()).queryAllByRole('listitem')).toHaveLength(0)
  await press('‹ Found')
  await userEvent.click(say(csv))
  await press('‹ Found')
  rerender(page(three, on(), 'nowhere'))
  expect(reading()).toHaveTextContent('Search again with another word')
})

test('Remove is one click, with Undo; the place it was in is read next, and its cell stays', async () => {
  const h = on()
  const { rerender } = render(page(three, h))
  h.onReject.mockImplementation(async () => rerender(page([port, yours], h, '', [csv])))
  h.onRestore.mockImplementation(async () => rerender(page(three, h)))
  await userEvent.click(say(csv))
  await press('Remove: CSV import')
  expect(h.onReject).toHaveBeenCalledWith('csv')
  const said = await screen.findByText('Removed. Agents are not given it any more.')
  expect(title()).toHaveTextContent('2 sentences')
  // (where it stood in the list the next one is now)
  await waitFor(() => expect(say(yours)).toHaveFocus())
  expect(hive().getByRole('button', { name: 'shop: no sentences' })).toBeInTheDocument()
  await userEvent.click(within(said.parentElement!).getByRole('button', { name: 'Undo' }))
  expect(h.onRestore).toHaveBeenCalledWith('csv')
  await waitFor(() => expect(say(csv)).toBeInTheDocument())
  expect(screen.queryByText(/^Removed\./)).toBeNull()
})

test('a refused removal is said beside it and offers no Undo; a refused Undo says why', async () => {
  const h = on()
  render(page(three, h))
  await userEvent.click(say(csv))
  h.onReject.mockRejectedValueOnce(new ApiError(409, 'this record is not in effect'))
  await press(/^Remove: /)
  expect(await within(reading()).findByRole('alert')).toHaveTextContent('not in effect')
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
  h.onRestore.mockRejectedValueOnce(new ApiError(409, 'the same words are on record already'))
  await press(/^Remove: /)
  await userEvent.click(await screen.findByRole('button', { name: 'Undo' }))
  expect(await screen.findByText('the same words are on record already')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Close' }))
  expect(screen.queryByText('the same words are on record already')).toBeNull()
})

test('Correct is for an agent’s sentence too, and the new one is read after it; Still true only where the file changed', async () => {
  const h = on()
  const { rerender } = render(page(three, h))
  await userEvent.click(within(row(port)).getByRole('button', { name: /^Still true: / }))
  expect(h.onConfirm).toHaveBeenCalledWith('port')
  await userEvent.click(say(csv))
  expect(within(reading()).queryByRole('button', { name: /^Still true: / })).toBeNull()
  await press(/^Correct: /)
  const form = within(reading()).getByRole('form', { name: 'Correct the sentence' })
  expect(form).toHaveTextContent('Once saved, it is yours: no agent replaces it.')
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
  await waitFor(() => expect(title()).toHaveTextContent(fixed.text))
  await waitFor(() => expect(title()).toHaveFocus())
})

test('a sentence whose words read like orders is kept, and says so in the list and by itself', async () => {
  const orders = { ...csv, injection: ['ignore_previous'] }
  render(page([orders, yours]))
  const mark = /Its words look like they try to give the agent orders \(rules: ignore previous\)/
  expect(row(orders)).toHaveTextContent(mark)
  expect(row(yours)).not.toHaveTextContent(mark)
  await userEvent.click(say(orders))
  expect(reading()).toHaveTextContent(mark)
})

test('the list begins with the newest twelve and unfolds the rest; a cell has forty-two lights and says how many it holds', async () => {
  const many = Array.from({ length: 130 }, (_, n) => memoryRecord(`n${n}`, { text: `Sentence ${n}.`, about: null }))
  render(page(many))
  expect(document.querySelectorAll('[data-sentence]')).toHaveLength(42)
  expect(document.querySelector('.hive-count')).toHaveTextContent('130')
  expect(within(reading()).getAllByRole('listitem')).toHaveLength(12)
  await press('Show 118 older')
  expect(within(reading()).getAllByRole('listitem')).toHaveLength(130)
  // one with no light of its own gets one as it is read
  await userEvent.click(say(many[129]))
  expect(light(many[129])).toBeInTheDocument()
  expect(document.querySelectorAll('[data-sentence]')).toHaveLength(42)
})

const edit = async (record: MemoryRecord, typed: string) => {
  await userEvent.click(say(record))
  await press(/^Correct: /)
  await userEvent.type(screen.getByLabelText('Sentence'), typed)
}

test('Save with nothing changed closes the form; what was tried is shown in it as the agent’s', async () => {
  const mine = { ...csv, origin: 'user' as const, tier: 'fact' as const }
  render(page([mine]))
  await userEvent.click(say(mine))
  expect(reading()).toHaveTextContent('What was tried, in the agent’s words')
  await press('Correct: CSV import')
  expect(screen.getByRole('form')).toHaveTextContent('in the agent’s words:1. Another encoding: failed.')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(screen.queryByRole('form')).toBeNull())
})

test('your words are kept while something else is read, with the way back to them; the search keeps the focus', async () => {
  const { rerender } = render(page(three))
  await edit(csv, ' DRAFT')
  act(() => (document.activeElement as HTMLElement).blur())
  const search = document.body.appendChild(document.createElement('input'))
  search.focus()
  rerender(page(three, on(), 'service'))
  expect(screen.queryByRole('form')).toBeNull()
  expect(search).toHaveFocus()
  search.remove()
  await press('Go on: CSV import')
  expect(screen.getByDisplayValue(`${csv.text} DRAFT`)).toBeInTheDocument()
  expect(screen.queryByText(/^You are correcting/)).toBeNull()
})

test('replaced as you write: it says so, keeps your words, and Save goes to the new sentence', async () => {
  const h = on()
  const { rerender } = render(page(three, h))
  await edit(csv, ' DRAFT')
  const newer = memoryRecord('newer', { text: 'The header is optional.', supersedes_id: 'csv' })
  rerender(page([newer, port, yours], h))
  expect(title()).toHaveTextContent(newer.text)
  const form = screen.getByRole('form')
  expect(form).toHaveTextContent('This sentence was replaced as you wrote: the new one stands above.')
  h.onCorrect.mockRejectedValueOnce(new ApiError(409, 'only a sentence that is in effect can be corrected'))
  await userEvent.click(within(form).getByRole('button', { name: 'Save' }))
  expect(h.onCorrect).toHaveBeenLastCalledWith('newer', { text: `${csv.text} DRAFT`, about: 'CSV import' })
  expect(await within(form).findByRole('alert')).toBeInTheDocument()
  // gone for good: the words are still there to copy
  rerender(page([port, yours], h))
  expect(screen.getByRole('form')).toHaveTextContent('This sentence is no longer in effect.')
  expect(screen.getByDisplayValue(`${csv.text} DRAFT`)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await press('Close')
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
  h.onRestore.mockImplementation(async () => rerender(page(three, h)))
  await userEvent.click(say(port))
  await press('Still true: port')
  await waitFor(() => expect(reading()).toHaveTextContent('still true, you said today'))
  expect(within(reading()).queryByRole('button', { name: /^Still true/ })).toBeNull()
  expect(reading()).toHaveTextContent(/you said on .*26.* that it is still true/)
  expect(reading()).not.toHaveTextContent('unchanged')
  await userEvent.click(screen.getByRole('button', { name: 'Undo' }))
  expect(h.onRestore).toHaveBeenCalledWith('port')
  // the same sentence is read on, asked about again
  expect(await within(reading()).findByRole('button', { name: 'Still true: port' })).toBeInTheDocument()
  expect(title()).toHaveTextContent(port.text)
})

test('an open correction goes with its sentence through Still true and its Undo, with nothing said to be replaced', async () => {
  const said = { ...port, id: 'said', supersedes_id: 'port', source_state: 'confirmed' as const }
  const { rerender } = render(page(three))
  await edit(port, ' DRAFT')
  for (const now of [said, port]) {
    rerender(page([csv, now, yours]))
    expect(screen.getByDisplayValue(`${port.text} DRAFT`)).toBeInTheDocument()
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

test('one that is not in the project yet says so, and asks nothing', async () => {
  const away = { ...port, id: 'away', not_in_project: true }
  render(page([away, yours]))
  expect(row(away)).toHaveTextContent('not in the project yet')
  expect(screen.getByText('Not in the project yet')).toBeInTheDocument() // (what its light means)
  await userEvent.click(say(away))
  expect(reading()).toHaveTextContent('agents are given it once it is')
  expect(within(reading()).queryByRole('button', { name: /^Still true/ })).toBeNull()
})

test('nothing learned: the page says how it begins', () => {
  render(page([]))
  expect(title()).toHaveTextContent('Nothing learned yet')
  expect(hive().getAllByRole('button')).toHaveLength(1)
})

test('the search reads İ, I and ı as i, as the server does', () => {
  expect(hasWords('İstanbul sunucusu', 'istanbul')).toBe(true)
  expect(hasWords('VERGİ ORANI yazılır', 'vergi oranı')).toBe(true)
})

const crowd = Array.from({ length: 120 }, (_, n) =>
  memoryRecord(`n${n}`, {
    text: `Sentence ${n}.`,
    about: null,
    source: { path: `${'abcd'[n % 4]}/x.py`, start: 1, end: 1 },
  }),
)

test('in a full cell the light nearest to the pointer is meant, whichever place to press lies on top', () => {
  render(page(crowd))
  const lights = crowd.map(record => ({ record, at: spotOf(record) }))
  for (const { record, at } of lights) {
    // the last drawn of those that lie over this light's middle takes the press
    const top = lights.filter(one => Math.hypot(one.at.clientX - at.clientX, one.at.clientY - at.clientY) < 8.5).at(-1)!
    fireEvent.mouseMove(light(top.record), at)
    expect(document.querySelector('.hive-tip')).toHaveTextContent(record.text)
    fireEvent.click(light(top.record), at)
    expect(title()).toHaveTextContent(record.text)
    pressLight(record)
  }
})

test('a list is as it was left: what was unfolded, how far it was scrolled, and the row; after Remove, the next row', async () => {
  const h = on()
  const { rerender } = render(page(crowd, h))
  await press('Show 108 older')
  reading().scrollTop = 900
  fireEvent.scroll(reading())
  await userEvent.click(say(crowd[90]))
  expect(reading().scrollTop).toBe(0)
  await press('‹ All folders')
  expect(within(reading()).getAllByRole('listitem')).toHaveLength(120)
  expect(reading().scrollTop).toBe(900)
  expect(say(crowd[90])).toHaveFocus()
  // a folder's list is another one
  await userEvent.click(hive().getByRole('button', { name: /^a: / }))
  expect(within(reading()).getAllByRole('listitem')).toHaveLength(12)
  expect(reading().scrollTop).toBe(0)
  await press('‹ All folders')
  expect(reading().scrollTop).toBe(900)
  await userEvent.click(say(crowd[90]))
  const left = crowd.filter(record => record !== crowd[90])
  h.onReject.mockImplementation(async () => {
    // (a browser takes the focus from a button switched off)
    const remove = within(reading()).getByRole('button', { name: /^Remove: / })
    await waitFor(() => expect(remove).toBeDisabled())
    fireEvent.blur(remove)
    remove.blur()
    rerender(page(left, h))
  })
  await press(/^Remove: /)
  await waitFor(() => expect(say(crowd[91])).toHaveFocus())
  expect(within(reading()).getAllByRole('listitem')).toHaveLength(119)
  expect(reading().scrollTop).toBe(900)
})

test('Correct on a card goes on with the correction begun there before; only the open form is closed by it', async () => {
  render(page(three))
  await edit(port, ' DRAFT')
  await press('‹ All folders')
  await userEvent.click(within(row(port)).getByRole('button', { name: /^Correct: / }))
  expect(title()).toHaveTextContent(port.text)
  expect(screen.getByDisplayValue(`${port.text} DRAFT`)).toBeInTheDocument()
  await press(/^Correct: /)
  expect(screen.queryByRole('form')).toBeNull()
})
