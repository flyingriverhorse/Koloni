import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { type Node, type NodeProps, ReactFlowProvider } from '@xyflow/react'
import { expect, test, vi } from 'vitest'
import { talkColours } from '../agents/teamRun'
import { api } from '../api/client'
import { MessageList } from '../chat/MessageList'
import type { ConvState } from '../state/applyEvent'
import { agent, assistantMessage, convState, note, run, toolCall, userMessage } from '../test-fixtures'
import { deriveGraph } from './deriveGraph'
import { foldGraph } from './foldGraph'
import { blockSize, crosses, layoutGraph } from './layout'
import type { SharedData } from './sharedColumn'
import { SharedNode } from './SharedNode'
import { NodeActions, ToggleGroup } from './toggleGroup'

// Teams and recipes are gone (0.2.1). An old chat that ran them still opens: its agents a tree under the Orchestrator,
// its old tool calls plain rows. (Cases kept from the team tests that guarded more than teams.)

const coder = (over = {}) =>
  agent('r', 'running', {
    id: 'coder',
    role_name: 'Coder',
    name: 'Coder',
    parent_agent_id: 'r',
    depth: 1,
    tool_call_id: 's1',
    ...over,
  })
const turn = (over: Partial<ConvState> = {}) =>
  convState({
    runs: [run('r', 'running')],
    messages: [userMessage('r', 'build the items page')],
    agents: [agent('r', 'waiting'), coder()],
    toolCalls: [toolCall('s1', 'r', 'spawn_agent', 'running')],
    ...over,
  })

/** An old chat whose turn ran a team's recipe: its picks and requests on record as tool calls (its team rows are gone). */
function teamed(): ConvState {
  return turn({
    messages: [userMessage('r', 'build the items page'), assistantMessage('m', 'r', 'On it.')],
    toolCalls: [
      toolCall('p1', 'r', 'pick_teams', 'succeeded', JSON.stringify({ teams: [{ team: 'Web app', why: 'a page' }] }), {
        message_id: 'm',
      }),
      toolCall('s1', 'r', 'spawn_agent', 'running', '{}', { message_id: 'm' }),
      toolCall('q1', 'r', 'request_work', 'succeeded', JSON.stringify({ to: 'Docs', what: 'a page' }), {
        agent_id: 'coder',
      }),
    ],
  })
}

test('an old chat that ran a team’s recipe opens: the Canvas draws its agents as a tree', () => {
  const g = deriveGraph(teamed())
  expect(g.nodes.map(n => `${n.kind} ${n.id}`)).toEqual(['request request:r', 'agent agent:r', 'agent agent:coder'])
  expect(g.edges.map(e => e.id)).toEqual(['request:r>agent:r', 'agent:r>agent:coder'])
  // Nothing of a frame: no team, no round, no Judge, no request line.
  expect(layoutGraph(g.nodes, g.edges).positions['agent:coder']).toBeDefined()
})

