import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { withKey } from '../api/client'
import { NEW_NOTE, PageLink, WHOEVER } from './PageLink'

const KEPT = 'koloni-key'
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  localStorage.removeItem(KEPT)
})

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
const part = () => screen.getByRole('region', { name: 'The link to KOLONİ' })
const press = (user: ReturnType<typeof userEvent.setup>, name: string) =>
  user.click(within(part()).getByRole('button', { name }))

test('Copy the link puts this page’s address with its key on the clipboard, asks the server nothing, and says who can use it', async () => {
  localStorage.setItem(KEPT, 'k1')
  const asked = vi.fn<typeof fetch>()
  vi.stubGlobal('fetch', asked)
  const user = userEvent.setup()
  render(<PageLink />)
  await press(user, 'Copy the link')
  expect(await navigator.clipboard.readText()).toBe(`${location.origin}/#key=k1`)
  expect(within(part()).getByRole('status')).toHaveTextContent(`Copied. ${WHOEVER}`)
  expect(within(part()).queryByRole('textbox')).toBeNull()
  expect(asked).not.toHaveBeenCalled()
})

test('where the browser refuses the clipboard, the link is in a field, selected', async () => {
  localStorage.setItem(KEPT, 'k1')
  const user = userEvent.setup()
  vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new DOMException('no', 'NotAllowedError'))
  render(<PageLink />)
  await press(user, 'Copy the link')
  const field = await within(part()).findByRole<HTMLInputElement>('textbox', { name: 'The link' })
  expect(field).toHaveValue(`${location.origin}/#key=k1`)
  expect(field).toHaveAttribute('readonly')
  expect(field).toHaveFocus()
  expect([field.selectionStart, field.selectionEnd]).toEqual([0, field.value.length])
  expect(within(part()).getByRole('status')).toHaveTextContent(WHOEVER)
})

// (One it makes: pageKey.test.tsx.)
test('a new link the server does not make is said, and the old key stays', async () => {
  localStorage.setItem(KEPT, 'old')
  const why = 'KOLONI_PAGE_KEY sets the link: change it there, then start KOLONİ again.'
  vi.stubGlobal(
    'fetch',
    vi.fn<typeof fetch>(async () => json({ detail: why }, 409)),
  )
  const user = userEvent.setup()
  render(<PageLink />)
  // (Asked first: the old one stops at once.)
  await press(user, 'Make a new link')
  expect(within(part()).getByRole('alertdialog')).toHaveTextContent(NEW_NOTE)
  await press(user, 'Keep this one')
  expect(fetch).not.toHaveBeenCalled()
  await press(user, 'Make a new link')
  await user.click(within(within(part()).getByRole('alertdialog')).getByRole('button', { name: 'Make a new link' }))
  expect(await within(part()).findByRole('alert')).toHaveTextContent(why)
  expect(withKey('/api/x')).toBe('/api/x?key=old')
})
