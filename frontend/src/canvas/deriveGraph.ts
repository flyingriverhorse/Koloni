import { SUMMARISING, titleOf } from '../agents/agentStatus'
import { atLimit, failureText } from '../agents/failure'
import { isAnswered, looksOf } from '../agents/foundLooks'
import { type FoundLook, foundState } from '../agents/foundWords'
import { isOwnSubAgent } from '../agents/ownWork'
import type { Agent, Run, View } from '../api/types'
import { talkOf } from '../chat/TalkRow'
import { isBeside, isBesideCall, withoutTrials } from '../changes/copies'
import { waitLine } from '../claims/claims'
import { discussionLine, nameIn, speakerOf } from '../discussion/discussionText'
import { asksSecret, skillOf, toolSummary } from '../chat/toolSummary'
import { TERMINAL, type ConvState } from '../state/applyEvent'
import { plannedBy, shortWords } from '../chat/planText'
import { turnNumbers } from '../topics/topics'
import { atWorkIn, endedOf, requestsByRun, turnOfRun, workedOn } from './turns'
import { shown } from '../chat/attachments'
import { wokenFrom } from '../chat/woken'
import { firstLine } from '../chat/chatLine'
import { handOns, onTheWay } from './handOns'
import { outputCards } from './outputs'
import { liveKind } from '../agents/liveLine'
import { type SharedData, sharedColumn } from './sharedColumn'
import type { CrewData } from './bestWay'
import type { GoalData, StepData } from './planMap'

export type NodeKind =
  | 'request'
  | 'agent'
  | 'discussion'
  // K-shared-bagli: what an agent (or everyone) shared, noted and remembered - a card by it.
  | 'shared'
  // A plan turn's plan (slice 49): a small node after its request.
  | 'plan'
  // A file the user attached to the turn's message (slice 85b), beside its request; past FOLD_FILES of them, a box of them.
  | 'attachment'
  | 'files'
  // A step of the request's list, and when all of it is done (planMap.ts).
  | 'step'
  | 'goal'
  // Those opened side by side for a step or for none: the ways of a round (bestWay.ts).
  | 'crew'

/** More files than these on a message are one box, "N files", folded until the user opens it. */
export const FOLD_FILES = 4

/** A file of the turn's message: its name and, as its chip says them, its kind and what happened to it. */
export interface AttachmentData {
  name: string
  label: string
  colour: string
  meta: string
}

/** What a group node (an agent, or a CLI's own sub-agent) says about what is inside it. */
export interface GroupData {
  /** How many nodes sit directly inside it; with none there is nothing to open or close. */
  inside: number
  /** What is inside, counted: "3 tools · 2 commands · 1 file". */
  summary: string
  /** Something inside waits for the user's approval or answer. */
  attention: boolean
  /** Its work is over. */
  finished: boolean
  /** Whether its inside is shown; decided where the graph is folded. */
  open: boolean
}

export interface RequestData {
  text: string
  time: string
  queued: boolean
  /** The trigger that started the turn, by its name then; null when the user wrote the message. */
  trigger: string | null
}

/**
 * An agent's node (the user's, 5 Nov): its name and model, its state, and what it did, counted - the rest of it is read
 * in the side panel and its window, from its record.
 */
export interface AgentData extends GroupData {
  role: string
  /** What the agent is called in its turn: its role, numbered when there are several. */
  name: string
  /** An Orchestrator's whose answer is over while agents it opened work on: that, in words (`workedOn`). */
  left?: string | null
  /** The agent it stands right of: the one that opened it, or whose report woke its answer. */
  parentId: string | null
  /** The agents whose reports woke its answer. */
  wokenBy?: string[]
  /** Where this agent's model steps went; null when not on record. */
  provider: string | null
  modelId: string | null
  /** "settings": the model's name was read from the CLI's own settings. */
  modelFrom: string | null
  /** The lead agent shows how its turn ended; otherwise an agent shows its own state. */
  status: Run['status'] | Agent['status']
  /** Why its model failed: at its plan's limit it is not drawn as a failure (`standsAs`). */
  failure?: Agent['failure']
  activity: string
  /** While it is at work: when it began (its line says for how long); null otherwise. */
  since: string | null
  /** The tokens it wrote, where its CLI tells them; null: not known. */
  wrote: number | null
  /** Its tier by name, else its model's; null: neither known. */
  kind: string | null
  /** What was counted of its own tool calls; null: nothing. */
  sign: Agent['sign']
  /** What its report found (`findingsLine`): by role on its line, each finding in `detail`; null: its report said nothing of findings. */
  findings: FoundSaid | null
  /** The short name its opener gave its job; none: not named. */
  job?: string | null
  /** What it spent, where its provider counts so: "0.45 AI credits", "2 premium requests"; none: not counted. */
  spent?: string | null
  /** The first line of its question that waits for your answer, under the pointer on its state (0.1.4); none: it asks nothing. */
  asks?: string
}

