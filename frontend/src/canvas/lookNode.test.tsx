import { cleanup, fireEvent, render } from '@testing-library/react'
import { type Node, type NodeProps, ReactFlowProvider } from '@xyflow/react'
import { afterEach, describe, expect, test, vi } from 'vitest'
import type { Agent, ChatTeamState } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { agent, toolCall } from '../test-fixtures'
import type { ChecksData } from './checksNode'
import { deriveGraph, type TeamData } from './deriveGraph'
import { type LookData, lookData } from './lookNode'
import { LookNode } from './nodes'
import { drawScene, evolved, underCards, withChecks } from './scenes.fixtures'
import { timeline } from './timeline'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

type Look = NonNullable<ChatTeamState['look_rounds']>[number]

const FRAME = 'team:r:web'
const look = (over: Partial<Look> & { agent: string }): Look => ({
  round: 'build 1',
  name: '',
  by: [],
  verdict: 'MERGE',
  why: null,
  seen: '',
  ...over,
})

/** A look's agent: a Reviewer KOLONİ's own call opened on the candidate's answer (`koloni_proof_review_`). */
function reviewer(id: string, candidate: string, name = 'Reviewer', status: Agent['status'] = 'completed') {
  const call = toolCall(`k-${id}`, 'r', 'spawn_agent', 'succeeded', '{}', {
    agent_id: candidate,
    provider_call_id: `koloni_proof_review_${id}`,
  })
  const opened = agent('r', status, {
    id,
    role_name: name,
    name,
    parent_agent_id: candidate,
    tool_call_id: call.id,
    depth: 2,
  })
  return { call, opened }
}

/** The Evolve scene (two rounds of two Coders: c1 c2, then c3 c4), with the row's record and the looks' agents - the
 * Orchestrator's main check after it. */
function scene(
  record: Pick<ChatTeamState, 'look_rounds' | 'judge_rounds'> = {},
  ...looks: ReturnType<typeof reviewer>[]
) {
  const state = withChecks(evolved())
  const web = structuredClone(state.conversation.teams[0])
  Object.assign(web.state!, record)
  return {
    ...state,
    conversation: { ...state.conversation, teams: [web] },
    runs: state.runs.map(run => ({ ...run, teams: [web] })),
    agents: [...state.agents, ...looks.map(one => one.opened)],
    toolCalls: [...state.toolCalls, ...looks.map(one => one.call)],
  } as ConvState
}

/** Round 2: Coder 3 held, then Coder 4 looked at and MERGE; the Judge read them too. */
const HELD = [
  look({ agent: 'c3', name: 'Coder 3', by: ['rv1'], verdict: 'HOLD' }),
  look({ agent: 'c4', name: 'Coder 4', by: ['rv2', 'sr2'] }),
]
const JUDGED = {
  read: ['c3', 'c4'],
  kept: null,
  names: { c3: 'Coder 3', c4: 'Coder 4' },
  asked: true,
  model: 'Local · fake-qwen',
  readings: [{ c3: 40, c4: 90 }],
  line: null,
}
const LOOKERS = [reviewer('rv1', 'c3'), reviewer('rv2', 'c4', 'Reviewer 2'), reviewer('sr2', 'c4', 'Security reviewer')]

const ids = (graph: ReturnType<typeof deriveGraph>) => graph.nodes.map(n => n.id)

