import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { Board, Hold } from '../api/types'
import { RunStatus } from './RunStatus'

afterEach(() => vi.unstubAllGlobals())

/** The strip's state, Stop and Resume, with no chat open. */
const bar = (onOpen: (id: string) => void = () => {}) => (
  <RunStatus
    conv={null}
    connection="open"
    board={{ conversations: [] } as unknown as Board}
    boardFailed={false}
    every={60_000}
    place={null}
    onOpen={onOpen}
    onChats={() => {}}
    projectId={null}
  />
)

const calm: Hold = {
  held: false,
  since: null,
  running: 3,
  stopped: [],
  stopping: 0,
  awake: false,
}
const held: Hold = {
  ...calm,
  held: true,
  since: '2026-10-27T09:30:00Z',
  running: 0,
  stopped: [
    {
      run_id: 'r1',
      conversation_id: 'c1',
      title: 'Fix the tests',
      project: 'shop',
      created_at: '2026-10-27T09:20:00Z',
    },
    {
      run_id: 'r2',
      conversation_id: 'c1',
      title: 'Fix the tests',
      project: 'shop',
      created_at: '2026-10-27T09:10:00Z',
    },
    { run_id: 'r3', conversation_id: 'c2', title: 'Nightly look', project: 'shop', created_at: '2026-10-27T09:00:00Z' },
  ],
  stays_stopped: '3 stopped answers stay stopped - send a message to go on.',
}

/** GET answers `reading`; each POST answers the next of `posted`, and from then on GET answers it too. */
function serve(reading: Hold, posted: Hold[]) {
  let now = reading
  const asked = vi.fn(async (_url: string, init?: RequestInit) => {
    if (init?.method === 'POST') now = posted.shift()!
    return new Response(JSON.stringify(now), { status: 200 })
  })
  vi.stubGlobal('fetch', asked)
  return asked
}