/** What an agent's look found: how it stands, by its mark and on a short line, and each of them in `detail`. */
export interface FoundSaid {
  look: FoundLook
  line: string
  detail: string
}

export interface DiscussionData {
  topic: string
  /** Where it stands: the round, or how it ended. */
  line: string
  members: string[]
  /** The last things said, newest last. */
  last: { who: string; text: string }[]
  /** Whose turn it is, while it runs. */
  speaking: string | null
  running: boolean
}

export interface PlanData {
  status: NonNullable<Run['plan']>['status'] | 'writing'
  /** Who wrote it (`plannedBy`); null while it is being written. */
  by: string | null
}

export interface GraphNode {
  id: string
  kind: NodeKind
  runId: string
  /** Id of the record behind the node: message, agent, agent (for tools), command or file change. */
  refId: string
  /** The agent the node is, or belongs to; a request belongs to none. */
  agentId?: string
  /** Of your words sent into a woken answer, and their files: that answer's Orchestrator, before which they stand. */
  into?: string
  /** The group node it sits inside: its agent, or a sub-agent of the CLI's own. */
  parent?: string
  /** When a discussion began: laid out in that order (layout.ts). */
  at?: string
  /** The nodes of the agents it stands for (planMap.ts): one of them selected, it is. */
  holds?: string[]
  /** The Orchestrator's, where all the steps of its map stand in groups (work.ts `onMap`): laid out as a map still. */
  isMap?: boolean
  /** How big it is drawn, where its words make that. */
  size?: { width: number; height: number }
  data:
    | StepData
    | CrewData
    | GoalData
    | RequestData
    | AgentData
    | DiscussionData
    | SharedData
    | Record<string, never>
    | PlanData
    | AttachmentData
    | GroupData
}

export const findingsOf = (content: string) =>
  content
    .split('\n')
    .filter(line => line.startsWith('- '))
    .map(line => line.slice(2).split(' | ')[0])

export interface GraphEdge {
  id: string
  source: string
  target: string
  active: boolean
  /** A parent agent handing work to a sub-agent. */
  spawn?: boolean
  /** Two agents that are not parent and child, joined only because they talked. */
  talk?: boolean
  /** From a file the user attached to an agent it was handed to (slice 85b). */
  handed?: boolean
  /** How many messages the two agents sent each other. */
  messages?: number
  /** The last thing said on a talk line, short, and when. */
  last?: string
  lastAt?: string
  /** From an agent that waits for a file to the agent that holds it. */
  waits?: boolean
  /** From the agent whose report had findings to the one that mends them (handOns.ts): how many. */
  findings?: number
  /** ...on a map of steps, once looked at again or ticked: how many, round by round ("2 findings, then 1"). */
  past?: string
  /** ...and while they are on their way: "1 of 3 mended". */
  said?: string
  /** How they stand: the mark beside that. */
  look?: FoundLook
  /** For the pointer: once over, each round of them; and why some were left. */
  whys?: string
  /** ...the one agent that found them all, and the one they all went to: where its step shows it, the line meets its box. */
  agents?: { from?: string; to?: string }
  /** On a map of steps: whether what is waited for is done. */
  step?: 'done' | 'waits'
  /** Findings to or from one of those side by side (`crew`): the two agents' own nodes. */
  ends?: readonly [from: string, to: string]
  /** K-shared-bagli: an agent's line to its card, in its colour. */
  shared?: { colour: string; dotted?: boolean }
  /**
   * From an approved plan down to the Lead of its work turn - what it carries out -, or from a plan turn's message down
   * to its plan: not a flow - one short straight dashed line.
   */
  plan?: boolean
}

/**
 * What an agent's newest look found: how it stands and, till something is said of it, the roles it is for ("3 findings → Coder ×2,
 * Tester"), and each finding in `detail`; null where it said nothing of findings.
 */
