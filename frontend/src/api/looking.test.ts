import { renderHook } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { api } from './client'
import { CLIENT, lookingAt, useLooking } from './looking'
import { openEvents } from './sse'

/** The tab hidden or seen, as the browser says it: put back after each test (files share a worker). */
function tab(hidden: boolean) {
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden })
  document.dispatchEvent(new Event('visibilitychange'))
}

afterEach(() => {
  delete (document as { hidden?: boolean }).hidden
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

/** A stand-in EventSource that keeps each stream opened, for the test to open it. */
function streams() {
  const opened: { url: string; onopen: (() => void) | null }[] = []
  vi.stubGlobal(
    'EventSource',
    class {
      url: string
      onopen: (() => void) | null = null
      constructor(url: string) {
        this.url = url
        opened.push(this)
      }
      addEventListener() {}
      close() {}
    },
  )
  return opened
}

/** What each post was sent: its path and body (its signal left out). */
const sent = (post: { mock: { calls: unknown[][] } }) => post.mock.calls.map(call => call.slice(0, 2))

const open = (id: string) =>
  openEvents(
    id,
    0,
    () => {},
    () => {},
    () => {},
  )

test('the chat on screen says it is looked at, then not when its tab is hidden, its window left or it is put away', async () => {
  vi.spyOn(document, 'hasFocus').mockReturnValue(true)
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined)
  const said = () => post.mock.calls.map(([path, body]) => [path, (body as { looking: boolean }).looking])
  const { rerender, unmount } = renderHook(({ id }) => useLooking(id), { initialProps: { id: 'c1' as string | null } })
  await vi.waitFor(() =>
    expect(post.mock.lastCall?.slice(0, 2)).toEqual(['/conversations/c1/looking', { client: CLIENT, looking: true }]),
  )
  expect(lookingAt('c1')).toBe(true)
  tab(true)
  tab(false)
  rerender({ id: null }) // (another page of KOLONİ's over the chat)
  expect(lookingAt('c1')).toBe(false)
  rerender({ id: 'c2' })
  unmount()
  await vi.waitFor(() =>
    expect(said()).toEqual([
      ['/conversations/c1/looking', true],
      ['/conversations/c1/looking', false],
      ['/conversations/c1/looking', true],
      ['/conversations/c1/looking', false],
      ['/conversations/c2/looking', true],
      ['/conversations/c2/looking', false],
    ]),
  )
})

// (16 Dec, the guide's pictures: "on screen" and "not on screen" were sent at once - a late "on screen" landed after
// "not on screen", and the chat left for the Chats page counted as seen.)
test('a word waits for the one before it: "not on screen" never overtakes a slow "on screen"', async () => {
  vi.spyOn(document, 'hasFocus').mockReturnValue(true)
  const answers: (() => void)[] = []
  const post = vi.spyOn(api, 'post').mockImplementation(() => new Promise(done => answers.push(() => done(undefined))))
  const said = () => post.mock.calls.map(([, body]) => (body as { looking: boolean }).looking)
  const { rerender, unmount } = renderHook(({ id }) => useLooking(id), { initialProps: { id: 'c5' as string | null } })
  await vi.waitFor(() => expect(said()).toEqual([true]))
  rerender({ id: null }) // (the Chats page over it, while "on screen" is on its way)
  await Promise.resolve()
  expect(said()).toEqual([true]) // (not sent yet: the first has no answer)
  answers[0]()
  await vi.waitFor(() => expect(said()).toEqual([true, false]))
  answers[1]()
  unmount()
})

test('a stream opens with this page’s id and whether it looks, and says it again once it is open', async () => {
  vi.spyOn(document, 'hasFocus').mockReturnValue(true)
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined)
  const opened = streams()
  const { unmount } = renderHook(() => useLooking('c3'))
  open('c3')
  open('c4')
  expect(opened[0].url).toContain(`client=${CLIENT}&looking=true`)
  expect(opened[1].url).toContain('looking=false') // (not the chat on screen)
  await vi.waitFor(() => expect(post).toHaveBeenCalledTimes(1)) // (useLooking's own word)
  post.mockClear()
  opened[0].onopen?.()
  opened[1].onopen?.()
  await vi.waitFor(() =>
    expect(sent(post)).toEqual([
      ['/conversations/c3/looking', { client: CLIENT, looking: true }],
      ['/conversations/c4/looking', { client: CLIENT, looking: false }],
    ]),
  )
  unmount()
})

test('a stream that opened as on screen after the page left its chat says it is not', async () => {
  vi.spyOn(document, 'hasFocus').mockReturnValue(true)
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined)
  const opened = streams()
  const { rerender, unmount } = renderHook(({ id }) => useLooking(id), { initialProps: { id: 'c6' as string | null } })
  open('c6')
  expect(opened[0].url).toContain('looking=true')
  rerender({ id: null }) // (its "not on screen" reaches the server before the stream: kept by no subscription)
  await vi.waitFor(() => expect(post).toHaveBeenCalledTimes(2))
  post.mockClear()
  opened[0].onopen?.()
  await vi.waitFor(() =>
    expect(sent(post)).toEqual([['/conversations/c6/looking', { client: CLIENT, looking: false }]]),
  )
  unmount()
})

test('a word that never gets an answer is given up after 5 s, and the next one is sent', async () => {
  vi.spyOn(document, 'hasFocus').mockReturnValue(true)
  // (its 5 s, stood in for: each timeout's signal aborts when the test says)
  const timers: AbortController[] = []
  const timeout = vi.spyOn(AbortSignal, 'timeout').mockImplementation(() => {
    const timer = new AbortController()
    timers.push(timer)
    return timer.signal
  })
  // (as fetch does: no answer, until its signal aborts it)
  const post = vi
    .spyOn(api, 'post')
    .mockImplementation(
      (_path, _body, signal) =>
        new Promise((_done, fail) => signal?.addEventListener('abort', () => fail(new Error('aborted')))),
    )
  const said = () => post.mock.calls.map(([, body]) => (body as { looking: boolean }).looking)
  const { rerender, unmount } = renderHook(({ id }) => useLooking(id), { initialProps: { id: 'c7' as string | null } })
  await vi.waitFor(() => expect(said()).toEqual([true]))
  expect(timeout).toHaveBeenCalledWith(5000)
  rerender({ id: null })
  await Promise.resolve()
  expect(said()).toEqual([true])
  timers[0].abort() // (its 5 s are up)
  await vi.waitFor(() => expect(said()).toEqual([true, false]))
  timers[1].abort()
  unmount()
})