test('Stop everything asks first, saying what runs and what will be held - and Cancel stops nothing', async () => {
  const asked = serve(calm, [])
  render(bar())
  await userEvent.click(await screen.findByRole('button', { name: 'Stop everything' }))
  const ask = screen.getByRole('dialog', { name: 'Stop everything' })
  expect(ask).toHaveTextContent(
    '3 answers running in your chats will stop. What starts by itself is held until you resume.',
  )
  expect(ask).toHaveTextContent('Your own messages still run')
  await userEvent.click(within(ask).getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(asked.mock.calls.every(([, init]) => init?.method !== 'POST')).toBe(true)
})

test('once confirmed it lists what stopped and what is held; the bar says Held, and Resume lets it go', async () => {
  const asked = serve(calm, [held, calm])
  const onOpen = vi.fn()
  render(bar(onOpen))
  await userEvent.click(await screen.findByRole('button', { name: 'Stop everything' }))
  await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Stop everything' }))
  const list = await screen.findByRole('dialog', { name: 'Everything is held' })
  expect(asked.mock.calls.find(([, init]) => init?.method === 'POST')?.[0]).toBe('/api/hold')
  const stopped = within(list).getByRole('region', { name: 'Stopped' })
  expect(
    within(stopped)
      .getAllByRole('listitem')
      .map(li => li.textContent),
  ).toEqual(['Fix the tests · 2 answers', 'Nightly look'])
  expect(within(list).getByRole('region', { name: 'Held' })).toHaveTextContent('A report that would wake an answer')
  expect(list).toHaveTextContent('Your own messages still run')
  // R147: Resume does not start again what it stopped
  expect(list).toHaveTextContent('Resume: 3 stopped answers stay stopped - send a message to go on.')
  expect(screen.getByRole('button', { name: 'Held · Resume' })).toBeInTheDocument()

  await userEvent.click(within(list).getByRole('button', { name: 'Resume' }))
  expect(await screen.findByRole('button', { name: 'Stop everything' })).toBeInTheDocument()
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(asked.mock.calls.filter(([, init]) => init?.method === 'POST').map(([url]) => url)).toEqual([
    '/api/hold',
    '/api/hold/resume',
  ])
})

test('held from before (a restart, another tab), the bar says so and a stopped chat opens from the list', async () => {
  serve(held, [])
  const onOpen = vi.fn()
  render(bar(onOpen))
  await userEvent.click(await screen.findByRole('button', { name: 'Held · Resume' }))
  await userEvent.click(
    within(screen.getByRole('dialog', { name: 'Everything is held' })).getByRole('button', { name: 'Nightly look' }),
  )
  expect(onOpen).toHaveBeenCalledWith('c2')
})

test('chats of one title are told apart in the list: by project where those differ, else by when the turn was sent (B-175)', async () => {
  const at = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  const stopped = (...rows: [string, string, string | null, string][]) =>
    rows.map(([run_id, conversation_id, project, created_at]) => ({
      run_id,
      conversation_id,
      title: 'New conversation',
      project,
      created_at,
    }))
  const both = {
    ...held,
    stopped: [
      ...stopped(['r1', 'c1', 'shop', '2026-10-27T09:20:00Z'], ['r2', 'c3', 'blog', '2026-10-27T09:10:00Z']),
      held.stopped[2],
    ],
  }
  serve(both, [])
  const { unmount } = render(bar())
  await userEvent.click(await screen.findByRole('button', { name: 'Held · Resume' }))
  const list = within(screen.getByRole('dialog')).getByRole('region', { name: 'Stopped' })
  expect(
    within(list)
      .getAllByRole('listitem')
      .map(li => li.textContent),
  ).toEqual(['New conversation · shop', 'New conversation · blog', 'Nightly look'])
  unmount()

  serve(
    {
      ...held,
      stopped: stopped(['r1', 'c1', 'shop', '2026-10-27T09:20:00Z'], ['r2', 'c2', 'shop', '2026-10-27T09:10:00Z']),
    },
    [],
  )
  render(bar())
  await userEvent.click(await screen.findByRole('button', { name: 'Held · Resume' }))
  const same = within(screen.getByRole('dialog')).getByRole('region', { name: 'Stopped' })
  expect(
    within(same)
      .getAllByRole('listitem')
      .map(li => li.textContent),
  ).toEqual([`New conversation · ${at('2026-10-27T09:20:00Z')}`, `New conversation · ${at('2026-10-27T09:10:00Z')}`])
  cleanup()

  // B-180: sent in one minute - to the second
  const second = (iso: string) =>
    new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  serve(
    {
      ...held,
      stopped: stopped(['r1', 'c1', 'shop', '2026-10-27T09:20:40Z'], ['r2', 'c2', 'shop', '2026-10-27T09:20:05Z']),
    },
    [],
  )
  render(bar())
  await userEvent.click(await screen.findByRole('button', { name: 'Held · Resume' }))
  const minute = within(screen.getByRole('dialog')).getByRole('region', { name: 'Stopped' })
  expect(
    within(minute)
      .getAllByRole('listitem')
      .map(li => li.textContent),
  ).toEqual([
    `New conversation · ${second('2026-10-27T09:20:40Z')}`,
    `New conversation · ${second('2026-10-27T09:20:05Z')}`,
  ])
})

test('a turn slow to stop is said to be stopping, not left out; the button says Stopping… while it asks', async () => {
  let answer: (said: Response) => void = () => {}
  const asked = vi.fn(async (_url: string, init?: RequestInit) =>
    init?.method === 'POST'
      ? new Promise<Response>(done => (answer = done))
      : new Response(JSON.stringify(calm), { status: 200 }),
  )
  vi.stubGlobal('fetch', asked)
  render(bar())
  await userEvent.click(await screen.findByRole('button', { name: 'Stop everything' }))
  await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Stop everything' }))
  expect(within(screen.getByRole('dialog')).getByRole('button', { name: 'Stopping…' })).toBeDisabled()
  answer(
    new Response(JSON.stringify({ ...calm, held: true, since: '2026-10-27T09:30:00Z', stopping: 2 }), { status: 200 }),
  )
  const stopped = within(await screen.findByRole('dialog', { name: 'Everything is held' })).getByRole('region', {
    name: 'Stopped',
  })
  expect(stopped).toHaveTextContent('2 answers still stopping…')
  expect(stopped).not.toHaveTextContent('Nothing was running.')
})

test('held with nothing stopped, and not held with nothing running, say so; a refusal is said', async () => {
  const since = new Date('2026-10-27T09:30:00Z').toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  serve({ ...held, stopped: [], stays_stopped: null }, [])
  const { unmount } = render(bar())
  const resume = await screen.findByRole('button', { name: 'Held · Resume' })
  expect(resume).toHaveClass('stop-button hold-held')
  expect(resume).toHaveAttribute('title', 'Held: what was stopped and what is held, and Resume')
  await userEvent.click(resume)
  const list = screen.getByRole('dialog', { name: 'Everything is held' })
  expect(list.querySelector('.kicker')).toHaveTextContent(`Everything is held since ${since}`)
  expect(within(list).getByRole('region', { name: 'Stopped' })).toHaveTextContent(/^StoppedNothing was running\.$/)
  expect(within(list).getByRole('region', { name: 'Held' })).toHaveTextContent(
    /^HeldA report that would wake an answer$/,
  )
  expect(list).not.toHaveTextContent('Resume:')
  unmount()

  // Not held and nothing runs: Stop everything is in the state's panel. Refused, that is said there, and it stays.
  const asked = vi.fn(async (_url: string, init?: RequestInit) =>
    init?.method === 'POST'
      ? new Response(JSON.stringify({ detail: 'the server is busy' }), { status: 503 })
      : new Response(JSON.stringify({ ...calm, running: 0 }), { status: 200 }),
  )
  vi.stubGlobal('fetch', asked)
  render(bar())
  await userEvent.click(await screen.findByRole('button', { name: 'Nothing at work' }))
  const panel = screen.getByRole('dialog', { name: 'What is going on' })
  await userEvent.click(await within(panel).findByRole('button', { name: 'Stop everything' }))
  expect(panel).toHaveTextContent('Nothing is running now. What starts by itself is held until you resume.')
  expect(asked.mock.calls.every(([, init]) => init?.method !== 'POST')).toBe(true)
  await userEvent.click(within(panel).getByRole('button', { name: 'Stop everything' }))
  expect(await within(panel).findByRole('alert')).toHaveTextContent(/^the server is busy$/)
})

test('the focus is on the state once Stop is gone from under it: nothing runs any more', async () => {
  serve({ ...held, stopped: [] }, [{ ...calm, running: 0 }])
  render(bar())
  await userEvent.click(await screen.findByRole('button', { name: 'Held · Resume' }))
  await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Resume' }))
  await waitFor(() => expect(screen.getByRole('button', { name: 'Nothing at work' })).toHaveFocus())
  expect(screen.queryByRole('button', { name: /Stop everything|Resume/ })).toBeNull()
})

test('an answer that is not the hold as the server gives it is taken for not held: nothing is shown, nothing breaks', async () => {
  const asked = vi.fn(async () => new Response(JSON.stringify([]), { status: 200 }))
  vi.stubGlobal('fetch', asked)
  render(
    <div data-testid="bar">
      {bar()}
      <span>the rest of the bar</span>
    </div>,
  )
  await waitFor(() => expect(asked).toHaveBeenCalled())
  await act(async () => {})
  // (A throw here would take the whole tree down with it, the rest of the bar too.)
  expect(screen.getByTestId('bar')).toHaveTextContent(/Nothing at work.*the rest of the bar$/)
  expect(screen.queryByRole('button', { name: /Stop|Resume/ })).toBeNull()
})
