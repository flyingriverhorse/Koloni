import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { type Node, type NodeProps, ReactFlowProvider } from '@xyflow/react'
import type { ReactNode } from 'react'
import { expect, test, vi } from 'vitest'
import { type AgentData, type DiscussionData, type RequestData, statusWords } from './deriveGraph'
import type { FoundLook } from '../agents/foundWords'
import { AgentNode, AttachmentNode, DiscussionNode, PlanNode, RequestNode } from './nodes'
import { useApp } from '../state/store'

/** A node as the canvas draws it, outside any canvas: only what the node itself shows. */
function draw(node: ReactNode) {
  render(<ReactFlowProvider>{node}</ReactFlowProvider>)
}
/** What the canvas hands a node, as far as a node reads it. */
const props = <T,>(id: string, data: T) =>
  ({ id, data, selected: false }) as unknown as NodeProps<Node<T & Record<string, unknown>>>

/** The lines a node shows: its head, and each line under it. */
const lines = () => Array.from(document.querySelectorAll('.node-head, .node-body > *'), line => line.textContent)

test('what started a turn says who: you, or a trigger by its name with nobody watching', () => {
  const asked: RequestData = {
    text: 'Look the project over',
    time: '2026-10-05T10:00:00Z',
    queued: false,
    trigger: null,
  }
  draw(<RequestNode {...props('request:a', asked)} />)
  expect(screen.getByText('You')).toBeInTheDocument()
  expect(screen.queryByText(/nobody watching/)).not.toBeInTheDocument()
  draw(<RequestNode {...props('request:n', { ...asked, trigger: 'Nightly look' })} />)
  expect(screen.getByText('Trigger')).toBeInTheDocument()
  expect(screen.getByText('Nightly look · nobody watching')).toBeInTheDocument()
})

const coder: AgentData = {
  role: 'Coder',
  name: 'Coder 3',
  parentId: 'lead',
  provider: 'Codex',
  modelId: 'gpt-6.1',
  modelFrom: null,
  status: 'completed',
  activity: 'Completed',
  since: null,
  wrote: null,
  kind: null,
  sign: null,
  findings: null,
  inside: 0,
  summary: '3 tools · 2 commands · 1 file',
  attention: false,
  finished: true,
  open: true,
}

test('the user’s (5 Nov): an agent’s node is three lines - name and model, its state in plain words, what it did counted', () => {
  draw(<AgentNode {...props('agent:kid', coder)} />)
  expect(lines()).toEqual(['Coder 3 · Codex · gpt-6.1', 'Done ✓', '3 tools · 2 commands · 1 file'])
  // the model muted beside the name; both in full under the pointer
  expect(screen.getByText('· Codex · gpt-6.1')).toHaveClass('node-where')
  expect(screen.getByTitle('Coder 3 · Codex · gpt-6.1')).toBeInTheDocument()
  // its state's colour, by the label a state has everywhere
  expect(screen.getByText('Done ✓')).toHaveClass('status')
  expect(screen.getByText('Done ✓').style.color).toBe('var(--ok)')
  // nothing counted: no third line; no sub-cards, no tokens, no tier, no Raw on the node
  cleanup()
  draw(<AgentNode {...props('agent:kid', { ...coder, summary: '', provider: null, modelId: null })} />)
  expect(lines()).toEqual(['Coder 3', 'Done ✓'])
  // (Its one button: its window's.)
  expect(screen.getAllByRole('button').map(button => button.getAttribute('aria-label'))).toEqual([
    "Open Coder 3's window",
  ])
  expect(document.body).not.toHaveTextContent(/tokens|balanced|Raw/)
  // what it spent, where its provider counts so, ends the counts
  cleanup()
  draw(<AgentNode {...props('agent:kid', { ...coder, spent: '0.45 AI credits' })} />)
  expect(lines()[2]).toBe('3 tools · 2 commands · 1 file · 0.45 AI credits')
  // asked for Copilot's auto: the model it picked, as that
  cleanup()
  draw(
    <AgentNode {...props('agent:kid', { ...coder, provider: 'Copilot', modelId: 'gpt-6-luna', modelFrom: 'auto' })} />,
  )
  expect(lines()[0]).toBe('Coder 3 · Copilot · auto → gpt-6-luna')
})

test('what it found has its mark before its state’s words; found nothing, the tick stands without a word more', () => {
  const found = (look: FoundLook, line: string) => {
    cleanup()
    draw(<AgentNode {...props('agent:kid', { ...coder, findings: { look, line, detail: line } })} />)
    const mark = document.querySelector('.node-line .found-mark')!
    return [mark.getAttribute('aria-label'), lines()[1]]
  }
  expect(found('open', '2 findings → Coder')).toEqual(['To be mended', 'Done · 2 findings → Coder'])
  expect(found('mending', '1 of 2 mended → Coder')).toEqual(['Being mended', 'Done · 1 of 2 mended → Coder'])
  expect(found('done', '2 findings, all mended')).toEqual(['Dealt with', 'Done · 2 findings, all mended'])
  // (The box has room for what became of them; the whole stands under the pointer.)
  const kept = '3 findings: 1 mended, 2 left on purpose'
  expect(found('left', kept)).toEqual(['Left on purpose', 'Done · 1 mended, 2 left'])
  expect(screen.getByTitle(`Done · ${kept}`)).toBeInTheDocument()
  expect(found('done', 'no findings')).toEqual(['Dealt with', 'Done ✓'])
})

