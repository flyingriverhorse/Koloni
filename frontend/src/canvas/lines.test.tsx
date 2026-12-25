import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import type { Attachment, ChannelMessage } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { agent, convState, note, run, userMessage } from '../test-fixtures'
import { along, type Drawn, drawScene, underCards } from './scenes.fixtures'

const at = '2026-10-05T10:00:00Z'

beforeEach(() => localStorage.clear())
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

/** `n` sub-agents s0, s1… of one answer; `woken`: the answers their reports woke, by who reported - and what those opened. */
function scene(n: number, woken: Record<string, string[]> = {}, opened: Record<string, number> = {}): ConvState {
  const wokenIds = Object.keys(woken)
  const sub = (run_id: string, id: string) =>
    agent(run_id, 'completed', { id, parent_agent_id: run_id, role_name: 'Coder', depth: 1 })
  return convState({
    runs: [
      run('r', 'completed'),
      ...wokenIds.map(id => run(id, 'completed', { woken: true, by_user: false, woken_by: 'r' })),
    ],
    messages: [
      userMessage('r', 'go'),
      ...wokenIds.flatMap(id =>
        woken[id].map(by => ({
          ...userMessage(id, 'done'),
          id: `report-${id}-${by}`,
          role: 'agent' as const,
          agent_id: id,
          from_agent_id: by,
        })),
      ),
    ],
    agents: [
      agent('r', 'completed'),
      ...Array.from({ length: n }, (_, i) => sub('r', `s${i}`)),
      ...wokenIds.flatMap(id => [
        agent(id, 'completed'),
        ...Array.from({ length: opened[id] ?? 0 }, (_, i) => sub(id, `${id}-${i}`)),
      ]),
    ],
  })
}

const discussion = (members: string[]): ConvState['discussions'][number] => ({
  id: 'd',
  run_id: 'r',
  agent_id: 'r',
  tool_call_id: 'x',
  topic: 'Keep hi?',
  status: 'ended',
  outcome: 'agreed',
  round: 1,
  max_rounds: 3,
  created_at: at,
  ended_at: at,
  members: members.map(agent_id => ({ agent_id, status: 'in' as const, opened_here: false })),
})

const said = (from: string, to: string, kind = 'message') =>
  ({
    id: `${kind}-${from}-${to}`,
    run_id: 'r',
    from_agent_id: from,
    to_agent_id: to,
    kind,
    content: kind === 'findings' ? '- x | kind: ui | role: Coder' : 'ok?',
    created_at: at,
  }) as ChannelMessage

const waiting = (conv: ConvState, id: string, holder: string): ConvState => ({
  ...conv,
  agents: conv.agents.map(one =>
    one.id === id ? { ...one, status: 'blocked' as const, waiting_for: { path: 'a.py', agent_id: holder } } : one,
  ) as ConvState['agents'],
})

const file = (id: string, given_to: string[]): Attachment => ({
  id,
  conversation_id: 'c',
  message_id: 'u-r',
  frame_of: null,
  name: `${id}.ts`,
  kind: 'text',
  mime: 'text/plain',
  size: 10,
  summary: '1 line',
  given_to,
  shown_to: {},
  keep_in_project: false,
  created_at: at,
})

/** Whether each line is drawn: itself, or as the one to or from the frame of those opened together with its end. */
function expectDrawn({ edges }: Drawn, ids: string[]) {
  for (const id of ids) {
    const [from, to] = id.split('>')
    const joined = edges.some(
      e => e.id === `${from}>rows:${from}` || (e.id.startsWith('rows:') && e.id.endsWith(`>${to}`)),
    )
    if (!joined) expect(edges.map(e => e.id)).toContain(id)
  }
}

