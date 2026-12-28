import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import { resetStoreForTests, useApp } from '../state/store'
import { convState, fileChange } from '../test-fixtures'
import { Viewer, type ViewerProps } from './Viewer'
import { linesAsked } from './ViewerHead'

const numbers = (from: number, to: number) => Array.from({ length: to - from + 1 }, (_, i) => `line ${from + i}`)
/** Forty lines: the 10th replaced, the 20th and 21st gone, one new after what was the 30th. */
const text = [...numbers(1, 9), 'line ten', ...numbers(11, 19), ...numbers(22, 30), 'new', ...numbers(31, 40)]
const diff = [
  '@@ -1,40 +1,39 @@',
  ...numbers(1, 9).map(one => ` ${one}`),
  '-line 10',
  '+line ten',
  ...numbers(11, 19).map(one => ` ${one}`),
  '-line 20',
  '-line 21',
  ...numbers(22, 30).map(one => ` ${one}`),
  '+new',
  ...numbers(31, 40).map(one => ` ${one}`),
].join('\n')

let onDisk: string | null
let gitDiff: { status: number; body: object }
let asked: string[]
beforeEach(() => {
  localStorage.clear()
  localStorage.setItem('koloni-diff-split', 'false')
  resetStoreForTests()
  useApp.setState({ projectId: 'p', conv: convState() })
  onDisk = `${text.join('\n')}\n`
  gitDiff = { status: 200, body: { diff } }
  asked = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      asked.push(url)
      const at = new URL(url, 'http://app').pathname
      if (at.endsWith('/changes/diff')) return new Response(JSON.stringify(gitDiff.body), { status: gitDiff.status })
      if (/\/file-changes\/.*\/diff$/.test(at)) return new Response(JSON.stringify({ diff }), { status: 200 })
      if (at.endsWith('/quote')) return new Response(String(init?.body), { status: 200 })
      if (at.endsWith('/file-history')) return new Response('null', { status: 200 })
      return new Response(JSON.stringify({ text: onDisk, size: 1, binary: false, too_large: false }), { status: 200 })
    }),
  )
})

const propsOf = (more: Partial<ViewerProps> = {}): ViewerProps => ({
  path: 'src/a.py',
  change: undefined,
  inGit: 'M',
  gitStamp: 'now',
  hasGit: true,
  view: undefined,
  shown: false,
  projectId: 'p',
  branch: null,
  who: 'Coder',
  live: false,
  always: false,
  onRun: () => {},
  onDecide: async () => {},
  waiting: 0,
  onNext: () => {},
  lines: null,
  ...more,
})
const viewer = (more: Partial<ViewerProps> = {}) => render(<Viewer {...propsOf(more)} />)
const all = (what: string) => Array.from(document.querySelectorAll(what))
const line = (n: number) => document.querySelector(`[data-line="${n}"]`) as HTMLElement
const number = (n: number) => line(n).querySelector('.diff-no')!
const file = () => userEvent.click(screen.getByRole('button', { name: 'File' }))

test('a shown text file opens on its whole text even when it has changes', async () => {
  viewer({ path: 'src/shop.js', shown: true })
  await waitFor(() => expect(line(39)).not.toBeNull())
  expect(line(39)).toHaveTextContent('line 40')
  expect(document.querySelector('.line-whole')).toBeInTheDocument()
})