test('K29: a named job is the third line alone; what it did stands behind the state once its work is over', () => {
  const named = { ...coder, job: 'Add titleCase', spent: '0.45 AI credits' }
  const did = '3 tools · 2 commands · 1 file · 0.45 AI credits'
  draw(<AgentNode {...props('agent:kid', named)} />)
  expect(lines().slice(1)).toEqual([`Done ✓ · ${did}`, 'Add titleCase'])
  expect(screen.getByTitle(`Done ✓ · ${did}`)).toBeInTheDocument()
  expect(screen.getByTitle(`Add titleCase · ${did}`)).toBeInTheDocument()
  // each count a piece of its own: they give way from the last, the state after them
  expect(document.querySelectorAll('.live-facts > span')).toHaveLength(4)
  // nothing counted, and at work: the state's line as it is
  cleanup()
  draw(<AgentNode {...props('agent:kid', { ...named, summary: '', spent: null })} />)
  expect(lines().slice(1)).toEqual(['Done ✓', 'Add titleCase'])
  cleanup()
  draw(<AgentNode {...props('agent:kid', { ...named, status: 'running', activity: 'Writing', finished: false })} />)
  expect(lines().slice(1)).toEqual(['Writing', 'Add titleCase'])
  // waiting for your answer: no counts beside it, and what it asks stays under the pointer
  cleanup()
  const asks = { status: 'waiting_approval', activity: 'Waits for your answer', asks: 'Which one?', finished: false }
  draw(<AgentNode {...props('agent:kid', { ...named, ...asks } as AgentData)} />)
  expect(lines().slice(1)).toEqual(['Waits for your answer', 'Add titleCase'])
  expect(screen.getByTitle('Which one?')).toHaveTextContent('Waits for your answer')
})

test('the user’s (21 Nov): an agent’s node opens its window from an icon at its head’s right - one action, by pointer or keyboard', async () => {
  useApp.setState({ agentWindowId: null })
  const picked = vi.fn()
  render(
    <ReactFlowProvider>
      {/* (As the canvas's own handlers would: picking the node, or its double click, is not done too.) */}
      <div onClick={picked} onDoubleClick={picked} onKeyDown={picked}>
        <AgentNode {...props('agent:kid', coder)} />
      </div>
    </ReactFlowProvider>,
  )
  const open = screen.getByRole('button', { name: "Open Coder 3's window" })
  expect(open).toHaveAttribute('title', "Open Coder 3's window")
  expect(open.closest('.node-head')?.lastElementChild).toBe(open)
  expect(open).toHaveClass('nodrag')
  await userEvent.click(open)
  expect(useApp.getState().agentWindowId).toBe('kid')
  useApp.setState({ agentWindowId: null })
  open.focus()
  await userEvent.keyboard('{Enter}')
  expect(useApp.getState().agentWindowId).toBe('kid')
  expect(picked).not.toHaveBeenCalled()
  cleanup()
  // Nothing but an agent has one.
  draw(
    <RequestNode
      {...props('request:a', { text: 'Look', time: '2026-10-05T10:00:00Z', queued: false, trigger: null })}
    />,
  )
  expect(screen.queryByRole('button', { name: /window/ })).toBeNull()
  useApp.setState({ agentWindowId: null })
})

test('its state in plain words: working at what, waiting for your OK (lit), done with what it found, failed with why, stopped', () => {
  const said = (status: AgentData['status'], activity: string, findings: AgentData['findings'] = null) =>
    statusWords({ status, activity, findings })
  expect(said('running', 'editing a.py')).toBe('Working · editing a.py')
  expect(said('running', 'Thinking…')).toBe('Working · thinking…')
  expect(said('waiting_approval', 'Waits for your approval')).toBe('Waits for your OK')
  expect(said('waiting_approval', 'Waits for your answer')).toBe('Waits for your answer')
  expect(said('completed', 'Completed')).toBe('Done ✓')
  expect(said('completed', 'Completed', { look: 'open', line: '2 findings → Coder', detail: '' })).toBe(
    'Done · 2 findings → Coder',
  )
  expect(said('completed', 'Completed', { look: 'done', line: 'no findings', detail: '' })).toBe('Done ✓')
  expect(said('failed', 'Codex: quota reached')).toBe('Failed: Codex: quota reached')
  expect(said('failed', 'Stopped at its step limit')).toBe('Stopped at its step limit')
  expect(said('cancelled', 'Stopped')).toBe('Stopped')
  expect(said('waiting', 'Waiting for Coder')).toBe('Waiting for Coder')
  draw(
    <AgentNode
      {...props('agent:kid', {
        ...coder,
        status: 'waiting_approval',
        activity: 'Waits for your approval',
        attention: true,
        finished: false,
      })}
    />,
  )
  expect(document.querySelector('.node')).toHaveClass('node-approval')
  expect(screen.getByText('Waits for your OK')).toBeInTheDocument()
  // Waiting for your answer it says so; what it asks is under the pointer (0.1.4).
  cleanup()
  const asks = 'Should mean() of an empty list raise ZeroDivisionError, or return 0?'
  draw(
    <AgentNode
      {...props('agent:kid', {
        ...coder,
        status: 'waiting_approval',
        activity: 'Waits for your answer',
        asks,
        attention: true,
        finished: false,
      })}
    />,
  )
  expect(screen.getByTitle(asks)).toHaveTextContent(/^Waits for your answer$/)
})