export function findingsLine(state: ConvState, agent: Agent): FoundSaid | null {
  const newest = looksOf(state, agent).at(-1)
  if (!newest) return null
  const { findings } = newest
  const { look, words, whys } = foundState(findings, newest)
  if (!findings.length) return { look, line: NONE, detail: 'Its report said it found nothing.' }
  const byRole = new Map<string, number>()
  for (const f of findings) byRole.set(f.role ?? 'no role', (byRole.get(f.role ?? 'no role') ?? 0) + 1)
  const roles = [...byRole].map(([role, n]) => (n > 1 ? `${role} ×${n}` : role)).join(', ')
  // B-192: a suggestion sends no work back - said apart. (What it found, not what is left: a later look may say so.)
  return {
    look,
    // (Once something is said of them, that has the room.)
    line: findings.some(one => one.became) ? words : `${words} → ${roles}`,
    detail: findings
      .map(f => `${f.what} (${f.kind}${f.blocking === false ? ', suggestion' : ''}) → ${f.role ?? 'no role named'}`)
      .concat(whys ?? [])
      .join('\n'),
  }
}

const NONE = 'no findings'

/** Its state in plain words (the user's, 5 Nov): what it does now, or how it ended. */
export function statusWords({
  status,
  activity,
  findings,
  left,
  failure,
}: Pick<AgentData, 'status' | 'activity' | 'findings' | 'left' | 'failure'>): string {
  if (left) return left.charAt(0).toUpperCase() + left.slice(1)
  if (status === 'running') return `Working · ${activity.charAt(0).toLowerCase()}${activity.slice(1)}`
  if (activity === 'Waits for your approval') return 'Waits for your OK'
  if (status === 'completed') return findings && findings.line !== NONE ? `Done · ${findings.line}` : 'Done ✓'
  if (status === 'failed' && !atLimit({ failure }) && !/^(Failed|Stopped)/.test(activity)) return `Failed: ${activity}`
  return activity
}

const ENDED: Partial<Record<AgentData['status'], string>> = {
  completed: 'Completed',
  failed: 'Failed',
  cancelled: 'Stopped',
  interrupted: 'Interrupted',
  // (One you declined: as the chat, the timeline and the legend say it.)
  rejected: 'Rejected',
}

const OPEN: ReadonlySet<Agent['status']> = new Set(['proposed', 'queued', 'running', 'waiting', 'blocked'])

/** Whether the agent asked the user a question that is still open. */
function wonders(agent: Agent, state: ConvState): boolean {
  return state.questions.some(q => q.agent_id === agent.id && q.status === 'pending')
}

/** That question's first line: its box says it waits for your answer, and what it asks is under the pointer. */
export function askedLine(agent: Agent, state: ConvState): string | undefined {
  const asked = state.questions.find(q => q.agent_id === agent.id && q.status === 'pending')
  return asked && firstLine(asked.question)
}

/** Whether its card for a secret is open (`SecretWanted`): it works on meanwhile. */
export const wantsSecret = (agent: Agent, state: ConvState) =>
  state.toolCalls.some(call => call.agent_id === agent.id && asksSecret(call))

/** Whether it waits for that secret, with nothing else left to do: its second ask_secret is at work. */
const heldBySecret = (agent: Agent, state: ConvState) =>
  state.toolCalls.some(t => t.agent_id === agent.id && t.name === 'ask_secret' && t.status === 'running')

/** Whether this agent waits for the user's decision on something it asked for. */
function asks(agent: Agent, state: ConvState): boolean {
  return (
    state.commands.some(c => c.agent_id === agent.id && c.status === 'proposed') ||
    heldBySecret(agent, state) ||
    wonders(agent, state)
  )
}

/** Whether something of it is the user's to answer, whether or not it waits for that. */
const attentionOf = (agent: Agent, state: ConvState) => asks(agent, state) || wantsSecret(agent, state)

/** The state an agent node shows. */
export function statusOf(agent: Agent, run: Run, state: ConvState): AgentData['status'] {
  if (asks(agent, state)) return 'waiting_approval'
  if (agent.depth > 0) return agent.status
  if (run.status !== 'running' && run.status !== 'waiting_approval') return run.status
  if (agent.status === 'waiting') return 'waiting'
  // It waits for a file another agent holds: that asks nothing of the user.
  if (agent.status === 'blocked') return 'blocked'
  // The turn waits for a decision and no record says whose: it is the lead's.
  const someoneElse = state.agents.some(a => a.run_id === run.id && a.id !== agent.id && asks(a, state))
  return run.status === 'waiting_approval' && !someoneElse ? 'waiting_approval' : 'running'
}

