import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, test, vi } from 'vitest'
import { requestOf } from '../canvas/thread.fixtures'
import { agent, convState, question, run } from '../test-fixtures'
import { RunStatus } from './RunStatus'

test('a turn waiting on a question waits for you: the dot, with its word as its title - how many, and the way there, is the rail’s Work badge (tek-ev §1)', () => {
  const conv = convState({
    runs: [run('r', 'waiting_approval')],
    agents: [agent('r')],
    questions: [question('q', 'r')],
  })
  const { container } = render(<RunStatus conv={conv} connection="open" />)
  // (The dot in the warning colour, and no words in the bar: the top bar's Ready pill went in 0.1.11, the count is the rail's.)
  expect(container.querySelector('.tag-warn > .dot')).toBeInTheDocument()
  expect(container.querySelector('.tag-warn')).toHaveAttribute('title', 'waits for you')
  expect(screen.queryByText(/WAITS FOR YOU/)).toBeNull()
  // A screen reader is told in words what the dot says: hidden from sight, the width as it was.
  expect(container.querySelector('.tag-warn')).toHaveTextContent(/^, waits for you$/)
  expect(screen.getByText(', waits for you')).toHaveClass('visually-hidden')
})

test('a turn waiting on something else is the same: the dot, its words for a screen reader alone', () => {
  const conv = convState({
    runs: [run('r', 'waiting_approval')],
    agents: [agent('r')],
    questions: [question('q', 'r', { status: 'answered', answer: 'hey' })],
  })
  const { container } = render(<RunStatus conv={conv} connection="open" />)
  const tag = container.querySelector('.tag-warn') as HTMLElement
  expect(tag).toHaveTextContent(/^, waits for you$/)
  expect(within(tag).getByText(', waits for you')).toHaveClass('visually-hidden')
})

test('reconnecting is said on its own; a turn in its word and colour, the one sub-agent at work by name, and its tokens', () => {
  const { container, rerender } = render(<RunStatus conv={null} connection="reconnecting" />)
  expect(container).toHaveTextContent(/^Reconnecting…$/)
  expect(screen.getByText('Reconnecting…')).toHaveClass('tag tag-warn')
  const conv = convState({
    runs: [run('r', 'running')],
    agents: [
      agent('r', 'waiting', { id: 'lead', input_tokens: 1000, output_tokens: 200 }),
      // (No name of its own: its role's.)
      agent('r', 'running', { id: 's1', name: '', role_name: 'Coder', depth: 1, input_tokens: 200, output_tokens: 34 }),
    ],
  })
  rerender(<RunStatus conv={conv} connection="open" />)
  expect(screen.queryByText('Reconnecting…')).toBeNull()
  const status = container.querySelector('[data-run="running"]')
  expect(status).toHaveClass('tag tag-accent')
  expect(status).toHaveTextContent(/^WORKING · Coder$/)
  expect(screen.getByText('in 1,200 · out 234')).toHaveClass('mono muted topbar-tokens')
  expect(screen.getByRole('button', { name: 'context 1,000 tokens' })).toHaveAttribute('aria-expanded', 'false')
  // An agent that did not say its tokens: what was said, and how many did not.
  rerender(
    <RunStatus
      conv={{ ...conv, agents: [conv.agents[0], { ...conv.agents[1], output_tokens: null }] }}
      connection="open"
    />,
  )
  expect(screen.getByText('≥ 1k tokens · 1 unknown')).toBeInTheDocument()
  // Over: its word, nobody named.
  const ended = conv.agents.map(one => ({ ...one, status: 'cancelled' as const }))
  rerender(<RunStatus conv={{ ...conv, runs: [run('r', 'cancelled')], agents: ended }} connection="open" />)
  expect(container.querySelector('[data-run="cancelled"]')).toHaveTextContent(/^STOPPED$/)
})

test('while agents of the request work on after its answer, it says so as the box does, in the colour of work', () => {
  const { container, rerender } = render(<RunStatus conv={requestOf(30)} connection="open" />)
  const tag = () => container.querySelector('[data-run="completed"]')
  expect(tag()).toHaveTextContent(/^ANSWERED · 2 agents at work$/)
  expect(tag()).toHaveClass('tag-accent')
  // (a woken answer is the one shown; the Tester was opened by the first)
  rerender(<RunStatus conv={requestOf(90)} connection="open" />)
  expect(tag()).toHaveTextContent(/^ANSWERED · 1 agent at work$/)
  rerender(<RunStatus conv={requestOf()} connection="open" />)
  expect(tag()).toHaveTextContent(/^DONE$/)
  expect(tag()).toHaveClass('tag-ok')
})

