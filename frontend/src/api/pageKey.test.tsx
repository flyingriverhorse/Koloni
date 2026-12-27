import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import { NEW_NOTE, PageLink } from '../shell/PageLink'
import { api, download, keyRefused, takeKey, withKey } from './client'

afterEach(() => vi.unstubAllGlobals())

test('the key the link opened the page with is kept, taken out of the address and carried by every request', async () => {
  history.replaceState(null, '', '/?x=1#key=k1')
  await takeKey()
  expect(location.hash).toBe('')
  expect(location.search).toBe('?x=1')
  expect(localStorage.getItem('koloni-key')).toBe('k1')
  const sent = vi.fn<typeof fetch>(async () => new Response('[]'))
  vi.stubGlobal('fetch', sent)
  await api.get('/projects')
  await api.post('/projects', { name: 'p' })
  expect(sent.mock.calls[0][1]).toMatchObject({ headers: { 'X-KOLONI-Key': 'k1' } })
  expect(sent.mock.calls[1][1]).toMatchObject({ headers: { 'X-KOLONI-Key': 'k1', 'Content-Type': 'application/json' } })
  // Where a header cannot go: an event stream, an image's source.
  expect(withKey('/api/conversations/c/events?after=3')).toBe('/api/conversations/c/events?after=3&key=k1')
  expect(withKey('/api/attachments/a/file')).toBe('/api/attachments/a/file?key=k1')
})

test('a page KOLONİ opened itself exchanges its one-time code for the key, once, and the code leaves the address', async () => {
  history.replaceState(null, '', '/#open=c0de')
  const sent = vi.fn<typeof fetch>(async () => new Response(JSON.stringify({ key: 'k2' })))
  vi.stubGlobal('fetch', sent)
  await takeKey()
  expect(sent).toHaveBeenCalledWith(
    '/api/open',
    expect.objectContaining({ method: 'POST', body: JSON.stringify({ code: 'c0de' }) }),
  )
  expect(location.hash).toBe('')
  expect(localStorage.getItem('koloni-key')).toBe('k2')
  expect(withKey('/api/x')).toBe('/api/x?key=k2')
  // Refused (used, or late): nothing is kept, and the code still leaves the address.
  localStorage.removeItem('koloni-key')
  history.replaceState(null, '', '/#open=c0de')
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response('{}', { status: 401 })),
  )
  await takeKey()
  expect(location.hash).toBe('')
  expect(localStorage.getItem('koloni-key')).toBeNull()
})

test('a download carries the key in its header, never in an address the browser keeps, and is saved under the name its answer gives', async () => {
  localStorage.setItem('koloni-key', 'k3')
  const sent = vi.fn<typeof fetch>(
    async () => new Response('# core', { headers: { 'Content-Disposition': 'attachment; filename="MEMORY.md"' } }),
  )
  vi.stubGlobal('fetch', sent)
  Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:core'), revokeObjectURL: vi.fn() })
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  await download('GET', '/projects/p/memory/export')
  expect(sent).toHaveBeenCalledWith(
    '/api/projects/p/memory/export',
    expect.objectContaining({ method: 'GET', headers: { 'X-KOLONI-Key': 'k3' } }),
  )
  const link = click.mock.contexts[0] as HTMLAnchorElement
  expect([link.href, link.download]).toEqual(['blob:core', 'MEMORY.md'])
  // A refusal throws, as any request's, and nothing is saved.
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify({ detail: 'origin not allowed' }), { status: 403 })),
  )
  await expect(download('POST', '/backup/export')).rejects.toThrow('origin not allowed')
  expect(click).toHaveBeenCalledTimes(1)
  click.mockRestore()
})