const DOING: Record<string, string> = {
  read_file: 'reading',
  edit_file: 'editing',
  write_file: 'editing',
  save_attachment: 'editing',
}

/**
 * The tool of an agent's that runs now, in words, and since when: a command by what it runs, a file by
 * what is done to it, any other call by its summary. Null: none runs.
 * shortcut: a CLI's own Read or Edit is said by its tool's name alone (its path is in `file_path`); read that too if it is missed.
 */
function toolNow(agent: Agent, state: ConvState): string | null {
  const call = state.toolCalls.find(t => t.agent_id === agent.id && t.status === 'running')
  if (!call) return null
  // (A CLI's own command too: it is on record by the call that ran it.)
  const command = state.commands.find(c => c.tool_call_id === call.id)
  if (command) return skillOf(call) ? toolSummary(call) : command.command
  const summary = toolSummary(call)
  const doing = DOING[call.name]
  return doing && summary !== call.name ? doing + summary.slice(call.name.length) : summary
}

/** What an agent that waits for the user waits for. */
function waitsForYou(agent: Agent, state: ConvState): string {
  if (wonders(agent, state)) return 'Waits for your answer'
  return heldBySecret(agent, state) ? 'Waits for a secret from you' : 'Waits for your approval'
}

/** An Orchestrator's answer that is over while agents it opened work on, in words; null for any other. (Waiting for you, the box says that.) */
const leftOf = (agent: Agent, run: Run, status: AgentData['status'], state: ConvState) =>
  agent.depth === 0 && status in ENDED ? workedOn(endedOf(run), atWorkIn(state, [run.id])) : null

/** What an agent is doing right now, read off its own records. */
export function activityOf(agent: Agent, run: Run, state: ConvState): string {
  const status = statusOf(agent, run, state)
  if (status === 'waiting_approval') return waitsForYou(agent, state)
  // Its provider has as many at work as it lets work at once (the lead too): which, and how full.
  const full = agent.status === 'queued' ? agent.queued_on : null
  if (full) return `queued · ${full.provider} full (${full.at_work}/${full.most})`
  // Only so many agents work at once; this one is next.
  if (agent.status === 'queued') return 'Waiting for its turn'
  // For a file another agent holds, until that one's work is done.
  if (status === 'blocked') return waitLine(agent, state.conversation.id) ?? 'waits for a file'
  if (status === 'waiting') return waitingFor(agent, run, state)
  if (status === 'running')
    return `${wantsSecret(agent, state) ? 'A secret waits for you · ' : ''}${workingOn(agent, state)}`
  return endedAs(agent, status)
}

/**
 * What a waiting agent waits for in its turn's running discussions (several may run side by side): its opener - a
 * member too - for all of it, a member opened for it for its turn; null: not for one (an agent invited from its own
 * work keeps its own wait).
 */
function talkWait(agent: Agent, run: Run, state: ConvState): string | null {
  const talks = state.discussions.filter(d => d.run_id === run.id && d.status === 'running')
  if (talks.some(talk => talk.agent_id === agent.id)) return 'Waiting for the discussion'
  const member = talks.flatMap(talk => talk.members).find(m => m.agent_id === agent.id && m.opened_here)
  if (!member) return null
  return member.status === 'left' ? 'Left the discussion' : 'Waiting for its turn to speak'
}

/** What a waiting agent waits for: its turn's discussion, a reply, its sub-agents - each called as its node is. */
function waitingFor(agent: Agent, run: Run, state: ConvState): string {
  const talk = talkWait(agent, run, state)
  if (talk !== null) return talk
  // Waiting for a reply to a message, or for the sub-agents it opened.
  const kids = state.agents.filter(a => a.parent_agent_id === agent.id && OPEN.has(a.status))
  const asked = state.toolCalls.findLast(
    t => t.agent_id === agent.id && t.name === 'message_agent' && t.status === 'running',
  )
  if (asked) return `Waiting for ${titleOf(talkOf(asked).to) || 'a reply'}`
  return `Waiting for ${kids.map(a => titleOf(a.name || a.role_name)).join(', ') || 'a sub-agent'}`
}