// Slice 77a: how full the Lead's context is, as its window says it.
describe('the header says how full the lead’s context is', () => {
  test('of its window, where that is known', () => {
    const conv = convState({
      runs: [run('r', 'completed')],
      agents: [agent('r', 'completed', { input_tokens: 620, context_window: 1000 })],
    })
    render(<RunStatus conv={conv} connection="open" />)
    expect(screen.getByText('context 62%')).toBeInTheDocument()
  })

  test('its tokens where the window is not known; “–” for a CLI or with nothing measured, the button there all the same', () => {
    const conv = convState({
      runs: [run('r', 'completed')],
      agents: [agent('r', 'completed', { input_tokens: 12345 })],
    })
    const { unmount } = render(<RunStatus conv={conv} connection="open" />)
    expect(screen.getByText('context 12,345 tokens')).toBeInTheDocument()
    unmount()
    const cli = convState({
      runs: [run('r', 'completed')],
      agents: [agent('r', 'completed', { input_tokens: 12345, provider_mode: 'reads' })],
    })
    const { unmount: gone } = render(<RunStatus conv={cli} connection="open" />)
    expect(screen.getByRole('button', { name: 'context –' })).toBeInTheDocument()
    expect(screen.queryByText(/12,345/)).toBeNull() // (its count is not what it holds)
    gone()
    const none = convState({ runs: [run('r', 'completed')], agents: [agent('r', 'completed')] })
    const { unmount: away } = render(<RunStatus conv={none} connection="open" />)
    expect(screen.getByRole('button', { name: 'context –' })).toBeInTheDocument()
    away()
    // A lead that never started: nothing to open.
    const proposed = convState({ runs: [run('r', 'running')], agents: [agent('r', 'proposed', { started_at: null })] })
    expect(render(<RunStatus conv={proposed} connection="open" />).container.textContent).not.toMatch(/context/)
  })
})

test('a native CLI’s context is what it says itself, live and after: never its turn’s tokens in, which add up its calls', async () => {
  const lead = agent('r', 'completed', {
    provider_mode: 'native',
    compacts_itself: true,
    input_tokens: 350000,
    output_tokens: 54,
    context_window: 100000,
    cli_context_used: 13600,
    cli_context_window: 272000,
  })
  const conv = convState({ runs: [run('r', 'completed')], agents: [lead] })
  const { rerender } = render(<RunStatus conv={conv} connection="open" />)
  expect(screen.getByText('in 350,000 · out 54')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'context 5%' }))
  const panel = screen.getByRole('dialog', { name: 'Each agent’s context' })
  expect(within(panel).getByRole('listitem')).toHaveTextContent('5%13,600 / 272,000')
  const live = { [lead.id]: { context: { used: 27200, window: 272000 }, plan: null } }
  rerender(<RunStatus conv={{ ...conv, live }} connection="open" />)
  expect(screen.getByRole('button', { name: 'context 10%' })).toBeInTheDocument()
  // It said none: a dash, not 350% of the window KOLONİ holds its session to.
  const silent = { ...lead, cli_context_used: null, cli_context_window: null }
  rerender(<RunStatus conv={{ ...conv, agents: [silent] }} connection="open" />)
  expect(screen.getByRole('button', { name: 'context –' })).toBeInTheDocument()
  expect(within(panel).getByRole('listitem')).toHaveTextContent('–– / 100,000')
})

// A CLI lead KOLONİ compacts (it starts each turn anew), and one that goes on in its session (compacts itself).
test('a CLI lead has a note and no Compact now: KOLONİ summarises it, or “compacts itself” where its session goes on', async () => {
  const lead = (compacts_itself: boolean) =>
    convState({
      runs: [run('r', 'completed')],
      agents: [agent('r', 'completed', { provider_mode: 'native', provider_name: 'agy', compacts_itself })],
    })
  const { unmount } = render(<RunStatus conv={lead(false)} connection="open" />)
  await userEvent.click(screen.getByRole('button', { name: 'context –' }))
  const anew = screen.getByRole('dialog', { name: 'Each agent’s context' })
  expect(within(anew).getByText('KOLONİ summarises a very long chat where its window is known')).toBeInTheDocument()
  expect(within(anew).queryByRole('button', { name: 'Compact now' })).toBeNull()
  expect(within(anew).queryByText('compacts itself')).toBeNull()
  unmount()
  render(<RunStatus conv={lead(true)} connection="open" />)
  await userEvent.click(screen.getByRole('button', { name: 'context –' }))
  const resumes = screen.getByRole('dialog', { name: 'Each agent’s context' })
  expect(within(resumes).getByText('compacts itself')).toBeInTheDocument()
  expect(within(resumes).queryByRole('button', { name: 'Compact now' })).toBeNull()
})

test('a CLI lead at work has neither: whether its session is kept cannot be told then', async () => {
  const conv = convState({
    runs: [run('r', 'running')],
    agents: [agent('r', 'running', { provider_mode: 'native' })],
  })
  render(<RunStatus conv={conv} connection="open" />)
  await userEvent.click(screen.getByRole('button', { name: 'context –' }))
  const panel = screen.getByRole('dialog', { name: 'Each agent’s context' })
  expect(within(panel).getByRole('listitem')).toHaveTextContent('Orchestrator')
  expect(within(panel).queryByText(/KOLONİ summarises|compacts itself/)).toBeNull()
  expect(within(panel).queryByRole('button', { name: 'Compact now' })).toBeNull()
})