test('denetim-010 #20: a new #key= replaces the kept key only once the server takes it; a wrong one never locks the page out', async () => {
  localStorage.setItem('koloni-key', 'old')
  history.replaceState(null, '', '/#key=bad')
  const asked = vi.fn<typeof fetch>(async () => new Response('{}', { status: 401 }))
  vi.stubGlobal('fetch', asked)
  await takeKey()
  expect(asked).toHaveBeenCalledWith(
    '/api/answer-in',
    expect.objectContaining({ headers: { 'X-KOLONI-Key': 'bad' }, signal: expect.any(AbortSignal) }),
  )
  expect(localStorage.getItem('koloni-key')).toBe('old')
  expect(withKey('/api/x')).toBe('/api/x?key=old')
  expect(location.hash).toBe('')
  expect(keyRefused.now()).toBe(false)
  // Not a yes either: a proxy's 500 says nothing of the key.
  history.replaceState(null, '', '/#key=bad')
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response('', { status: 500 })),
  )
  await takeKey()
  expect(localStorage.getItem('koloni-key')).toBe('old')
  expect(location.hash).toBe('')
  // Not reached at all (KOLONİ stopped): the kept one stays.
  history.replaceState(null, '', '/#key=other')
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => Promise.reject(new TypeError('Failed to fetch'))),
  )
  await takeKey()
  expect(localStorage.getItem('koloni-key')).toBe('old')
  expect(location.hash).toBe('')
  // KOLONİ's own new link (Settings › Your data › Make a new link): taken.
  history.replaceState(null, '', '/#key=new')
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response('{"answer_in":null}')),
  )
  await takeKey()
  expect(localStorage.getItem('koloni-key')).toBe('new')
  expect(location.hash).toBe('')
  // The same key again asks nothing.
  history.replaceState(null, '', '/#key=new')
  const again = vi.fn<typeof fetch>()
  vi.stubGlobal('fetch', again)
  await takeKey()
  expect(again).not.toHaveBeenCalled()
  expect(location.hash).toBe('')
})

test('Make a new link: this page keeps the new key, and what it had asked with the old one is asked again, not refused', async () => {
  localStorage.setItem('koloni-key', 'old')
  let answer: (made: Response) => void = () => {}
  const sent: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn<typeof fetch>((address, init) => {
      const key = new Headers(init?.headers).get('X-KOLONI-Key')
      sent.push(`${init?.method} ${String(address)} ${key}`)
      if (address === '/api/open/new') return new Promise<Response>(resolve => (answer = resolve))
      return Promise.resolve(key === 'new' ? new Response('[]') : new Response('{}', { status: 401 }))
    }),
  )
  const user = userEvent.setup()
  render(<PageLink />)
  const part = () => screen.getByRole('region', { name: 'The link to KOLONİ' })
  await user.click(within(part()).getByRole('button', { name: 'Make a new link' }))
  const asked = within(part()).getByRole('alertdialog')
  expect(asked).toHaveTextContent(NEW_NOTE)
  await user.click(within(asked).getByRole('button', { name: 'Make a new link' }))
  // The server has the new key before the page does: what the page asks in between is refused on the old one.
  const between = api.get('/projects')
  answer(new Response('{"key":"new"}'))
  await expect(between).resolves.toEqual([])
  expect(sent).toEqual(['POST /api/open/new old', 'GET /api/projects old', 'GET /api/projects new'])
  expect(keyRefused.now()).toBe(false)
  expect(withKey('/api/x')).toBe('/api/x?key=new')
  expect(await within(part()).findByText(/^The new link is made\./)).toBeInTheDocument()
  await user.click(within(part()).getByRole('button', { name: 'Copy the link' }))
  expect(await navigator.clipboard.readText()).toBe(`${location.origin}/#key=new`)
})

// Last in this file: once refused, the page stays so.
test('a page the server refuses for want of the key says to open KOLONİ from its window, and nothing else', async () => {
  // (Any 401, whatever it says: only the key is asked with one.)
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response('{}', { status: 401 })),
  )
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Open KOLONİ from the link in its window')
  expect(screen.getByRole('alert')).toHaveTextContent('Settings › Your data › Copy the link.')
  expect(screen.queryByRole('button')).toBeNull()
})