test('an old chat that ran a team’s recipe opens in the chat: its pick is a plain row, no team named', () => {
  const { container } = render(
    <MessageList
      state={teamed()}
      onRemoveQueued={() => {}}
      onOpenChange={() => {}}
      onDecide={vi.fn()}
      onDecideCommand={vi.fn()}
    />,
  )
  const said = container.textContent ?? ''
  expect(said).toContain('build the items page')
  // The Orchestrator's pick of teams: a plain row of its tool, by its name - no line of its own, no team named.
  expect(said).toContain('pick_teams')
  expect(said).not.toMatch(/Web app|Teams' work/)
})
test('each pair of agents that talked has a colour of its own, the same on every screen', () => {
  const pairs = ['a|b', 'a|c', 'b|c', 'c|d']
  const colours = talkColours(pairs)
  expect(new Set(colours.values()).size).toBe(pairs.length)
  expect([...talkColours([...pairs].reverse())].sort()).toEqual([...colours].sort())
})

test('the user’s (6 Nov): an agent’s card says what it left out - “+2 more notes” - and a click unfolds it in place, “Fewer” folds it again', async () => {
  const notes = [1, 2, 3, 4].map(n => note(`n${n}`, 'r', { agent_id: 'coder', content: `web note ${n}` }))
  const g = deriveGraph(turn({ boardPosts: notes }))
  const id = 'shared:r:agent:coder'
  const card = (folds: Record<string, boolean>) => foldGraph(g, folds).nodes.find(n => n.id === id)!.data as SharedData
  const said = (data: SharedData) =>
    data.rows.map(r => (r.kind === 'notebook' ? r.text.replace(/^.*“(.*)”$/, '$1') : r.text))
  // Folded: the newest two notes, and what is left out, by its name.
  expect(said(card({}))).toEqual(['web note 3', 'web note 4', '+2 more notes'])
  expect(said(card({ [id]: true }))).toEqual(['web note 1', 'web note 2', 'web note 3', 'web note 4', 'Fewer'])
  // Unfolded, laid out as tall as it is, on no other box.
  const open = foldGraph(g, { [id]: true })
  const { positions, sizes } = layoutGraph(open.nodes, open.edges)
  const box = (one: string) => ({ ...positions[one], ...(sizes[one] ?? { width: 220, height: 104 }) })
  const drawn = { ...positions[id], width: 234, height: blockSize(card({ [id]: true })).height }
  expect(drawn.height).toBeGreaterThan(blockSize(card({})).height)
  for (const other of open.nodes.filter(n => !n.parent && n.id !== id && positions[n.id]).map(n => box(n.id)))
    expect(crosses({ x1: drawn.x, y1: drawn.y, x2: drawn.x + drawn.width, y2: drawn.y + drawn.height }, [other])).toBe(
      false,
    )
  // "+N more" is a button that unfolds the card; "Fewer" folds it.
  const toggle = vi.fn()
  const draw = (data: SharedData) =>
    render(
      <ReactFlowProvider>
        <ToggleGroup.Provider value={toggle}>
          <SharedNode
            {...({ id, data, selected: false } as unknown as NodeProps<Node<SharedData & Record<string, unknown>>>)}
          />
        </ToggleGroup.Provider>
      </ReactFlowProvider>,
    )
  draw(card({}))
  await userEvent.click(screen.getByRole('button', { name: '+2 more notes' }))
  cleanup()
  draw(card({ [id]: true }))
  await userEvent.click(screen.getByRole('button', { name: 'Fewer' }))
  expect(toggle.mock.calls).toEqual([[id], [id]])
  cleanup()
  // With no more than two of a kind, nothing to unfold.
  const two = deriveGraph(turn({ boardPosts: notes.slice(0, 2) })).nodes.find(n => n.id === id)!.data as SharedData
  expect(two.all).toBeUndefined()
})

test('a card’s rows: a note in full on hover, the memory page; its name lights its agent; no fold, no close', async () => {
  const light = vi.fn()
  const openMemory = vi.fn()
  const g = deriveGraph(
    turn({
      boardPosts: [note('n1', 'r', { agent_id: 'coder', content: 'Pages are 20, by name.' })],
      toolCalls: [
        toolCall('s1', 'r', 'spawn_agent', 'running'),
        toolCall('m1', 'r', 'recall', 'succeeded', '{"query":"pages"}', { agent_id: 'coder' }),
      ],
    }),
  )
  const id = 'shared:r:agent:coder'
  render(
    <ReactFlowProvider>
      <NodeActions.Provider value={{ light, openMemory }}>
        <SharedNode
          {...({ id, data: g.nodes.find(n => n.id === id)!.data, selected: false } as unknown as NodeProps<
            Node<SharedData & Record<string, unknown>>
          >)}
        />
      </NodeActions.Provider>
    </ReactFlowProvider>,
  )
  const block = screen.getByRole('region', { name: 'Coder: shared, noted, remembered' })
  expect(
    within(block).getByRole('button', { name: /Pages are 20, by name\.” - open it on the Notes tab$/ }),
  ).toHaveAttribute('title', expect.stringMatching(/^Coder · .* · to the notebook\nPages are 20, by name\.$/))
  await userEvent.click(within(block).getByRole('button', { name: 'Show Coder’s line' }))
  expect(light).toHaveBeenCalledWith(id)
  await userEvent.click(within(block).getByRole('button', { name: 'Memory: 1 lookup - open the Memory page' }))
  expect(openMemory).toHaveBeenCalledOnce()
  expect(within(block).queryByRole('button', { name: /fold|close/i })).not.toBeInTheDocument()
})

test('an old chat’s write to the shared folder is a plain tool call: no card, no file row, nothing asked of the server', () => {
  const get = vi.spyOn(api, 'get')
  try {
    const wrote = toolCall('w1', 'r', 'write_shared', 'succeeded', '{"path":"web-app/spec.md"}', {
      agent_id: 'coder',
      result: 'written: .koloni/shared/web-app/spec.md',
    })
    const state = turn({
      messages: [userMessage('r', 'build the items page'), assistantMessage('m', 'r', 'On it.')],
      toolCalls: [toolCall('s1', 'r', 'spawn_agent', 'running'), wrote],
    })
    expect(deriveGraph(state).nodes.some(n => n.kind === 'shared')).toBe(false)
    // In the chat: a plain row of its tool, by its name.
    const { container } = render(
      <MessageList
        state={state}
        onRemoveQueued={() => {}}
        onOpenChange={() => {}}
        onDecide={vi.fn()}
        onDecideCommand={vi.fn()}
      />,
    )
    expect(container.textContent).toContain('write_shared')
    expect(get).not.toHaveBeenCalled()
  } finally {
    get.mockRestore()
  }
})