/** While an agent is at work: since when, the tokens it wrote, its tier or model (a lead's turn's, from before models were per agent). */
function liveOf(agent: Agent, run: Run, status: AgentData['status']): Pick<AgentData, 'since' | 'wrote' | 'kind'> {
  if (status !== 'running') return { since: null, wrote: null, kind: null }
  return {
    since: agent.started_at,
    wrote: agent.output_tokens,
    kind: liveKind(agent, agent.depth === 0 ? run.model_id : null),
  }
}

/** What an agent at work does now. */
function workingOn(agent: Agent, state: ConvState): string {
  const working = toolNow(agent, state)
  if (working) return working
  const writing = state.messages.some(m => m.agent_id === agent.id && m.status === 'streaming' && m.content)
  if (writing) return 'Writing reply…'
  if (state.summarisingAgents.includes(agent.id)) return SUMMARISING
  // Each agent for itself: several work, and think, at the same time.
  if (state.thinkingAgents.includes(agent.id)) return 'Thinking…'
  return 'Waiting for the model…'
}

/** How an agent ended, or - any other state - that state in words. */
function endedAs(agent: Agent, status: AgentData['status']): string {
  // Why its model failed, where its provider said why.
  return (status === 'failed' && failureText(agent)) || (ENDED[status] ?? status)
}

const plural = (count: number, one: string) => `${count} ${one}${count === 1 ? '' : 's'}`

/** What a group holds, in words; nothing that is not there is named. */
function summaryOf(tools: number, commands: number, files: number, subAgents = 0): string {
  return [
    tools && plural(tools, 'tool'),
    commands && plural(commands, 'command'),
    files && plural(files, 'file'),
    subAgents && plural(subAgents, 'own sub-agent'),
  ]
    .filter(Boolean)
    .join(' · ')
}

/** How much of the last thing said a talk line shows. */
const LAST_CHARS = 32

function agentsByRun(agents: Agent[]) {
  const groups = new Map<string, Agent[]>()
  for (const agent of agents) {
    const group = groups.get(agent.run_id)
    if (group) group.push(agent)
    else groups.set(agent.run_id, [agent])
  }
  return groups
}

export function deriveGraph(state: ConvState, outputs: View[] = []): { nodes: GraphNode[]; edges: GraphEdge[] } {
  const nodes: GraphNode[] = []
  const edges: GraphEdge[] = []
  const link = (source: string, target: string, active: boolean, spawn = false) =>
    edges.push({ id: `${source}>${target}`, source, target, active, ...(spawn && { spawn }) })

  // A spawn call that opened an agent is drawn as that agent, not as a tool call.
  const opened = new Set(state.agents.map(a => a.tool_call_id))
  // Which turn of its topic each turn is: for an agent that goes on from an earlier one.
  const numbers = turnNumbers(state)
  // The answers a report woke, by run: each with the turn it is drawn in.
  const drawnIn = new Map<string, string>()

  const requests = requestsByRun(state.messages)
  const groups = agentsByRun(state.agents)
  for (const [index, run] of state.runs.entries()) {
    // A message removed from the queue never became work; it stays in the chat only.
    if (run.status === 'cancelled' && !run.started_at) continue
    const start = nodes.length
    const request = requests.get(run.id)
    const agents = groups.get(run.id) ?? []
    const turn = turnOfRun(state, run)
    if (turn !== run.id) drawnIn.set(run.id, turn)
    const requestId = `request:${run.id}`
    const attached = requestNodes(state, run, request, turn, requestId, nodes, edges)
    approvedPlan(state.runs[index - 1], run, agents, nodes, edges)

    // A turn still queued has no agent yet: only its request is shown. (An old chat's teams and recipe steps are not
    // read: its agents are a tree under the Orchestrator, as any.)
    for (const agent of agents) {
      agentNodes(state, run, agent, nodes, link, { opened, request, requestId })
    }

    handedLines(attached, nodes, edges)

    // K-shared-bagli: what the turn's agents noted and remembered - one column right of them.
    const own = nodes.slice(start)
    // The column only looks up this run's agents, including those without a node of their own.
    const column = sharedColumn({ ...state, agents }, run, numbers.get(run.id) ?? null, own)
    nodes.push(...column.nodes)
    edges.push(...column.edges)
    // K-belge-ciktilari: what each agent made, a card by its box.
    if (outputs.length) {
      const made = outputCards(state, run, own, outputs)
      nodes.push(...made.nodes)
      edges.push(...made.edges)
    }
  }
  discussionPlaces(state, nodes, edges)
  agentLines(state, nodes, edges)
  // (Drawn, laid out and picked as the turn they are: a request's answers as its first.)
  for (const node of nodes) node.runId = drawnIn.get(node.runId) ?? node.runId
  return { nodes, edges }
}

