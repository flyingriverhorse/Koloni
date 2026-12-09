import { act, render, waitFor } from '@testing-library/react'
import { expect, vi } from 'vitest'
import type { Agent, ChatTeam, ChatTeamState, Message } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import {
  agent,
  assistantMessage,
  conversation,
  convState,
  fileChange,
  note,
  run,
  toolCall,
  userMessage,
} from '../test-fixtures'
import { CanvasView } from './CanvasView'
import { deriveGraph } from './deriveGraph'
import { foldGraph, writeFolds } from './foldGraph'
import { layoutGraph, NODE_H, NODE_W } from './layout'

// The owner's pictures of 9 Dec as records: the turns whose lines ran behind cards, or whose Checks was joined to nothing.

type Row = NonNullable<Message['checked']>[number]
const line = (state: Row['state'], text: string, more: Partial<Row> = {}): Row => ({
  kind: 'tests',
  state,
  text,
  command: null,
  started_at: null,
  counts: null,
  ...more,
})
const checked = (rows: Row[], passes: NonNullable<Message['passes']> = []): Message => ({
  ...assistantMessage('k', 'r', 'x'),
  role: 'checked',
  agent_id: null,
  checked: rows,
  passes,
})
const TESTS = line('passed', 'Tests passed: pytest - 2 passed', {
  command: 'pytest',
  counts: { passed: 2, failed: 0, skipped: 0, unit: 'tests' },
})
const proof = (id: string, seq: number) =>
  toolCall(id, 'r', 'run_command', 'succeeded', '{"command":"pytest"}', { seq, provider_call_id: `koloni_proof_${id}` })
const sub = (
  id: string,
  role: string,
  parent = 'r',
  status: Agent['status'] = 'completed',
  over: Partial<Agent> = {},
) =>
  agent('r', status, {
    id,
    role_name: role,
    name: role,
    parent_agent_id: parent,
    depth: parent === 'r' ? 1 : 2,
    ...over,
  })
const step = (id: string, name: string, state: 'done' | 'now' | 'next', group = false, round = 0) => ({
  id,
  name,
  state,
  round,
  own_check: false,
  left_out: [],
  group,
})
const team = (
  team_id: string,
  name: string,
  agents: string[],
  passes: ChatTeamState['passes'],
  steps: ChatTeamState['steps'],
  status: ChatTeamState['status'] = 'running',
): ChatTeam => ({
  team_id,
  recipe_id: null,
  no_recipe: false,
  picked_by: 'user',
  why: null,
  state: { run_id: 'r', team: name, recipe: 'Recipe', status, why: null, steps, agents, ended_ready: false, passes },
})
const po = { provider_name: null, model_id: 'haiku', heard: true, proposed: 0, dropped: [], dropped_more: 0 }
const over = (more: Partial<ConvState['runs'][number]> = {}) => [run('r', 'completed', { po, ...more } as never)]

/**
 * A plain turn: the Orchestrator alone (picture 2), or with a Docs writer it opened that changed a file and noted something
 * (pictures 3, 4) - `both`: the Orchestrator changed one too.
 */
export const plain = (writer = false, both = false) =>
  convState({
    runs: over(),
    agents: [agent('r', 'completed'), ...(writer ? [sub('dw', 'Docs writer')] : [])],
    toolCalls: [proof('p', 1)],
    fileChanges: [
      fileChange('f', 'r', { agent_id: writer ? 'dw' : 'r' }),
      ...(both ? [fileChange('g', 'r', { path: 'src/b.py' })] : []),
    ],
    boardPosts: writer ? [note('n1', 'r', { agent_id: 'dw', content: 'Added the delivery times' })] : [],
    messages: [userMessage('r', 'a slow counter'), checked([TESTS, line('note', 'No review: a small change')])],
  })

