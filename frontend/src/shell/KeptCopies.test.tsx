// Kept copies have no cap and KOLONİ deletes none unasked: Settings › Your data says how many there are and
// what they take, warns above KEPT_WARN_MB, and offers each one's Discard - its card's own, asked first.
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Storage } from '../api/types'
import { when } from '../canvas/turns'
import { OPEN_CANVAS } from '../git/scm'
import { resetStoreForTests, useApp } from '../state/store'
import { KEPT_WARN_MB, KeptCopies } from './KeptCopies'

afterEach(() => {
  vi.restoreAllMocks()
  resetStoreForTests()
})

const DISCARD = 'Throw away Fix the login'
const sizes = { db_mb: 1, backups_mb: 0, copies_mb: 30, logs_mb: 0 }
const kept = (n: number, mb: number | null): Storage => ({
  ...sizes,
  kept: Array.from({ length: n }, (_, i) => ({
    merge_id: `m${i}`,
    conversation_id: 'c1',
    title: 'Fix the login',
    agent: `Coder ${i + 1}`,
    kept_at: `2026-11-2${i}T10:00:00Z`,
  })),
  kept_mb: mb,
})

test('none kept: nothing is said', () => {
  const { container } = render(<KeptCopies storage={kept(0, 0)} onChanged={async () => null} />)
  expect(container).toBeEmptyDOMElement()
})

test('how many are kept and what they take; a warning only above the line', () => {
  const { rerender } = render(<KeptCopies storage={kept(2, 12.5)} onChanged={async () => null} />)
  const region = screen.getByRole('region', { name: 'Kept copies' })
  expect(region).toHaveTextContent('2 copies (12.5 MB), not in the project yet')
  // Two of one chat told apart: by the agent, and when each was kept.
  const [first, second] = screen.getAllByRole('listitem')
  expect(first).toHaveTextContent(`Fix the loginCoder 1, kept ${when('2026-11-20T10:00:00Z')}`)
  expect(second).toHaveTextContent(`Fix the loginCoder 2, kept ${when('2026-11-21T10:00:00Z')}`)
  expect(screen.queryByRole('alert')).toBeNull()
  rerender(<KeptCopies storage={kept(1, KEPT_WARN_MB + 1)} onChanged={async () => null} />)
  expect(region).toHaveTextContent('1 copy (')
  expect(screen.getByRole('alert')).toHaveTextContent('Kept copies take over 1 GB')
  rerender(<KeptCopies storage={kept(1, null)} onChanged={async () => null} />)
  expect(region).toHaveTextContent('(size not counted)')
})

test('Discard asks first, then discards that copy as its card does and counts again; Keep it does nothing', async () => {
  const discarded = vi.spyOn(api, 'post').mockResolvedValue({})
  const onChanged = vi.fn().mockResolvedValue(null)
  render(<KeptCopies storage={kept(2, 3)} onChanged={onChanged} />)
  const discards = screen.getAllByRole('button', { name: DISCARD })
  await userEvent.click(discards[1])
  expect(screen.getByRole('alertdialog')).toHaveTextContent("Delete Coder 2's copy kept from “Fix the login”?")
  await userEvent.click(screen.getByRole('button', { name: 'Keep it' }))
  expect(discarded).not.toHaveBeenCalled()
  await userEvent.click(discards[1])
  await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Throw it away' }))
  await waitFor(() => expect(onChanged).toHaveBeenCalled())
  expect(discarded).toHaveBeenCalledWith('/merges/m1/reject')
})

test('a Throw it away that fails says why', async () => {
  vi.spyOn(api, 'post').mockRejectedValue(new Error('nothing of these changes can be decided like this'))
  render(<KeptCopies storage={kept(1, 3)} onChanged={async () => null} />)
  await userEvent.click(screen.getByRole('button', { name: DISCARD }))
  await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Throw it away' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('nothing of these changes can be decided')
})