type Link = (source: string, target: string, active: boolean, spawn?: boolean) => void

/** A dashed line from each file attached to a turn's request to the agents it was handed to, where they are drawn. */
function handedLines(attached: ConvState['attachments'], nodes: GraphNode[], edges: GraphEdge[]) {
  for (const file of attached) {
    for (const agentId of file.given_to) {
      const [source, target] = [`attachment:${file.id}`, `agent:${agentId}`]
      if (nodes.some(n => n.id === target))
        edges.push({ id: `handed:${source}>${target}`, source, target, active: false, handed: true })
    }
  }
}

/** Of an answer drawn in an earlier one's turn - a report woke it, or your message went into work going on: its
 *  Orchestrator, before which your words stand. */
function wordsInto(state: ConvState, run: Run, turn: string): Pick<GraphNode, 'into'> {
  const lead = turn !== run.id && state.agents.find(a => a.run_id === run.id && a.depth === 0)
  return lead ? { into: lead.id } : {}
}

/** What started a turn: its request, the files attached to it, and its plan. Returns the files, which are handed on below. */
function requestNodes(
  state: ConvState,
  run: Run,
  request: ConvState['messages'][number] | undefined,
  turn: string,
  requestId: string,
  nodes: GraphNode[],
  edges: GraphEdge[],
) {
  const into = wordsInto(state, run, turn)
  if (request) {
    nodes.push({
      id: requestId,
      ...into,
      kind: 'request',
      runId: run.id,
      refId: request.id,
      data: {
        text: shortWords(request.content).slice(0, 140),
        time: request.created_at,
        queued: run.status === 'queued',
        trigger: request.role === 'trigger' ? (run.trigger_name ?? '') : null,
      },
    })
  }

  // The files the user attached to it (slice 85b): small nodes beside its request - more than FOLD_FILES, a box of
  // them, folded - each joined by a dashed line to the agents it was handed to (drawn below, once they are).
  const attached = request ? state.attachments.filter(a => a.message_id === request.id && !a.frame_of) : []
  const box = attached.length > FOLD_FILES ? `files:${run.id}` : undefined
  if (box) {
    const data: GroupData = {
      inside: attached.length,
      summary: `${attached.length} files`,
      attention: false,
      finished: true,
      open: true,
    }
    nodes.push({ id: box, ...into, kind: 'files', runId: run.id, refId: request!.id, data })
  }
  for (const file of attached) {
    const { label, colour, meta } = shown(file)
    nodes.push({
      id: `attachment:${file.id}`,
      ...into,
      kind: 'attachment',
      runId: run.id,
      refId: file.id,
      ...(box && { parent: box }),
      data: { name: file.name, label, colour, meta },
    })
  }

  planNode(run, request, requestId, nodes, edges)
  return attached
}

function planNode(
  run: Run,
  request: ConvState['messages'][number] | undefined,
  requestId: string,
  nodes: GraphNode[],
  edges: GraphEdge[],
) {
  // What became of the message's plan, at its start; a plan turn's while it is written too. (Queued, or ended with none, no node.)
  if (request && (run.plan || (run.plan_turn && run.status !== 'queued' && !TERMINAL.has(run.status)))) {
    const data: PlanData = run.plan
      ? { status: run.plan.status, by: plannedBy(run.plan) }
      : { status: 'writing', by: null }
    const id = `plan:${run.id}`
    nodes.push({ id, kind: 'plan', runId: run.id, refId: run.id, data })
    // (Right under the message: a plan's short straight line down into it - 21 Nov: not a curve's scribble and hooks.)
    edges.push({ id: `${requestId}>${id}`, source: requestId, target: id, active: false, plan: true })
  }
}

/**
 * The work turn of an approved plan (the user's, 6 Nov): that plan, small, over its Lead. `approve_plan` starts it as the
 * run right after the plan's turn, which had to be the newest - so no later message is taken for it.
 */