describe('the look before a pick on the canvas', () => {
  test('no record (a row from before): no look node - its agents as they were drawn', () => {
    const graph = deriveGraph(scene({}, ...LOOKERS))
    expect(graph.nodes.filter(n => n.kind === 'look')).toEqual([])
    expect(ids(graph)).toContain('agent:rv1')
  })

  test('a node under each candidate looked at, a line from it - its agents in it, not cards of their own', () => {
    const graph = deriveGraph(scene({ look_rounds: HELD }, ...LOOKERS))
    const [held, merged] = ['c3', 'c4'].map(one => graph.nodes.find(n => n.id === `look:${FRAME}:${one}`)!)
    expect(held).toMatchObject({ kind: 'look', team: FRAME, runId: 'r' })
    expect(held.data).toEqual({ name: 'Coder 3', by: [{ id: 'rv1', name: 'Reviewer' }], said: 'HOLD', seen: null })
    expect((merged.data as LookData).by.map(one => one.name)).toEqual(['Reviewer 2', 'Security reviewer'])
    expect(graph.edges.filter(e => e.target === held.id).map(e => e.source)).toEqual(['agent:c3'])
    // The look's agents: no cards, no lines; nor in KOLONİ's Checks box.
    const box = graph.nodes.find(n => n.id === 'checks:r')!.data as ChecksData
    for (const one of ['rv1', 'rv2', 'sr2']) {
      expect(ids(graph)).not.toContain(`agent:${one}`)
      expect(graph.edges.filter(e => e.source === `agent:${one}` || e.target === `agent:${one}`)).toEqual([])
      expect(box.loop?.agents ?? []).not.toContain(one)
    }
    // Right under its candidate in the column.
    const { columns } = graph.nodes.find(n => n.id === FRAME)!.data as TeamData
    const column = columns.find(one => one.ids.includes('agent:c3'))!.ids
    expect(column.indexOf(held.id)).toBe(column.indexOf('agent:c3') + 1)
    expect(column.indexOf(merged.id)).toBe(column.indexOf('agent:c4') + 1)
  })

  test('with the Judge in the same round: each its own node and id, the Judge under the candidates', () => {
    const graph = deriveGraph(scene({ look_rounds: HELD, judge_rounds: [JUDGED] }, ...LOOKERS))
    const judge = `judge:${FRAME}:c3`
    expect(ids(graph)).toContain(judge)
    expect(new Set(ids(graph)).size).toBe(ids(graph).length)
    const { columns } = graph.nodes.find(n => n.id === FRAME)!.data as TeamData
    const column = columns.find(one => one.ids.includes('agent:c3'))!.ids
    expect(column.slice(column.indexOf('agent:c3'))).toEqual([
      'agent:c3',
      `look:${FRAME}:c3`,
      'agent:c4',
      `look:${FRAME}:c4`,
      judge,
    ])
  })

  test('a look of the first round folds with it; KOLONİ’s words where it was not had, or saw part', () => {
    const records = [
      look({ agent: 'c1', round: 'build 0', name: 'Coder', verdict: null, why: 'the look failed' }),
      look({
        agent: 'c2',
        round: 'build 0',
        name: 'Coder 2',
        seen: ' in the part it saw (0 of 9 characters; not shown: a.py)',
      }),
    ]
    const graph = deriveGraph(scene({ look_rounds: records }))
    const failed = graph.nodes.find(n => n.id === `look:${FRAME}:c1`)!
    expect(failed.round).toBe(graph.nodes.find(n => n.id === 'agent:c1')!.round)
    expect(failed.round).toBeTruthy()
    expect((failed.data as LookData).said).toBe('not looked at: the look failed')
    const cut = graph.nodes.find(n => n.id === `look:${FRAME}:c2`)!.data as LookData
    expect(cut).toMatchObject({
      said: 'MERGE in the part it saw',
      seen: 'MERGE in the part it saw (0 of 9 characters; not shown: a.py)',
    })
  })

  test('its candidate not drawn: no node, and its agents stay drawn - a Reviewer at work is never nowhere', () => {
    const graph = deriveGraph(
      scene({ look_rounds: [look({ agent: 'gone', name: 'Coder 9', by: ['rv1'] })] }, LOOKERS[0]),
    )
    expect(graph.nodes.filter(n => n.kind === 'look')).toEqual([])
    expect(ids(graph)).toContain('agent:rv1')
  })

  test('while it looks: its agent known by KOLONİ’s own call, before the record names it', () => {
    const at = reviewer('rv1', 'c3', 'Reviewer', 'running')
    const state = scene({ look_rounds: [look({ agent: 'c3', verdict: null, why: 'the look did not end' })] }, at)
    const graph = deriveGraph(state)
    const node = graph.nodes.find(n => n.id === `look:${FRAME}:c3`)!
    expect(node.data).toMatchObject({ said: 'looking…', by: [{ id: 'rv1', name: 'Reviewer' }] })
    expect(graph.edges.find(e => e.target === node.id)?.active).toBe(true)
    expect(ids(graph)).not.toContain('agent:rv1')
    // Before the turn's Checked section: KOLONİ's Checks box holds its own looks alone - and a turn whose only call of
    // KOLONİ's is the look's has no Checks node at all.
    const live = { ...state, messages: state.messages.filter(m => m.role !== 'checked') }
    const box = deriveGraph(live).nodes.find(n => n.id === 'checks:r')!.data as ChecksData
    expect(box.loop?.agents ?? []).not.toContain('rv1')
    const lookOnly = {
      ...live,
      toolCalls: live.toolCalls.filter(c => c.provider_call_id.startsWith('koloni_proof_review_')),
    }
    expect(ids(deriveGraph(lookOnly))).not.toContain('checks:r')
  })
})