test('an agent at work says what it does, how long it has worked, the tokens it wrote and its tier, each fact its own piece: they give way before the command', () => {
  vi.useFakeTimers({ now: Date.parse('2026-10-05T10:00:15Z') })
  try {
    const at = {
      ...coder,
      status: 'running' as const,
      finished: false,
      activity: 'pytest tests/test_mail.py',
      since: '2026-10-05T10:00:03Z',
      wrote: 1234,
      kind: 'Fast',
    }
    draw(<AgentNode {...props('agent:kid', at)} />)
    // (In full under the pointer, with the same facts as the line.)
    const line = screen.getByTitle('Working · pytest tests/test_mail.py · 12s · ↓ 1.2k tokens · Fast')
    expect(line).toHaveClass('node-now')
    expect(line).toHaveTextContent(/^pytest tests\/test_mail\.py · 12s · ↓ 1\.2k tokens · Fast$/)
    // The facts after what it does are pieces, the tier last: where the box is narrow, they go before it is cut.
    expect(line.querySelector('.node-live-what')).toHaveTextContent(/^pytest tests\/test_mail\.py$/)
    expect(Array.from(line.querySelectorAll('.live-facts > span'), piece => piece.textContent)).toEqual([
      ' · 12s',
      ' · ↓ 1.2k tokens',
      ' · Fast',
    ])
    act(() => void vi.advanceTimersByTime(50_000))
    expect(line).toHaveTextContent(/ · 1m 02s · /)
    expect(line).toHaveAttribute('title', 'Working · pytest tests/test_mail.py · 1m 02s · ↓ 1.2k tokens · Fast')
    // A CLI that does not say its tokens: no count, never a made-up one.
    cleanup()
    draw(<AgentNode {...props('agent:kid', { ...at, wrote: null })} />)
    expect(screen.getByTitle(/^Working · pytest tests\/test_mail\.py · \d+m? ?\d+s · Fast$/)).not.toHaveTextContent(
      /tokens/,
    )
    cleanup()
    draw(<AgentNode {...props('agent:kid', coder)} />)
    expect(screen.getByTitle('Done ✓')).not.toHaveClass('node-now')
    expect(document.querySelector('.live-facts')).toBeNull()
  } finally {
    vi.useRealTimers()
  }
})

test('a card shows only the dots a line uses (21 Nov): every dot kept, the unused one hidden', () => {
  /** The sides of the dots that show (`found-handle`: one hidden). */
  const shown = () =>
    Array.from(document.querySelectorAll('.react-flow__handle:not(.found-handle)'), dot =>
      dot.getAttribute('data-handlepos'),
    )
  const asked: RequestData = { text: 'Look', time: '2026-10-05T10:00:00Z', queued: false, trigger: null }
  const talk: DiscussionData = {
    topic: 'Keep hi?',
    line: 'Ended',
    members: ['Lead'],
    last: [],
    speaking: null,
    running: false,
  }
  const cards: [ReactNode, string[]][] = [
    // (Nothing comes into a message or a file; every line to a discussion goes into it; a plan has its straight
    // line.)
    [<RequestNode key="request" {...props('request:a', asked)} />, ['right']],
    [
      <AttachmentNode
        key="file"
        {...props('attachment:f', { name: 'a.ts', label: 'TS', colour: '--file-code', meta: '1 line' })}
      />,
      ['right'],
    ],
    [<DiscussionNode key="discussion" {...props('discussion:t', talk)} />, ['left']],
    [<PlanNode key="plan" {...props('plan:p', { status: 'proposed', by: null })} />, []],
    // (An agent keeps both.)
    [<AgentNode key="agent" {...props('agent:kid', coder)} />, ['left', 'right']],
  ]
  for (const [card, sides] of cards) {
    draw(card)
    expect(shown()).toEqual(sides)
    cleanup()
  }
})