function approvedPlan(before: Run | undefined, run: Run, agents: Agent[], nodes: GraphNode[], edges: GraphEdge[]) {
  if (before?.plan?.status !== 'approved') return
  const data: PlanData = { status: 'approved', by: plannedBy(before.plan) }
  const id = `planned:${before.id}`
  nodes.push({ id, kind: 'plan', runId: run.id, refId: before.id, data })
  // (A turn not started yet has no Lead to draw it to.)
  const lead = agents.find(a => a.depth === 0)
  if (lead)
    edges.push({ id: `${id}>agent:${lead.id}`, source: id, target: `agent:${lead.id}`, active: false, plan: true })
}

/**
 * The agents a woken answer's Orchestrator is joined to: those whose reports or questions woke it - none on record (GitHub's
 * checks did, or its message is still on its way), the Orchestrator of the answer before it. None for any other agent.
 */
function wokeIt(state: ConvState, run: Run, agent: Agent): string[] {
  if (agent.depth > 0 || !run.woken_by) return []
  const from = wokenFrom(state, run).ids
  return from.length ? from : state.agents.filter(a => a.run_id === run.woken_by && a.depth === 0).map(a => a.id)
}

/** One agent of a turn: its box, the line from whoever opened it, and what it did, in its box. */
function agentNodes(
  state: ConvState,
  run: Run,
  agent: Agent,
  nodes: GraphNode[],
  link: Link,
  {
    opened,
    request,
    requestId,
  }: {
    opened: Set<string | null>
    request: ConvState['messages'][number] | undefined
    requestId: string
  },
) {
  const agentId = `agent:${agent.id}`
  const woke = wokeIt(state, run, agent)
  const status = statusOf(agent, run, state)
  const mine = state.toolCalls.filter(t => t.agent_id === agent.id)
  const subs = mine.filter(isOwnSubAgent)
  const subIds = new Set(subs.map(s => s.id))
  const commands = state.commands.filter(c => c.agent_id === agent.id)
  const files = new Set(
    withoutTrials(state.fileChanges)
      .filter(f => f.agent_id === agent.id && !isBeside(f))
      .map(f => f.path),
  )
  // Its tools, counted on its node (the user's, 5 Nov: what it did is in the side panel). A message to another agent is
  // drawn on the line between the two; a command, an agent it opened or a sub-agent is counted apart.
  const shown = mine.filter(
    t =>
      t.name !== 'run_command' &&
      t.name !== 'message_agent' &&
      t.name !== 'discuss' &&
      !isBesideCall(state.fileChanges, t.id) &&
      !opened.has(t.id) &&
      !subIds.has(t.id),
  )

  const data: AgentData = {
    role: agent.role_name,
    name: titleOf(agent.name || agent.role_name),
    parentId: agent.parent_agent_id ?? woke[0] ?? null,
    wokenBy: woke,
    provider: agent.provider_name,
    // Its own model; a lead from before models were per agent has its turn's.
    modelId: agent.model_id ?? (agent.depth === 0 ? run.model_id : null),
    modelFrom: agent.model_from ?? null,
    status,
    failure: agent.failure,
    activity: activityOf(agent, run, state),
    left: leftOf(agent, run, status, state),
    asks: askedLine(agent, state),
    ...liveOf(agent, run, status),
    sign: agent.sign,
    findings: findingsLine(state, agent),
    inside: 0,
    job: agent.job,
    summary: summaryOf(shown.length, commands.length, files.size, subs.length),
    attention: attentionOf(agent, state),
    finished: status in ENDED,
    open: true,
  }
  nodes.push({ id: agentId, kind: 'agent', runId: run.id, refId: agent.id, agentId: agent.id, data })
  if (agent.parent_agent_id) link(`agent:${agent.parent_agent_id}`, agentId, OPEN.has(agent.status), true)
  else for (const from of startedBy(woke, request && requestId)) link(from, agentId, run.status === 'running')
}

/** What an answer's Orchestrator is joined to: the agents that woke it, and the message it answers - where one is drawn. */
const startedBy = (woke: string[], requestId: string | undefined): string[] => [
  ...woke.map(id => `agent:${id}`),
  ...(requestId ? [requestId] : []),
]