/** Each: the lines that must be among those drawn, and the scene. */
const CASES: Record<string, [string[], () => ConvState]> = {
  'ten agents, two with an answer they woke under them': [
    ['agent:s1>agent:w1', 'agent:s7>agent:w2'],
    () => scene(10, { w1: ['s1'], w2: ['s7'] }),
  ],
  'a discussion of five': [
    [0, 1, 2, 3, 4].map(i => `agent:s${i}>discussion:d`),
    () => ({ ...scene(5), discussions: [discussion(['s0', 's1', 's2', 's3', 's4'])] }),
  ],
  'an answer six agents woke': [
    [0, 1, 2, 3, 4, 5].map(i => `agent:s${i}>agent:w`),
    () => scene(6, { w: ['s0', 's1', 's2', 's3', 's4', 's5'] }),
  ],
  'an answer six agents woke, the last first': [
    [0, 5].map(i => `agent:s${i}>agent:w`),
    () => scene(6, { w: ['s5', 's4', 's3', 's2', 's1', 's0'] }),
  ],
  'an answer woken by an agent of another woken answer too': [
    ['agent:w1-1>agent:w2', 'agent:s4>agent:w2'],
    () => scene(5, { w1: ['s0'], w2: ['s4', 'w1-1'] }, { w1: 3, w2: 2 }),
  ],
  'talk, findings and a wait between the rows': [
    ['talk:agent:s5>agent:s0', 'findings:findings-s1-s4', 'waits:agent:s3>agent:s0'],
    () => ({
      ...waiting(scene(6, { w: ['s0'] }), 's3', 's0'),
      channelMessages: [said('s5', 's0'), said('s1', 's4', 'findings')],
    }),
  ],
  'notes of agents that talk, wait and woke the next answer together': [
    ['talk:agent:s1>agent:s0', 'waits:agent:s3>agent:s0', 'agent:s0>agent:w', 'agent:s2>agent:w', 'agent:w>agent:w-1'],
    () => ({
      ...waiting(scene(4, { w: ['s0', 's1', 's2'] }, { w: 2 }), 's3', 's0'),
      channelMessages: [said('s1', 's0')],
      boardPosts: ['s0', 's2', 'w'].map((id, n) => note(`n${n}`, id === 'w' ? 'w' : 'r', { agent_id: id })),
    }),
  ],
  'notes and outputs, some a tall pile, of agents that talk, wait, found something and led to more': [
    ['talk:agent:s1>agent:s0', 'findings:findings-s1-s4', 'waits:agent:s3>agent:s0', 'agent:s0>agent:w'],
    () => {
      const conv = waiting(scene(6, { w: ['s0'], x: ['s1', 's2'] }, { w: 2, x: 2 }), 's3', 's0')
      // (An agent's pile: two notes, more of them, and its use of the memory.)
      const pile = ['s0', 's4', 'w-0'].flatMap(id => [1, 2, 3].map(n => ({ id, n })))
      const runOf = (id: string) => id.split('-')[0].replace(/^s\d$/, 'r')
      return {
        ...conv,
        agents: conv.agents.map(one => ({ ...one, facts_given: ['f1'] })),
        channelMessages: [said('s1', 's0'), said('s2', 's4'), said('s1', 's4', 'findings')],
        boardPosts: [...pile, ...['s1', 'r', 'w', 'x'].map(id => ({ id, n: 1 }))].map(({ id, n }, i) =>
          note(`n${i}-${n}`, runOf(id), { agent_id: id }),
        ),
      }
    },
  ],
  'your words with files sent into answers one, two and three agents woke': [
    ['request:w>agent:w', 'agent:s0>agent:w', 'agent:w-1>agent:x', 'agent:x-1>agent:y', 'request:y>agent:y'],
    () => {
      const conv = scene(2, { w: ['s0'], x: ['w-0', 'w-1'], y: ['x-0', 'x-1', 'x-2'] }, { w: 2, x: 3 })
      const into = ['w', 'x', 'y']
      return {
        ...conv,
        messages: [...conv.messages, ...into.map(id => userMessage(id, 'and this'))],
        attachments: into.flatMap(id =>
          [`${id}1`, `${id}2`].map(one => ({ ...file(one, [id, `${id}-0`]), message_id: `u-${id}` })),
        ),
      }
    },
  ],
  'findings past an agent beside': [
    ['findings:findings-s0-s2'],
    () => ({ ...scene(5), channelMessages: [said('s0', 's2', 'findings')] }),
  ],
  'a file handed to an agent of the second row': [
    ['handed:attachment:f>agent:s4', 'handed:attachment:g>agent:s5'],
    () => ({ ...scene(6), attachments: [file('f', ['s4', 's0']), file('g', ['s5'])] }),
  ],
  'four files, each handed to an agent of another row': [
    ['f', 'g', 'h', 'i'].map((id, n) => `handed:attachment:${id}>agent:s${n * 2}`),
    () => ({ ...scene(8), attachments: ['f', 'g', 'h', 'i'].map((id, n) => file(id, [`s${n * 2}`])) }),
  ],
}