test('a CLI lead run step by step says each step is sent a trimmed history, not that it compacts itself', async () => {
  const conv = convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed', { provider_mode: 'step', compacts_itself: true })],
  })
  render(<RunStatus conv={conv} connection="open" />)
  await userEvent.click(screen.getByRole('button', { name: 'context –' }))
  const panel = screen.getByRole('dialog', { name: 'Each agent’s context' })
  expect(within(panel).getByText('each step is sent a trimmed history; not compacted')).toBeInTheDocument()
  expect(within(panel).queryByText('compacts itself')).toBeNull()
  expect(within(panel).queryByRole('button', { name: 'Compact now' })).toBeNull()
})

// K-baglam-paneli: the lead's context opens each agent's of the turn.
describe('the context in the top bar opens each agent’s', () => {
  afterEach(() => vi.unstubAllGlobals())
  const team = (leadStatus: ReturnType<typeof agent>['status'] = 'completed') =>
    convState({
      runs: [run('r', leadStatus === 'completed' ? 'completed' : 'running')],
      agents: [
        agent('r', leadStatus, { input_tokens: 620, context_window: 1000 }),
        agent('r', 'completed', { id: 's1', name: 'Coder', role_name: 'Coder', depth: 1, input_tokens: 4000 }),
        agent('r', 'completed', {
          id: 's2',
          name: 'Claude',
          role_name: 'Reviewer',
          depth: 1,
          provider_mode: 'native',
          compacts_itself: true,
          input_tokens: 9000,
        }),
        // Never started: not listed.
        agent('r', 'proposed', { id: 's3', name: 'Tester', role_name: 'Tester', depth: 1, started_at: null }),
      ],
    })
  const open = async () => userEvent.click(screen.getByRole('button', { name: 'context 62%' }))
  const row = (name: string) => screen.getByText(name).closest('li') as HTMLElement

  test('each agent with its % and in / window, unknown as “–”; a CLI compacts itself; Compact now only on a finished Orchestrator on an API model', async () => {
    const asked = vi.fn(
      async () => new Response(JSON.stringify(agent('r', 'completed', { summarised: 2 })), { status: 200 }),
    )
    vi.stubGlobal('fetch', asked)
    render(<RunStatus conv={team()} connection="open" />)
    await open()
    const panel = screen.getByRole('dialog', { name: 'Each agent’s context' })
    expect(panel).toHaveFocus()
    expect(row('Orchestrator')).toHaveTextContent('62%620 / 1,000')
    expect(within(panel).queryByText('Lead')).toBeNull()
    expect(within(row('Orchestrator')).getByRole('button', { name: 'Compact now' })).toBeInTheDocument()
    // The window not known: no % made up.
    expect(row('Coder')).toHaveTextContent('–4,000 / –')
    expect(row('Claude')).toHaveTextContent('–– / –')
    expect(within(row('Claude')).getByText('compacts itself')).toBeInTheDocument()
    expect(within(panel).getAllByRole('listitem')).toHaveLength(3)
    expect(within(panel).getAllByRole('button', { name: 'Compact now' })).toHaveLength(1)
    await userEvent.click(within(row('Orchestrator')).getByRole('button', { name: 'Compact now' }))
    expect(asked).toHaveBeenCalledWith('/api/agents/r/compact', expect.objectContaining({ method: 'POST' }))
    expect(await within(panel).findByText('Compacted: 2 messages more summarised.')).toHaveAttribute('role', 'status')
  })

  test('while the lead is at work Compact now says why, and does nothing', async () => {
    const asked = vi.fn()
    vi.stubGlobal('fetch', asked)
    render(<RunStatus conv={team('running')} connection="open" />)
    await open()
    const button = within(row('Orchestrator')).getByRole('button', { name: 'Compact now' })
    expect(button).toHaveAttribute('aria-disabled', 'true')
    expect(button).toHaveAccessibleDescription(/It is at work: it is compacted at its next step/)
    await userEvent.click(button)
    expect(within(row('Orchestrator')).getByRole('status')).toHaveTextContent(/Compact it once its work is over/)
    // (Compact's own request only: files share their modules, `isolate: false` - on CI another file's timer fetched
    // here once, a DELETE of /api/attachments/long.)
    expect(asked.mock.calls.filter(([url]) => String(url).endsWith('/compact'))).toEqual([])
  })

  test('Esc and a click outside close it, the focus back on its button', async () => {
    render(
      <>
        <button type="button">elsewhere</button>
        <RunStatus conv={team()} connection="open" />
      </>,
    )
    const trigger = screen.getByRole('button', { name: 'context 62%' })
    await open()
    expect(trigger).toHaveAttribute('aria-expanded', 'true')
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
    await open()
    await userEvent.click(document.body)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
  })
})