/** A plain turn with a Coder, then KOLONİ's two looks and one fix round (picture 5). */
export function fixRound() {
  const opened = (id: string, role: string, name: string, seq: number, kolonis: boolean) => {
    const call = toolCall(`s${id}`, 'r', 'spawn_agent', 'succeeded', '{}', {
      seq,
      provider_call_id: kolonis ? `koloni_proof_review_${id}` : `call_${id}`,
    })
    const said = kolonis ? { report: 'Verdict: MERGE', findings: [] } : {}
    return { agent: sub(id, role, 'r', 'completed', { name, tool_call_id: call.id, ...said }), call }
  }
  const ones = [
    opened('c1', 'Coder', 'Coder', 1, false),
    opened('rv1', 'Reviewer', 'Reviewer', 3, true),
    opened('sr1', 'Security reviewer', 'Security reviewer', 4, true),
    opened('f1', 'Coder', 'Coder 2', 5, false),
    opened('rv2', 'Reviewer', 'Reviewer 2', 7, true),
    opened('sr2', 'Security reviewer', 'Security reviewer 2', 8, true),
  ]
  const pass = (n: number, looks: string[], fixers: string[]) => ({
    n,
    kind: 'check' as const,
    tests: 'passed' as const,
    looks: looks.map((agent_id, i) => ({ agent_id, role: i ? 'Security reviewer' : 'Reviewer', verdict: 'MERGE' })),
    why: fixers.length ? '1 blocking finding' : null,
    sent: fixers.length ? ('fix' as const) : null,
    fixers,
    diagnosis: null,
    tier: null,
  })
  return convState({
    runs: over(),
    agents: [agent('r', 'completed'), ...ones.map(one => one.agent)],
    toolCalls: [...ones.map(one => one.call), proof('p1', 2), proof('p2', 6)],
    fileChanges: [
      fileChange('fc', 'r', { agent_id: 'c1', path: 'report.py' }),
      fileChange('ff', 'r', { agent_id: 'f1', path: 'report.py' }),
    ],
    // (Its notebook card right of the Coder: the box's arrow went under it.)
    boardPosts: [note('n1', 'r', { agent_id: 'c1', content: 'Customer report in report.py' })],
    messages: [
      userMessage('r', 'a customers report'),
      checked(
        [TESTS, line('note', 'Sent back to fix: 1 of 2 rounds (1 blocking finding)', { kind: 'rounds' })],
        [pass(1, ['rv1', 'sr1'], ['f1']), pass(2, ['rv2', 'sr2'], [])],
      ),
    ],
  })
}

/** Evolve, two rounds of two Coders, KOLONİ's Checks at its end (picture 6). */
export function evolved() {
  const web = team(
    'web',
    'Web app',
    ['c1', 'c2', 'c3', 'c4'],
    [
      { part: 'build', agents: ['c1', 'c2'] },
      { part: 'build', agents: ['c3', 'c4'] },
    ],
    [step('build', 'Try it', 'done', false, 2), step('end', 'You', 'next')],
    'ready',
  )
  return convState({
    conversation: { ...conversation, teams_mode: 'manual', teams: [web] },
    runs: over({ teams: [web] }),
    agents: [
      agent('r', 'completed'),
      sub('c1', 'Coder'),
      sub('c2', 'Coder 2'),
      sub('c3', 'Coder 3'),
      sub('c4', 'Coder 4'),
    ],
    toolCalls: [proof('p', 1)],
    messages: [userMessage('r', 'evolve it'), checked([TESTS])],
  })
}

/** A recipe's turn at work (picture 1): a second round of tests, the Debugger, then two reviews at once. */
export function quality() {
  const qa = team(
    'qa',
    'Quality',
    ['ql', 't1', 't2', 'dbg', 'rv', 'sr'],
    [
      { part: 'test', agents: ['t1'] },
      { part: 'test', agents: ['t2'] },
      { part: 'debug', agents: ['dbg'] },
      { part: 'reviews', agents: ['rv', 'sr'] },
    ],
    [
      step('test', 'Run the tests', 'done', false, 2),
      step('debug', 'Find and fix the cause', 'done'),
      step('reviews', 'All at once', 'now', true),
      step('end', 'Report', 'next'),
    ],
  )
  return convState({
    conversation: { ...conversation, teams_mode: 'manual', teams: [qa] },
    runs: [run('r', 'running', { teams: [qa] } as never)],
    agents: [
      agent('r', 'running'),
      sub('ql', 'Quality lead', 'r', 'waiting'),
      sub('t1', 'Tester', 'ql'),
      sub('t2', 'Tester 2', 'ql'),
      sub('dbg', 'Debugger', 'ql'),
      sub('rv', 'Reviewer', 'ql', 'running'),
      sub('sr', 'Security reviewer', 'ql', 'running'),
    ],
    // (The team's card at its frame's top right, and Everyone's beside the Orchestrator.)
    boardPosts: [
      note('n1', 'r', { agent_id: 'rv', team_id: 'qa', team: 'Quality', content: 'For later review' }),
      note('n2', 'r', { agent_id: 'r', everyone: true, content: 'KOLONİ auto-closed it' }),
    ],
    messages: [userMessage('r', 'make it pass')],
  })
}