test('it opens on what changed alone, the rest folded; its name says what became of it', async () => {
  viewer()
  expect(await screen.findByText('changed, 2 added, 3 removed, by Coder')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Changes' })).toHaveAttribute('aria-pressed', 'true')
  await waitFor(() => expect(line(10)).toHaveTextContent('line ten'))
  expect(line(3)).toBeNull()
  // What differs of a line is marked in both.
  expect(all('mark').map(one => one.textContent)).toEqual(['10', 'ten'])
  await userEvent.click(screen.getByRole('button', { name: 'Show 6 lines, unchanged' }))
  expect(line(3)).toHaveTextContent('line 3')
  expect(line(1)).toHaveFocus()
})

test('the whole file has its own numbers and its new lines marked; a thin line stands where lines went, and opens them there', async () => {
  viewer()
  await file()
  await waitFor(() => expect(line(39)).toHaveTextContent('line 40'))
  expect(document.querySelector('.diff-del')).toBeNull()
  expect(all('.diff-add').map(one => one.getAttribute('data-line'))).toEqual(['10', '29'])
  const went = screen.getByRole('button', { name: '2 lines removed here, show' })
  expect(screen.getByRole('button', { name: '1 line replaced here, show' })).toBeInTheDocument()
  // (between the lines they stood between)
  expect(went.previousElementSibling).toBe(line(19))
  expect(went.nextElementSibling).toBe(line(20))
  await userEvent.click(went)
  expect(went).toHaveAttribute('aria-expanded', 'true')
  expect(all('.diff-del .diff-text').map(one => one.textContent)).toEqual(['line 20', 'line 21'])
  // (by the numbers they had)
  expect(all('.diff-del .diff-no').map(one => one.textContent)).toEqual(['20', '21'])
  expect(line(20)).toHaveTextContent('line 22')
})

test('up and down go from one place that changed to the next, round, and say which', async () => {
  viewer()
  expect(await screen.findByText('3 changes')).toBeInTheDocument()
  const next = screen.getByRole('button', { name: 'The next change' })
  await userEvent.click(next)
  expect(screen.getByText('1 of 3 changes')).toBeInTheDocument()
  await userEvent.click(next)
  expect(document.querySelector('.line-here')).toHaveTextContent('line 20')
  await userEvent.click(next)
  await userEvent.click(next)
  expect(screen.getByText('1 of 3 changes')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'The change before' }))
  expect(screen.getByText('3 of 3 changes')).toBeInTheDocument()
  // In the whole file it is the same place.
  await file()
  await waitFor(() => expect(document.querySelector('.line-here')).toHaveAttribute('data-line', '29'))
})

test('lines are picked by their numbers - one, more with Shift or by dragging - and asked about, copied or let go of', async () => {
  viewer()
  await file()
  await waitFor(() => expect(line(39)).not.toBeNull())
  fireEvent.mouseDown(number(12))
  expect(screen.queryByRole('button', { name: 'Ask about this line' })).toBeNull()
  fireEvent.mouseUp(window)
  expect(screen.getByRole('button', { name: 'Ask about this line' })).toBeInTheDocument()
  fireEvent.mouseDown(number(14), { shiftKey: true })
  fireEvent.mouseUp(window)
  expect(all('.line-picked').map(one => one.getAttribute('data-line'))).toEqual(['12', '13', '14'])
  // Dragged upwards, over the text too; once let go the pointer picks nothing.
  fireEvent.mouseDown(number(8))
  fireEvent.mouseOver(line(6).querySelector('.diff-text')!, { clientY: 60 })
  fireEvent.mouseUp(window)
  fireEvent.mouseOver(line(2), { clientY: 20 })
  const bar = screen.getByRole('group', { name: 'Lines 6 to 8' })
  expect(line(8).nextElementSibling).toBe(bar.parentElement)
  userEvent.setup()
  const copied = vi.spyOn(navigator.clipboard, 'writeText')
  await userEvent.click(within(bar).getByRole('button', { name: 'Copy' }))
  expect(copied).toHaveBeenCalledWith('line 6\nline 7\nline 8')
  await userEvent.click(within(bar).getByRole('button', { name: 'Ask about these lines' }))
  await waitFor(() => expect(Object.values(useApp.getState().drafts).join()).toContain('line 6\n'))
  expect(Object.values(useApp.getState().drafts).join()).toMatch(/src\/a\.py.*6.*8/)
  expect(document.querySelector('.line-picked')).toBeNull()
  // Esc lets go of them first, and is not the page's.
  fireEvent.mouseDown(number(2))
  const page = vi.fn()
  window.addEventListener('keydown', page)
  fireEvent.keyDown(line(2), { key: 'Escape' })
  window.removeEventListener('keydown', page)
  expect(document.querySelector('.line-picked')).toBeNull()
})