test('talk and findings past the same rows run beside each other, their two labels apart', async () => {
  const drawn = await drawScene(
    { ...scene(6, { w: ['s0'] }), channelMessages: [said('s5', 's0'), said('s1', 's4', 'findings')] },
    {},
    530,
  )
  const column = (id: string) => Math.min(...along(drawn.edges.find(e => e.id === id)!.d).map(([x]) => x))
  expect(column('findings:findings-s1-s4')).toBeLessThan(column('talk:agent:s5>agent:s0'))
  const [count, findings] = ['.edge-talk', '.edge-arc'].map(one =>
    /translate\((-?[\d.]+)px, (-?[\d.]+)px\)$/
      .exec(document.querySelector<HTMLElement>(one)!.style.transform)!
      .slice(1)
      .map(Number),
  )
  // (A label is about 60 by 24.)
  expect(Math.abs(count[0] - findings[0]) > 60 || Math.abs(count[1] - findings[1]) > 24).toBe(true)
})

test('an answer several agents woke stands under all of them, whichever reported first', async () => {
  const drawn = await drawScene(scene(3, { w: ['s0', 's1', 's2'] }), {}, 300)
  const top = (id: string) => drawn.nodes.find(n => n.id === `agent:${id}`)!.y
  expect(top('s2')).toBeGreaterThan(top('s0'))
  expect(top('w')).toBeGreaterThan(top('s2'))
})

test('the files of a message stand one under the other beside it; a file’s line leaves at its side, behind none of them', async () => {
  const drawn = await drawScene({ ...scene(2), attachments: [file('f', ['s0']), file('g', ['s1'])] }, {}, 530)
  const [message, f, g] = ['request:r', 'attachment:f', 'attachment:g'].map(id => drawn.nodes.find(n => n.id === id)!)
  expect([f.x, f.y]).toEqual([message.x + message.width + 40, message.y])
  expect(g.x).toBe(f.x)
  expect(g.y).toBeGreaterThan(f.y + f.height)
  const [[x, y]] = along(drawn.edges.find(e => e.source === 'attachment:f')!.d)
  expect([x, y]).toEqual([f.x + f.width, f.y + f.height / 2])
  // The next step starts under all of them.
  expect(drawn.nodes.find(n => n.id === 'agent:r')!.y).toBeGreaterThan(g.y + g.height)
})

describe.each([
  ['1600', 1600],
  ['530', 530],
  ['300', 300],
])('on a canvas of %s px', (_, wide) => {
  test.each(Object.entries(CASES))('no line runs behind a card: %s', async (_name, [ids, make]) => {
    const drawn = await drawScene(make(), {}, wide)
    expectDrawn(drawn, ids)
    expect(underCards(drawn)).toEqual([])
  })
})

/** Of the agents s0… opened together, how many stand in each row. */
const rowsOf = ({ nodes }: Drawn) => {
  const tops = nodes.filter(n => /^agent:s\d$/.test(n.id)).map(n => n.y)
  return [...new Set(tops)].map(y => tops.filter(top => top === y).length)
}
/** The user's (26 Dec): agents opened together, one with a note, on a canvas of 535 px - less its buttons. */
const opened = (n: number, woken: Record<string, string[]>) => ({
  ...scene(n, woken),
  boardPosts: [note('n1', 'r', { agent_id: 's1' })],
})
const everyone = (n: number) => Array.from({ length: n }, (_, i) => `s${i}`)

test('three agents opened together, one with a note, stand in one row on a canvas of 535 px, no frame round them', async () => {
  const drawn = await drawScene(opened(3, { w: everyone(3) }), {}, 494)
  expect(rowsOf(drawn)).toEqual([3])
  expect(drawn.frames).toEqual([])
  expectDrawn(drawn, ['agent:r>agent:s0'])
  expect(underCards(drawn)).toEqual([])
})