function discussionPlaces(state: ConvState, nodes: GraphNode[], edges: GraphEdge[]) {
  // A discussion is a shared place: one node, joined to everyone who takes part.
  // (In the order they began: the lane of them, layout's, reads top down.)
  for (const discussion of [...state.discussions].sort((a, b) => a.created_at.localeCompare(b.created_at))) {
    const id = `discussion:${discussion.id}`
    if (!nodes.some(n => n.id === `agent:${discussion.agent_id}`)) continue
    const speaker = speakerOf(state, discussion)
    const said = state.discussionPosts.filter(p => p.discussion_id === discussion.id && p.kind === 'said' && !p.passed)
    nodes.push({
      id,
      kind: 'discussion',
      runId: discussion.run_id,
      refId: discussion.id,
      agentId: discussion.agent_id,
      at: discussion.created_at,
      data: {
        topic: discussion.topic.slice(0, 140),
        line: discussionLine(discussion),
        members: discussion.members.map(m => nameIn(state, m.agent_id)),
        last: said.slice(-2).map(p => ({ who: nameIn(state, p.agent_id), text: p.content.slice(0, 90) })),
        speaking: speaker ? nameIn(state, speaker.id) : null,
        running: discussion.status === 'running',
      },
    })
    for (const member of discussion.members) {
      const source = `agent:${member.agent_id}`
      if (!nodes.some(n => n.id === source)) continue
      edges.push({
        id: `${source}>${id}`,
        source,
        target: id,
        active: speaker?.id === member.agent_id,
        talk: true,
      })
    }
  }
}

/** The lines between agents: talk, findings on their way back, and waiting for a file. */
function agentLines(state: ConvState, nodes: GraphNode[], edges: GraphEdge[]) {
  const drawn = new Set(nodes.map(n => n.id))
  talkLines(state, drawn, edges)
  for (const one of handOns(state)) {
    const { from, to, active } = one
    if (one.own || one.over) continue
    const { found, ...more } = onTheWay(
      [one],
      isAnswered(
        state,
        state.agents.find(({ id }) => id === from)!,
      ),
    )
    const [source, target] = [`agent:${from}`, `agent:${to}`]
    if (drawn.has(source) && drawn.has(target))
      edges.push({ id: `findings:${from}>${to}`, source, target, active, findings: found, ...more })
  }
  waitLines(state, drawn, edges)
}

function talkLines(state: ConvState, drawn: Set<string>, edges: GraphEdge[]) {
  // Who talked with whom - a message and its reply: counted on the spawn line a parent and child already share, and
  // drawn as a line of its own between any other two, with the last thing said.
  for (const message of state.channelMessages) {
    if (message.kind !== 'message' && message.kind !== 'reply') continue
    const [from, to] = [`agent:${message.from_agent_id}`, `agent:${message.to_agent_id}`]
    if (!drawn.has(from) || !drawn.has(to)) continue
    saidBetween(message, from, to, edges)
  }
}

/** A message or a reply between two agents' boxes (`from`, `to`): counted on the line they share, or a line of its own. */
function saidBetween(message: ConvState['channelMessages'][number], from: string, to: string, edges: GraphEdge[]) {
  const between = edges.find(e => (e.source === from && e.target === to) || (e.source === to && e.target === from))
  const first =
    message.content
      .split('\n')
      .find(line => line.trim())
      ?.trim() ?? ''
  const said = {
    last: first.length > LAST_CHARS ? `${first.slice(0, LAST_CHARS)}…` : first,
    lastAt: message.created_at,
  }
  if (between)
    Object.assign(
      between,
      { messages: (between.messages ?? 0) + 1 },
      message.created_at >= (between.lastAt ?? '') && said,
    )
  else
    edges.push({ id: `talk:${from}>${to}`, source: from, target: to, active: false, talk: true, messages: 1, ...said })
}

function waitLines(state: ConvState, drawn: Set<string>, edges: GraphEdge[]) {
  // Who waits for whose file: a line of its own from the one that waits to the one that
  // holds, for as long as it waits. (A holder of another conversation is not on this canvas;
  // the waiting agent's box names it.)
  for (const agent of state.agents) {
    const wait = agent.status === 'blocked' ? agent.waiting_for : null
    const [from, to] = [`agent:${agent.id}`, `agent:${wait?.agent_id}`]
    if (!wait || !drawn.has(from) || !drawn.has(to)) continue
    edges.push({ id: `waits:${from}>${to}`, source: from, target: to, active: false, waits: true })
  }
}