/** Picture 1's recipe finished and checked: its two reviews at once the last step, into Checks. */
export function qualityDone() {
  const state = quality()
  const qa = structuredClone(state.conversation.teams[0])
  qa.state.status = 'ready'
  qa.state.steps = qa.state.steps.map(one => ({ ...one, state: one.state === 'next' ? 'next' : 'done' }))
  return {
    ...state,
    conversation: { ...state.conversation, teams: [qa] },
    runs: over({ teams: [qa] }),
    agents: state.agents.map(one => ({ ...one, status: 'completed' as const })),
    toolCalls: [proof('p', 1)],
    messages: [...state.messages, checked([TESTS])],
  }
}

/** Evolve with `n` candidates in its last round (Evolve's default three: the third under the first two), two to a row. */
export function candidates(n = 3) {
  const state = evolved()
  const web = structuredClone(state.conversation.teams[0])
  const more = Array.from({ length: n - 2 }, (_, i) => `c${i + 5}`)
  web.state.agents.push(...more)
  web.state.passes[1].agents.push(...more)
  return {
    ...state,
    conversation: { ...state.conversation, teams: [web] },
    runs: over({ teams: [web] }),
    agents: [...state.agents, ...more.map((id, i) => sub(id, `Coder ${i + 5}`))],
  }
}
export const threeCandidates = () => candidates(3)

/** Two teams' frames in one turn (the review's): Web app's Evolve, then API's two Coders at once, both into one Checks. */
export function twoFrames() {
  const state = evolved()
  const web = state.conversation.teams[0]
  const api = structuredClone(web)
  api.team_id = 'api'
  api.state.team = 'API'
  api.state.agents = ['a1', 'a2']
  api.state.passes = [{ part: 'build', agents: ['a1', 'a2'] }]
  api.state.steps = [{ ...web.state.steps[0], round: 0, group: true }, web.state.steps[1]]
  return {
    ...state,
    conversation: { ...state.conversation, teams: [web, api] },
    runs: over({ teams: [web, api] }),
    agents: [...state.agents, sub('a1', 'Coder A'), sub('a2', 'Coder B')],
  }
}

/** A plain turn of `n` writers the Orchestrator opened one under the other, each with a change (`failed`: the second failed). */
export function column(n = 4, failed = false) {
  const ids = Array.from({ length: n }, (_, i) => `w${i}`)
  return convState({
    runs: over(),
    agents: [
      agent('r', 'completed'),
      ...ids.map((id, i) => sub(id, `Writer ${i + 1}`, 'r', failed && i === 1 ? 'failed' : 'completed')),
    ],
    toolCalls: [proof('p', 1)],
    fileChanges: ids.map((id, i) => fileChange(`f${i}`, 'r', { agent_id: id, path: `src/${i}.py` })),
    boardPosts: ids.slice(0, 2).map((id, i) => note(`n${i}`, 'r', { agent_id: id, content: `note ${i}` })),
    messages: [userMessage('r', 'write them'), checked([TESTS])],
  })
}

/** A plain turn whose Docs writer opened a helper, and the helper changed the file. */
export function helper() {
  const state = plain(true)
  return {
    ...state,
    agents: [...state.agents, sub('dw2', 'Helper', 'dw')],
    fileChanges: [fileChange('f', 'r', { agent_id: 'dw2' })],
  }
}

type Box = { id: string; kind: string; x: number; y: number; width: number; height: number; parent?: string }
export type Drawn = { nodes: Box[]; edges: { id: string; source: string; target: string; d: string; cls: string }[] }

/**
 * A turn as the real canvas draws it, in jsdom: every node as big as the layout makes it - its dots in the middle of its
 * sides, a frame's door and line out and Ready's door where canvas.css puts them - and every line's path as React Flow (or
 * edges.tsx) draws it between them. (Call `cleanup`, `vi.unstubAllGlobals` and `vi.restoreAllMocks` after.)
 */