test.each([
  [5, 494],
  [8, 494],
  [8, 1600],
])(
  '%i opened together that take several rows are one group at %i px: a frame, one line in, one out',
  async (n, wide) => {
    const drawn = await drawScene(opened(n, { w: everyone(n) }), {}, wide)
    expect(rowsOf(drawn).length).toBeGreaterThan(1)
    const [frame, ...more] = drawn.frames
    expect(more).toEqual([])
    const inside = (b: Drawn['nodes'][number]) =>
      b.x > frame.x && b.y > frame.y && b.x + b.width < frame.x + frame.width && b.y + b.height < frame.y + frame.height
    expect(drawn.nodes.filter(inside).map(b => b.id)).toEqual(
      drawn.nodes.filter(b => /^agent:s|^shared:/.test(b.id)).map(b => b.id),
    )
    const work = drawn.edges.filter(e => !e.id.includes('shared') && !e.id.startsWith('request:'))
    expect(work.map(e => e.id).sort()).toEqual(['agent:r>rows:agent:r', 'rows:agent:r>agent:w'])
    // Each straight, from the opener down to the frame, and from its foot to the answer.
    const ends = work.map(e => along(e.d)).map(points => [points[0], points[points.length - 1]])
    const box = (id: string) => drawn.nodes.find(b => b.id === id)!
    expect(ends.map(([a, b]) => [a[1], b[1]])).toEqual([
      [box('agent:r').y + 80, frame.y],
      [frame.y + frame.height, box('agent:w').y],
    ])
    expect(underCards(drawn)).toEqual([])
  },
)

test.each([
  ['two of five woke an answer', 5, { w: ['s0', 's4'] }],
  ['two answers, each woken by some of eight', 8, { w: ['s0', 's1', 's5'], x: ['s2', 's3', 's7'] }],
  ['all of five woke one, two of them another', 5, { w: everyone(5), x: ['s1', 's2'] }],
  ['all of five woke one, and again', 5, { w: everyone(5), x: everyone(5) }],
])('the reports of a group of rows, each line true and round no box: %s', async (_name, n, woken) => {
  const drawn = await drawScene(opened(n, woken), {}, 494)
  expect(drawn.frames.length).toBe(1)
  expect(underCards(drawn)).toEqual([])
  const left = Math.min(...drawn.nodes.map(b => b.x))
  const right = Math.max(...drawn.nodes.map(b => b.x + b.width))
  for (const [id, by] of Object.entries(woken)) {
    const into = drawn.edges.filter(e => e.id.endsWith(`>agent:${id}`))
    expect(into.map(e => e.id)).toEqual(
      by.length === n ? [`rows:agent:r>agent:${id}`] : by.map(one => `agent:${one}>agent:${id}`),
    )
    for (const e of by.length === n ? [] : into)
      for (const [x] of along(e.d)) expect(x >= left && x <= right, e.id).toBe(true)
  }
  // Lines into two answers share no way: which woke which can be told.
  const legs = (id: string) =>
    new Set(
      drawn.edges
        .filter(e => e.id.endsWith(`>agent:${id}`))
        .flatMap(e => {
          const points = along(e.d)
          return points.flatMap(([x, y], i) => (i && Math.abs(points[i - 1][1] - y) > 60 ? [x] : []))
        }),
    )
  if ('x' in woken) expect([...legs('w')].filter(x => legs('x').has(x))).toEqual([])
})

test('talk with an agent of the second row keeps its count, on a line of its own beside the one to the frame', async () => {
  const drawn = await drawScene({ ...opened(5, {}), channelMessages: [said('r', 's3')] }, {}, 494)
  expect(drawn.edges.map(e => e.id)).toEqual(expect.arrayContaining(['agent:r>rows:agent:r', 'agent:r>agent:s3']))
  expect(document.querySelectorAll('.edge-talk').length).toBe(1)
  expect(underCards(drawn)).toEqual([])
})

test.each([3, 5, 8])('going right, %i opened together stand in one column, with no frame, as before', async n => {
  localStorage.setItem('koloni-canvas-direction', 'right')
  const drawn = await drawScene(opened(n, { w: everyone(n) }), {}, 494)
  expect(new Set(drawn.nodes.filter(b => /^agent:s/.test(b.id)).map(b => b.x)).size).toBe(1)
  expect(drawn.frames).toEqual([])
  expect(drawn.edges.some(e => e.id.includes('rows:'))).toBe(false)
  expect(underCards(drawn).filter(one => one.includes(' under shared:'))).toEqual([])
})

const NOTED = Object.entries(CASES).filter(([name]) => name.startsWith('notes'))
test.each(NOTED)('going right, no line runs behind a card: %s', async (_name, [ids, make]) => {
  // (jsdom measures no text: a findings label's.)
  Object.assign(SVGElement.prototype, { getBBox: () => ({ x: 0, y: 0, width: 60, height: 14 }) })
  localStorage.setItem('koloni-canvas-direction', 'right')
  const drawn = await drawScene(make())
  expect(drawn.edges.map(e => e.id)).toEqual(expect.arrayContaining(ids))
  expect(underCards(drawn).filter(one => one.includes(' under shared:'))).toEqual([])
})