test.each([false, true])('removed numbers pick the old lines only, split %s', async split => {
  localStorage.setItem('koloni-diff-split', String(split))
  viewer()
  await waitFor(() => expect(all('.diff-del .diff-no')).toHaveLength(3))
  const [, first, last] = all('.diff-del .diff-no')
  fireEvent.mouseDown(first)
  fireEvent.mouseOver(last, { clientY: 20 })
  fireEvent.mouseUp(window)
  expect(all('.line-picked .diff-text').map(el => el.textContent)).toEqual(['line 20', 'line 21'])
  await userEvent.click(screen.getByRole('button', { name: 'Ask about these lines' }))
  await waitFor(() => expect(Object.values(useApp.getState().drafts).join()).toContain('src/a.py:20–21 (removed)'))
  expect(Object.values(useApp.getState().drafts).join()).toContain('line 20\nline 21')
})

test('a line is gone to by its number; one folded away is shown in the whole file; what is no line is refused', async () => {
  viewer()
  const box = await screen.findByRole('textbox', { name: /^Go to a line/ })
  await userEvent.type(box, 'x{Enter}')
  expect(box).toBeInvalid()
  await userEvent.clear(box)
  await userEvent.type(box, '34-36{Enter}')
  await waitFor(() => expect(document.querySelectorAll('.line-picked')).toHaveLength(3))
  expect(screen.getByRole('button', { name: 'File' })).toHaveAttribute('aria-pressed', 'true')
  expect([
    linesAsked('7', 9),
    linesAsked('9 - 3', 9),
    linesAsked('8-20', 9),
    linesAsked('10', 9),
    linesAsked('0', 9),
  ]).toEqual([[7, 7], [3, 9], [8, 9], null, null])
})

test('opened at lines asked for, it is the whole file, they picked', async () => {
  viewer({ lines: { from: 5, to: 6, n: 1 } })
  await waitFor(() => expect(document.querySelectorAll('.line-picked')).toHaveLength(2))
  expect(screen.getByRole('button', { name: 'File' })).toHaveAttribute('aria-pressed', 'true')
})

test('a change that waits: what it wants, Approve and Reject, and the way to the next; the file is as it will be', async () => {
  const onNext = vi.fn()
  const change = fileChange('f1', 'r1', { path: 'src/a.py', kind: 'modify', status: 'proposed', diff })
  viewer({ change, waiting: 2, onNext })
  const waits = screen.getByRole('group', { name: 'Waits for you' })
  expect(waits).toHaveTextContent('Coder wants to change this file. It is not written yet.')
  expect(within(waits).getByRole('button', { name: 'Reject' })).toBeInTheDocument()
  await userEvent.click(within(waits).getByRole('button', { name: 'Next waiting, 2 in all' }))
  expect(onNext).toHaveBeenCalled()
  await file()
  await waitFor(() => expect(line(10)).toHaveTextContent('line ten'))
  // (the project's own text is not this yet)
  expect(asked.some(one => one.includes('/file?'))).toBe(false)
})

test('with no git, what is on record of it is marked; written again since, it says so and marks nothing', async () => {
  const change = fileChange('f1', 'r1', { path: 'src/a.py', kind: 'modify', status: 'applied', diff })
  const onDecide = vi.fn(async () => {})
  const { unmount } = viewer({ change, inGit: undefined, hasGit: false, onDecide })
  const made = screen.getByRole('group', { name: 'Its change' })
  expect(made).toHaveTextContent('Coder changed this in the project itself.')
  await userEvent.click(within(made).getByRole('button', { name: 'Put it back as it was' }))
  await file()
  await waitFor(() => expect(document.querySelectorAll('.diff-add')).toHaveLength(2))
  unmount()
  onDisk = 'something else\n'
  viewer({ change, inGit: undefined, hasGit: false })
  await file()
  expect(await screen.findByText(/^It was written again since/)).toBeInTheDocument()
  expect(document.querySelector('.diff-add, .line-gone')).toBeNull()
  expect(line(1)).toHaveTextContent('something else')
})