export async function drawScene(state: ConvState, folds: Record<string, boolean> = {}): Promise<Drawn> {
  writeFolds(state.conversation.id, folds)
  const g = foldGraph(deriveGraph(state), folds)
  const { sizes } = layoutGraph(g.nodes, g.edges)
  const sizeOf = (id: string) => sizes[id] ?? { width: NODE_W, height: NODE_H }
  const watchers: { element: Element; told: ResizeObserverCallback }[] = []
  vi.stubGlobal(
    'ResizeObserver',
    class {
      told: ResizeObserverCallback
      constructor(told: ResizeObserverCallback) {
        this.told = told
      }
      observe(element: Element) {
        watchers.push({ element, told: this.told })
      }
      unobserve() {}
      disconnect() {}
    },
  )
  vi.stubGlobal(
    'DOMMatrixReadOnly',
    class {
      m22 = 1
    },
  )
  const original = Element.prototype.getBoundingClientRect
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(function (this: Element) {
    const node = this.closest('.react-flow__node')
    if (!node || !this.classList.contains('react-flow__handle')) return original.call(this)
    const [x, y] = dotOf(this, sizeOf(node.getAttribute('data-id') ?? ''))
    return { left: x, top: y, x, y, width: 0, height: 0, right: x, bottom: y, toJSON() {} } as DOMRect
  })
  render(<CanvasView state={state} onSelect={() => {}} selectedId={null} />)
  await waitFor(() => expect(document.querySelectorAll('.react-flow__node').length).toBeGreaterThan(1))
  for (const { element, told } of watchers) {
    const node = element.matches('.react-flow__node')
    const { width, height } = node ? sizeOf(element.getAttribute('data-id') ?? '') : { width: 1600, height: 1000 }
    for (const [name, value] of [
      ['clientWidth', width],
      ['offsetWidth', width],
      ['clientHeight', height],
      ['offsetHeight', height],
    ] as const)
      Object.defineProperty(element, name, { configurable: true, get: () => value })
    act(() => told(node ? [{ target: element } as ResizeObserverEntry] : [], {} as ResizeObserver))
  }
  await waitFor(() => expect(document.querySelectorAll('.react-flow__edge path').length).toBeGreaterThan(0))
  const ends = new Map(g.edges.map(e => [e.id, e]))
  const nodes = Array.from(document.querySelectorAll<HTMLElement>('.react-flow__node')).map(el => {
    const [, x, y] = /translate\((-?[\d.]+)px, ?(-?[\d.]+)px\)/.exec(el.style.transform) ?? ['', '0', '0']
    const id = el.getAttribute('data-id') ?? ''
    const kind =
      Array.from(el.classList)
        .find(c => c.startsWith('react-flow__node-'))
        ?.slice(17) ?? ''
    return { id, kind, x: Number(x), y: Number(y), ...sizeOf(id), parent: g.nodes.find(n => n.id === id)?.parent }
  })
  const edges = Array.from(document.querySelectorAll('.react-flow__edge')).map(el => {
    const id = el.getAttribute('data-id') ?? ''
    return {
      id,
      source: ends.get(id)?.source ?? '',
      target: ends.get(id)?.target ?? '',
      d: el.querySelector('.react-flow__edge-path')?.getAttribute('d') ?? '',
      cls: el.getAttribute('class') ?? '',
    }
  })
  return { nodes, edges }
}

/** Where a dot of a node is: the middle of its side - or where canvas.css moves it. */
function dotOf(dot: Element, { width, height }: { width: number; height: number }): [number, number] {
  if (dot.classList.contains('team-door')) return [0, 38]
  if (dot.classList.contains('team-out')) return [width, height - 18]
  if (dot.classList.contains('ready-door')) return [0, 24]
  const side = dot.getAttribute('data-handlepos')
  if (side === 'left') return [0, height / 2]
  if (side === 'right') return [width, height / 2]
  return [width / 2, side === 'top' ? 0 : height]
}

/** Points along a path of M, L, Q and C (as React Flow and edges.tsx write them), a few pixels apart. */
export function along(d: string): [number, number][] {
  const parts = [...d.matchAll(/([MLQC])([^MLQC]*)/g)].map(m => ({
    op: m[1],
    n: [...m[2].matchAll(/-?[\d.]+(?:e-?\d+)?/g)].map(Number),
  }))
  const points: [number, number][] = []
  let at: [number, number] = [0, 0]
  for (const { op, n } of parts) {
    const ps: [number, number][] = []
    for (let i = 0; i < n.length; i += 2) ps.push([n[i], n[i + 1]])
    if (op === 'M') at = ps[0]
    else {
      const curve = [at, ...ps]
      const pointAt = (t: number): [number, number] => {
        let row = curve
        while (row.length > 1)
          row = row.slice(1).map((p, i) => [row[i][0] + (p[0] - row[i][0]) * t, row[i][1] + (p[1] - row[i][1]) * t])
        return row[0]
      }
      for (let k = 1; k <= 20; k++) points.push(pointAt(k / 20))
      at = ps[ps.length - 1]
    }
    points.push(at)
  }
  return points
}

/** The lines drawn behind a card - another, or one of its own ends past where it meets it: each line, and the card. */
export function underCards({ nodes, edges }: Drawn): string[] {
  const cards = nodes.filter(n => n.kind !== 'team' && !n.parent)
  return edges.flatMap(e =>
    cards
      .filter(c =>
        along(e.d).some(([x, y]) => x > c.x + 2 && x < c.x + c.width - 2 && y > c.y + 2 && y < c.y + c.height - 2),
      )
      .map(c => `${e.id} under ${c.id}`),
  )
}
