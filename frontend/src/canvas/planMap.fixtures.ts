import type { Agent, ChannelMessage, Merge, Run, View } from '../api/types'
import type { ConvState, PlanPoint, PlanRow } from '../state/applyEvent'
import { agent, convState, fileChange, run, toolCall, userMessage } from '../test-fixtures'
import { deriveGraph } from './deriveGraph'
import { type StepData, withPlanMaps } from './planMap'

/** A list as `plan_list.py` keeps an approved plan's: each step with its number. */
export const row = (id: number, status: PlanRow['status'] = 'pending', over: Partial<PlanRow> = {}): PlanRow => ({
  id,
  step: `Step ${id}`,
  status,
  ...over,
})
let seq = 0
export const shows = (steps: PlanRow[], points?: PlanPoint[], runId = 'w') => {
  const said = JSON.stringify({ steps, ...(points && { done_when: points }) })
  return toolCall(`p${++seq}`, runId, 'update_plan', 'succeeded', said, { seq })
}

/** The minute of the hour the work began in. */
export const at = (minute: number) => new Date(Date.UTC(2026, 9, 5, 10, 0, minute * 60)).toISOString()

/** An agent the Orchestrator opened for a step, at work from one minute - to another, where it is done. */
export const worker = (id: string, step: number | null, from: number, to?: number, over: Partial<Agent> = {}): Agent =>
  agent('w', to === undefined ? 'running' : 'completed', {
    id,
    parent_agent_id: 'w',
    depth: 1,
    role_name: 'Coder',
    name: id,
    step,
    created_at: at(from),
    started_at: at(from),
    ended_at: to === undefined ? null : at(to),
    ...over,
  })

/** The work of a plan approved in the answer before it: each list the Orchestrator showed, and its agents. */
export function planWork(lists: ReturnType<typeof shows>[], agents: Agent[] = [], over: Partial<ConvState> = {}) {
  const plan = { text: '1. x', status: 'approved' as const, model_id: 'big', strongest: false }
  return convState({
    runs: [run('p', 'completed', { plan }), run('w', 'running', { started_at: at(0), by_user: false })],
    messages: [userMessage('p', 'Keep a delivery address'), userMessage('w', 'Go ahead')],
    agents: [agent('p', 'completed'), agent('w'), ...agents],
    toolCalls: lists,
    ...over,
  })
}

/** A plan of three steps that waits on its card, and the steps the Orchestrator sent with it. */
export function planWaits(sent: PlanRow[], over: Partial<Run> = {}, more: Partial<ConvState> = {}) {
  const text = 'You get it.\n\n1. **Keep it** — in the shop\n2. Show it\n3. Test it\n\n## Details\n\n1. shop.py'
  const plan = { text, status: 'proposed' as const, model_id: 'big', strongest: false }
  return convState({
    runs: [run('w', 'completed', { plan, ...over })],
    messages: [userMessage('w', 'Keep a delivery address')],
    agents: [agent('w', 'completed')],
    toolCalls: [shows(sent)],
    ...more,
  })
}

/** What agents handed each other, in the order it was: who, to whom, as what, the words, and what a look found. */
type Handed = [string, string, ChannelMessage['kind'], string?, ChannelMessage['findings']?]
export const handed = (...rows: Handed[]): ChannelMessage[] =>
  rows.map(([from, to, kind, content = 'x', findings = null], i) => ({
    id: `c${i}`,
    run_id: 'w',
    from_agent_id: from,
    to_agent_id: to,
    kind,
    content,
    findings,
    created_at: at(40 + i),
  }))

export const finding = (role: string | null = 'Coder', blocking = true) => ({
  what: 'x',
  kind: 'code' as const,
  role,
  blocking,
})
/** One the Orchestrator said is mended. */
export const mended = (one = finding(), by = 'Orchestrator') => ({ ...one, became: 'mended' as const, by, why: null })

/** The recorded case of 30 Dec, by its order (the design gives no times): a Tester's four ideas, three mended by the
 *  Orchestrator itself, the same Tester again and two more, of which nothing was said. */
export const notes = (
  first: ReturnType<typeof finding>[] = [1, 2, 3].map(() => mended(finding(null, false))),
  over: Partial<ConvState> = {},
) => {
  const idea = finding(null, false)
  return planWork(
    [shows([row(1, 'completed'), row(2, 'completed')])],
    [worker('Coder', 1, 1, 5), worker('Tester', 2, 40, 43, { role_name: 'Tester', findings: [idea, idea] })],
    {
      fileChanges: [
        fileChange('made', 'w', { agent_id: 'Coder', created_at: at(4) }),
        fileChange('own', 'w', { created_at: at(41.5) }),
      ],
      channelMessages: handed(
        ['w', 'Tester', 'task'],
        ['Tester', 'w', 'report', 'Four.', [...first, idea]],
        ['w', 'Tester', 'message', 'Look again'],
        ['Tester', 'w', 'reply', 'Two more.', [idea, idea]],
      ),
      ...over,
    },
  )
}