test('Open chat goes to its chat, where its card is: on the canvas, Settings closed; one that cannot be opened says why', async () => {
  const openConversation = vi.fn().mockResolvedValue(undefined)
  useApp.setState({ openConversation })
  const canvas = vi.fn()
  window.addEventListener(OPEN_CANVAS, canvas)
  render(<KeptCopies storage={kept(1, 3)} onChanged={async () => null} />)
  const open = () => userEvent.click(screen.getByRole('button', { name: 'Open the chat of Fix the login' }))
  await open()
  expect(openConversation).toHaveBeenCalledWith('c1')
  expect(canvas).toHaveBeenCalledTimes(1)
  openConversation.mockRejectedValueOnce(new Error('there is no such chat'))
  await open()
  expect(await screen.findByRole('alert')).toHaveTextContent('there is no such chat')
  expect(canvas).toHaveBeenCalledTimes(1)
  window.removeEventListener(OPEN_CANVAS, canvas)
})

test('Throw all away asks once with how many, the focus on the no, and sends the ones in the list as it was pressed', async () => {
  const post = vi.spyOn(api, 'post').mockResolvedValue({ discarded: 2, left: [] })
  const onChanged = vi.fn().mockResolvedValue(null)
  const { rerender } = render(<KeptCopies storage={kept(2, 3)} onChanged={onChanged} />)
  await userEvent.click(screen.getByRole('button', { name: 'Throw all away' }))
  const asked = screen.getByRole('alertdialog')
  expect(asked).toHaveTextContent('Delete all 2 copies for good? What they hold is not in the project')
  expect(asked).toHaveTextContent('cannot be brought back')
  expect(within(asked).getByRole('button', { name: 'Keep them' })).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(post).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Throw all away' }))
  // (one that comes while it asks is not among them)
  rerender(<KeptCopies storage={kept(3, 4)} onChanged={onChanged} />)
  await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Delete them' }))
  expect(post.mock.calls).toEqual([['/merges/discard-all', { merge_ids: ['m0', 'm1'] }]])
  await waitFor(() => expect(onChanged).toHaveBeenCalledTimes(1))
  expect(await screen.findByRole('status')).toHaveTextContent('2 copies deleted.')
  // None left: it is still said, with nothing to press.
  rerender(<KeptCopies storage={kept(0, 0)} onChanged={onChanged} />)
  expect(screen.getByRole('status')).toHaveTextContent('2 copies deleted.')
  expect(screen.queryByRole('button')).toBeNull()
})

test('while Throw all away works the page says so', async () => {
  let done = (_: object) => {}
  vi.spyOn(api, 'post').mockReturnValue(new Promise(resolve => (done = resolve)) as never)
  render(<KeptCopies storage={kept(3, 3)} onChanged={async () => null} />)
  await userEvent.click(screen.getByRole('button', { name: 'Throw all away' }))
  await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Delete them' }))
  expect(screen.getByRole('status')).toHaveTextContent('Deleting 3 copies. This can take a while.')
  expect(screen.getByRole('button', { name: 'Deleting…' })).toHaveFocus()
  done({ discarded: 3, left: [] })
  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('3 copies deleted.'))
})

test('Throw all away: how many are left is said, each reason once; one that fails whole says why; one copy has no Throw all away', async () => {
  const why = 'Coder is at work again: its work waits until it is done'
  const left = [
    { merge_id: 'm0', why },
    { merge_id: 'm1', why },
    { merge_id: 'm2', why: 'its branch moved' },
  ]
  const post = vi.spyOn(api, 'post').mockResolvedValueOnce({ discarded: 1, left })
  const { rerender } = render(<KeptCopies storage={kept(4, 3)} onChanged={async () => null} />)
  const all = async () => {
    await userEvent.click(screen.getByRole('button', { name: 'Throw all away' }))
    await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Delete them' }))
  }
  await all()
  expect(await screen.findByRole('status')).toHaveTextContent(`1 copy deleted. 3 left: ${why}; its branch moved.`)
  post.mockRejectedValueOnce(new Error('KOLONİ does not answer'))
  await all()
  expect(await screen.findByRole('alert')).toHaveTextContent('KOLONİ does not answer')
  rerender(<KeptCopies storage={kept(1, 3)} onChanged={async () => null} />)
  expect(screen.queryByRole('button', { name: 'Throw all away' })).toBeNull()
})
