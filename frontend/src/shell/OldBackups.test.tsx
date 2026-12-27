// Settings › Your data, Delete old backups (27 Dec 2026): asked once with the server's own numbers, which are sent back
// as the mark it made; where the list changed meanwhile nothing goes, and the new one is asked about.
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { BackupsDeleted, OldBackupsOut, Storage } from '../api/types'
import { when } from '../canvas/turns'
import { OldBackups } from './OldBackups'

afterEach(() => vi.restoreAllMocks())

const sizes = { db_mb: 1, backups_mb: 6596, copies_mb: 0, logs_mb: 0 }
const AT = '2026-12-26T05:10:00Z'
const seven: OldBackupsOut = { count: 7, mb: 5730.4, largest_mb: 850, kept_at: AT, kept_mb: 845.2, mark: 'm7' }

/** The card as Your data has it: read again after each change, `then` one after another. */
function Card({ first, then }: { first: OldBackupsOut | null; then: (OldBackupsOut | null)[] }) {
  const [old, setOld] = useState(first)
  const onChanged = async () => {
    const next = then.shift() ?? null
    setOld(next)
    return { ...sizes, old_backups: next } as Storage
  }
  return <OldBackups storage={{ ...sizes, kept: [], old_backups: old }} onChanged={onChanged} />
}
const answers = (...said: Partial<BackupsDeleted>[]) => {
  const post = vi.spyOn(api, 'post')
  for (const one of said) post.mockResolvedValueOnce({ deleted: 0, left: 0, refused: null, ...one })
  return post
}
const press = () => userEvent.click(screen.getByRole('button', { name: 'Delete old backups' }))
const yes = () => userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Delete them' }))

test('one backup or none: no card and no button', () => {
  const { container } = render(<Card first={null} then={[]} />)
  expect(container).toBeEmptyDOMElement()
})

test('it asks with how many, how much and which stays, the focus on the no; the yes sends the mark, and nothing else', async () => {
  const post = answers({ deleted: 7 })
  render(<Card first={seven} then={[null]} />)
  const newest = `The newest (845.2 MB), made ${when(AT)}, stays.`
  expect(screen.getByRole('region')).toHaveTextContent(`7 old backups of KOLONİ’s database (5,730.4 MB). ${newest}`)
  await press()
  const asked = screen.getByRole('alertdialog')
  expect(asked).toHaveTextContent('Delete 7 old backups (5,730.4 MB) for good?')
  expect(asked).toHaveTextContent(`${newest} The others cannot be brought back.`)
  expect(within(asked).getByRole('button', { name: 'Keep them' })).toHaveFocus()
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('alertdialog')).toBeNull()
  expect(post).not.toHaveBeenCalled()
  await press()
  await yes()
  expect(post.mock.calls).toEqual([['/storage/delete-old-backups', { mark: 'm7' }]])
  // The button is gone with them: what became of it is said, and has the focus.
  const said = await screen.findByRole('status')
  expect(said).toHaveTextContent(`7 old backups deleted. The newest, made ${when(AT)}, stays.`)
  expect(said).toHaveFocus()
  expect(screen.queryByRole('button')).toBeNull()
})

test('a newest much smaller than the largest that goes may hold less: said in the question, and only there and then', async () => {
  const lost = { ...seven, kept_mb: 0.3 }
  const { unmount } = render(<Card first={lost} then={[]} />)
  expect(screen.getByRole('region')).toHaveTextContent(`The newest (0.3 MB), made ${when(AT)}, stays.`)
  await press()
  expect(screen.getByRole('alertdialog')).toHaveTextContent(
    'It is much smaller than the largest one that goes (850 MB): it may hold less. The others cannot be brought back.',
  )
  unmount()
  render(<Card first={{ ...seven, kept_mb: 425 }} then={[]} />)
  await press()
  expect(screen.getByRole('alertdialog')).not.toHaveTextContent('much smaller') // (half of it is not)
})

test('a list that changed after the question: nothing went, and it asks again with the new numbers', async () => {
  const post = answers({ refused: 'changed' }, { deleted: 8 })
  const eight = { ...seven, count: 8, mb: 6000, kept_at: '2026-12-27T05:10:00Z', mark: 'm8' }
  render(<Card first={seven} then={[eight, null]} />)
  await press()
  await yes()
  await waitFor(() => expect(screen.getByRole('alertdialog')).toHaveTextContent('nothing was deleted yet'))
  expect(screen.getByRole('alertdialog')).toHaveTextContent('Delete 8 old backups (6,000 MB) for good?')
  expect(screen.getByRole('button', { name: 'Keep them' })).toHaveFocus()
  expect(screen.queryByRole('status')).toBeNull() // (no "Deleting…" left standing)
  expect(post).toHaveBeenCalledTimes(1)
  await yes()
  expect(post).toHaveBeenLastCalledWith('/storage/delete-old-backups', { mark: 'm8' })
  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('8 old backups deleted.'))
})

test('a list that changed and has no old one any more: said, not asked', async () => {
  answers({ refused: 'changed' })
  render(<Card first={seven} then={[null]} />)
  await press()
  await yes()
  expect(await screen.findByRole('status')).toHaveTextContent('Nothing was deleted: the backups have changed')
  expect(screen.queryByRole('alertdialog')).toBeNull()
})

test('the newest is damaged: nothing went, said with its date', async () => {
  answers({ refused: 'not_sound' })
  render(<Card first={seven} then={[seven]} />)
  await press()
  await yes()
  expect(await screen.findByRole('status')).toHaveTextContent(
    `Nothing was deleted: the newest backup, made ${when(AT)}, is damaged, not KOLONİ’s, or made by a newer KOLONİ than this one, so the older ones stay.`,
  )
  expect(screen.getByRole('button', { name: 'Delete old backups' })).toHaveFocus()
})

test('some could not be deleted, or the server could not be asked: said', async () => {
  const post = answers({ deleted: 5, left: 2 })
  const two = { ...seven, count: 2, mark: 'm2' }
  render(<Card first={seven} then={[two]} />)
  await press()
  await yes()
  expect(await screen.findByRole('status')).toHaveTextContent('5 old backups deleted. 2 could not be deleted: another')
  post.mockRejectedValueOnce(new Error('KOLONİ does not answer'))
  await press()
  await yes()
  expect(await screen.findByRole('alert')).toHaveTextContent('KOLONİ does not answer')
})

test('pressed twice while it works, it is sent once', async () => {
  let done = (_: BackupsDeleted) => {}
  const post = vi.spyOn(api, 'post').mockReturnValue(new Promise(resolve => (done = resolve)) as never)
  render(<Card first={seven} then={[null]} />)
  await press()
  await yes()
  await userEvent.click(screen.getByRole('button', { name: 'Deleting…' }))
  expect(screen.queryByRole('alertdialog')).toBeNull()
  expect(screen.getByRole('status')).toHaveTextContent('Deleting 7 old backups…')
  done({ deleted: 7, left: 0, refused: null })
  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('7 old backups deleted.'))
  expect(post).toHaveBeenCalledTimes(1)
})