/** A page's recorded case of 30 Dec, minute for minute, without its words: a Tester's thirteen, six mended by the
 *  Orchestrator in the answer its report woke and the rest left, and the same Tester gone on with there, on a step of its own:
 *  one more, mended too. */
export const lookedAnew = (over: Partial<Agent> = {}) => {
  const [must, idea, own] = [finding(), finding('Coder', false), finding('Orchestrator', false)]
  const left = (one = finding()) => ({ ...one, became: 'left' as const, by: null, why: 'y' })
  const asked = finding('Orchestrator')
  const first = [
    ...[mended(must), left(asked), left(asked), left(own), left(own), left(own), mended(idea), mended(idea)],
    ...[left(idea), mended(idea), mended(idea), left(own), mended(idea)],
  ]
  const listed = (...status: PlanRow['status'][]) =>
    shows(status.map((one, i) => row(i + 1, one, i ? { after: [i] } : {})))
  const tester = { role_name: 'Tester', name: 'Tester' }
  const said = (run_id: string, from: string, to: string, minute: number, findings: ChannelMessage['findings']) => ({
    ...handed([from, to, findings ? 'report' : 'task', 'x', findings])[0],
    ...{ id: `${from}${minute}`, run_id, created_at: at(minute) },
  })
  const state = planWork(
    [
      listed('inProgress', 'pending', 'pending', 'pending'),
      { ...listed('completed', 'completed', 'completed', 'completed'), run_id: 'y' },
    ],
    [
      worker('Coder', 1, 0.4, 1.6),
      agent('x', 'completed', { created_at: at(1.7), continues_id: 'w' }),
      worker('Tester', 2, 1.9, 3.2, { ...tester, run_id: 'x', parent_agent_id: 'x', findings: first }),
      agent('y', 'completed', { created_at: at(3.2), continues_id: 'x' }),
      worker('Tester b', 4, 3.9, 4.7, {
        ...{ ...tester, run_id: 'y', parent_agent_id: 'y', continues_id: 'Tester', findings: [mended(idea)] },
        ...over,
      }),
    ],
    {
      fileChanges: [
        fileChange('made', 'w', { agent_id: 'Coder', created_at: at(0.9) }),
        ...[3.45, 3.5, 4.75].map(one => fileChange(`own${one}`, 'y', { agent_id: 'y', created_at: at(one) })),
      ],
      channelMessages: [
        said('x', 'x', 'Tester', 1.9, null),
        said('x', 'Tester', 'x', 3.2, first),
        said('y', 'y', 'Tester b', 3.9, null),
        said('y', 'Tester b', 'y', 4.7, [mended(idea)]),
      ],
    },
  )
  const woken = (id: string, woken_by: string) =>
    run(id, 'completed', { woken: true, woken_by, by_user: false, started_at: at(id === 'x' ? 1.7 : 3.2) })
  return {
    ...state,
    runs: [state.runs[0], { ...state.runs[1], status: 'completed' as const }, woken('x', 'w'), woken('y', 'x')],
  }
}

/** A long job, over: a Tester's six looks - 39 mended, 15 left, one of the fourth seen again in the fifth - and a Reviewer's
 *  two, seven and three, all handed back to the Orchestrator, which mended them itself. */
export const sixLooks = () => {
  const [fixed, open] = [mended(), finding()]
  const left = { ...open, became: 'left' as const, by: null, why: 'you decide' }
  const of = (m: number, l: number, o = 0) => [
    ...Array.from({ length: m }, () => fixed),
    ...Array.from({ length: l }, () => left),
    ...Array.from({ length: o }, () => open),
  ]
  const looks: [string, ReturnType<typeof of>[]][] = [
    ['Tester', [of(16, 0), of(7, 3), of(4, 4), of(5, 3, 1), of(4, 4), of(3, 1)]],
    ['Reviewer', [of(4, 0, 3), of(2, 0, 1)]],
  ]
  return planWork(
    [shows([row(1, 'completed'), row(2, 'completed', { after: [1] }), row(3, 'completed', { after: [1] })])],
    [
      worker('Coder', 1, 1, 5),
      ...looks.map(([name, all], i) => worker(name, i + 2, 40, 58, { role_name: name, findings: all.at(-1) })),
    ],
    {
      runs: [run('w', 'completed', { started_at: at(0), ended_at: at(59) })],
      fileChanges: [fileChange('made', 'w', { agent_id: 'Coder', created_at: at(4) })],
      channelMessages: handed(
        ...looks.flatMap(([name, all]) =>
          all.flatMap((found, i): Handed[] => [
            ['w', name, i ? 'message' : 'task'],
            [name, 'w', i ? 'reply' : 'report', 'x', found],
          ]),
        ),
      ),
    },
  )
}