test('the look’s card shows a hostile name as text, cut - and its looker opens its window', () => {
  const hostile = '<img src=x onerror="alert(1)"><b>Coder</b>'.repeat(4)
  const by = [agent('r', 'completed', { id: 'rv', name: '<script>x</script>' })]
  const data = lookData(look({ agent: 'c1', name: hostile, verdict: 'HOLD' }), by, false)
  const open = vi.spyOn(useApp.getState(), 'openAgentWindow').mockImplementation(() => {})
  render(
    <ReactFlowProvider>
      <LookNode {...({ id: 'look:x', data, selected: false } as unknown as NodeProps<Node<LookData>>)} />
    </ReactFlowProvider>,
  )
  expect(document.querySelector('img, b, script')).toBeNull()
  const line = document.querySelector('.node-line')!.textContent!
  expect(line.startsWith('<img src=x')).toBe(true)
  expect(line.endsWith('… - HOLD')).toBe(true)
  expect(line.length).toBeLessThan(hostile.length)
  expect(document.querySelector('.node-title')!.textContent).toBe('Review before the pick')
  fireEvent.click(document.querySelector('button.link-btn')!)
  expect(open).toHaveBeenCalledWith('rv')
})

test('drawn: the look nodes under their candidates and the Judge under them - no card over another, no line behind one', async () => {
  const drawn = await drawScene(scene({ look_rounds: HELD, judge_rounds: [JUDGED] }, ...LOOKERS))
  const cards = drawn.nodes.filter(n => ['look', 'judge', 'agent'].includes(n.kind) && !n.parent)
  const over = cards.flatMap(a =>
    cards
      .filter(
        b => a.id < b.id && a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height,
      )
      .map(b => `${a.id} over ${b.id}`),
  )
  expect(drawn.nodes.filter(n => n.kind === 'look').length).toBe(2)
  expect(over).toEqual([])
  expect(underCards(drawn)).toEqual([])
})

test('the timeline strip: a look’s reviewers under their candidate, named the look’s - a row from before as it was', () => {
  const lanes = (state: ConvState) => timeline(state, 'r', Date.parse('2026-10-05T11:00:00Z'))!.lanes
  const looked = lanes(scene({ look_rounds: HELD }, ...LOOKERS))
  const of = (id: string) => looked.find(l => l.id === id)!
  expect(of('rv1')).toMatchObject({ name: 'Reviewer · review before the pick', parent: 'c3' })
  expect(of('sr2')).toMatchObject({ name: 'Security reviewer · review before the pick', parent: 'c4' })
  expect(of('c3').name).toBe('Coder 3')
  expect(lanes(scene({}, ...LOOKERS)).find(l => l.id === 'rv1')!.name).toBe('Reviewer')
})