test('in git, an agent’s change is put back from More, its lines ticked in Source control; what the server refuses is said', async () => {
  const onDecide = vi.fn().mockRejectedValue(new Error('changed since'))
  viewer({ change: fileChange('f1', 'r1', { path: 'src/a.py', status: 'applied', diff }), onDecide })
  expect(screen.queryByRole('group', { name: 'Its change' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'More' }))
  expect(screen.getByRole('menuitem', { name: /^Tick its lines for a commit/ })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('menuitem', { name: /^Put it back as it was/ }))
  expect(onDecide).toHaveBeenCalledWith('revert')
  expect(await screen.findByRole('alert')).toHaveTextContent('changed since')
})

test('what git cannot show says why; a new file has no places to go to; an unchanged one is the file alone', async () => {
  gitDiff = { status: 415, body: { detail: 'not a text file' } }
  const { unmount } = viewer()
  expect(await screen.findByText('not a text file')).toBeInTheDocument()
  unmount()
  gitDiff = { status: 200, body: { diff: '@@ -0,0 +1,2 @@\n+a\n+b' } }
  const made = viewer({ inGit: '?' })
  await waitFor(() => expect(line(2)).toHaveTextContent('b'))
  expect(screen.queryByRole('button', { name: 'The next change' })).toBeNull()
  made.unmount()
  viewer({ inGit: undefined, who: null })
  expect(await screen.findByText('not changed')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Changes' })).toBeNull()
  await waitFor(() => expect(line(39)).not.toBeNull())
})

test('side by side, a line is across from the one that came in its place', async () => {
  localStorage.setItem('koloni-diff-split', 'true')
  viewer()
  const row = (await screen.findByText('10', { selector: 'mark' })).closest('.diff-row')!
  expect(row.children[1]).toHaveAttribute('data-line', '10')
  await userEvent.click(screen.getByRole('button', { name: 'One column' }))
  expect(document.querySelector('.diff-row')).toBeNull()
})

test('lines asked about are sent with the name the file had before it was renamed', async () => {
  viewer({ inGit: 'R', was: '.env', lines: { from: 5, to: 6, n: 1 } })
  await userEvent.click(await screen.findByRole('button', { name: 'Ask about these lines' }))
  await waitFor(() => expect(asked).toContain('/api/quote'))
  const [, sent] = vi.mocked(fetch).mock.calls.find(([url]) => url === '/api/quote')!
  expect(JSON.parse(String(sent!.body))).toEqual({
    path: 'src/a.py',
    was: '.env',
    part: false,
    text: 'line 5\nline 6',
  })
  expect(document.querySelector('[data-ask]')).toHaveAttribute('data-ask-was', '.env')
})

test('lines picked are let go when what they say changes; written again with them as they were, they stay', async () => {
  const props: Partial<ViewerProps> = { lines: { from: 5, to: 6, n: 1 } }
  const { rerender } = viewer(props)
  await waitFor(() => expect(all('.line-picked')).toHaveLength(2))
  onDisk = `${[...text, 'last'].join('\n')}\n`
  rerender(<Viewer {...propsOf({ ...props, gitStamp: 'later' })} />)
  await waitFor(() => expect(line(40)).toBeInTheDocument())
  expect(all('.line-picked')).toHaveLength(2)
  onDisk = `${['new top', ...text].join('\n')}\n`
  rerender(<Viewer {...propsOf({ ...props, gitStamp: 'last' })} />)
  await waitFor(() => expect(line(1)).toHaveTextContent('new top'))
  expect(all('.line-picked')).toHaveLength(0)
  expect(screen.queryByRole('button', { name: /Ask about/ })).toBeNull()
})