/** The user's map of 28 Dec: one step, its Coder sent back by a message after each of three found something, and at work on
 *  what the last one found. */
export const sentBack = (over: Partial<ConvState> = {}) =>
  planWork(
    [shows([row(1, 'inProgress'), row(2), row(3), row(4)])],
    [
      worker('Coder', 1, 1),
      worker('Security reviewer', 1, 10, 13, {
        role_name: 'Security reviewer',
        findings: [...[1, 2, 3].map(() => finding()), ...[1, 2, 3, 4].map(() => finding('Coder', false))],
      }),
      worker('Tester', 1, 14, 28, { role_name: 'Tester', findings: [finding()] }),
      worker('Security reviewer 2', 1, 29, 31, {
        role_name: 'Security reviewer',
        findings: [finding(null), finding('Coder', false), finding('Coder', false)],
      }),
    ],
    {
      fileChanges: [fileChange('ch', 'w', { agent_id: 'Coder' })],
      channelMessages: handed(
        ['w', 'Coder', 'task'],
        ['Coder', 'w', 'report'],
        ['w', 'Security reviewer', 'task'],
        ['Security reviewer', 'w', 'report'],
        ['w', 'Coder', 'message', 'Round 2: mend these'],
        ['Coder', 'w', 'reply'],
        ['w', 'Tester', 'task'],
        ['Tester', 'w', 'report'],
        ['w', 'Coder', 'message', 'Round 3: mend this'],
        ['Coder', 'w', 'reply'],
        ['w', 'Security reviewer 2', 'task'],
        ['Security reviewer 2', 'w', 'report'],
        ['w', 'Coder', 'message', 'One last fix'],
      ),
      ...over,
    },
  )

/** Its three findings mended by the Orchestrator itself, minute for minute (`handed` begins at 40): the Reviewer's report at
 *  41, its own change, by default, at 41 and a half; then what else was said. */
export const mendsItself = (
  rows: Parameters<typeof handed> = [],
  { reviewer = {}, ...over }: Partial<ConvState> & { reviewer?: Partial<Agent> } = {},
) =>
  planWork(
    [shows([row(1, 'completed'), row(2, 'inProgress')])],
    [
      worker('Coder', 1, 1, 5),
      worker('Reviewer', 2, 40, 41, {
        role_name: 'Reviewer',
        findings: [finding(), finding(), finding(null), finding('Coder', false)],
        ...reviewer,
      }),
    ],
    {
      fileChanges: [
        fileChange('made', 'w', { agent_id: 'Coder', created_at: at(4) }),
        fileChange('own', 'w', { created_at: at(41.5) }),
      ],
      channelMessages: handed(['w', 'Reviewer', 'task'], ['Reviewer', 'w', 'report'], ...rows),
      ...over,
    },
  )

export const taken = (agentId: string, status: Merge['status'], tried?: Merge['taken'] & object): Merge =>
  ({ id: `m-${agentId}`, run_id: 'w', agent_id: agentId, status, files: [], created_at: at(9), taken: tried }) as never

export const mapOf = (state: ConvState, made: View[] = []) => {
  const { nodes, edges } = withPlanMaps(state, deriveGraph(state, made))
  const own = nodes.filter(node => node.runId === 'w')
  const boxes = own.filter(node => node.kind === 'step').map(node => node.data as StepData)
  const box = (n: number) => boxes.find(one => one.n === n)!
  const said = (n: number) => [box(n).look, box(n).line]
  /** "1>2", and "1..2" where what is waited for is not done; the Orchestrator is W, when it is done G. */
  const name = (id: string) => (id.startsWith('step:') ? id.split(':')[2] : id.startsWith('goal:') ? 'G' : 'W')
  const lines = edges
    .filter(e => e.step)
    .map(e => `${name(e.source)}${e.step === 'done' ? '>' : '..'}${name(e.target)}`)
  return { nodes: own, edges, boxes, box, said, lines }
}
