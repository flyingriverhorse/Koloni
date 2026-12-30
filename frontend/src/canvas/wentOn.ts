import { titleOf } from '../agents/agentStatus'
import { looksOf } from '../agents/foundLooks'
import { type FoundLook, foundShort, foundState } from '../agents/foundWords'
import type { Agent, ToolCall } from '../api/types'
import { firstLine } from '../chat/chatLine'
import type { ConvState } from '../state/applyEvent'

/** One that did something for a step and was sent on with another: what it did there. */
export interface Gone {
  id: string
  name: string
  /** The step it is on now. */
  to: number
  /** What it found there, or its report's first words; '': it said nothing before it went on. */
  line: string
  found?: FoundLook
  /** `line` where there is little room, if it is shorter. */
  short?: string
  /** Why some of it was left. */
  whys?: string
}

/** The step a call of the Orchestrator's names, and whom it speaks to. */
function named({ arguments: said }: ToolCall): { step?: unknown; to?: unknown } {
  try {
    return (JSON.parse(said || '{}') as ReturnType<typeof named> | null) ?? {}
  } catch {
    return {} // (still being written)
  }
}

/** The steps an agent was given, one after the other, by the calls that opened it and spoke to it since.
 *  shortcut: one opened with no step named was given one by the server, which is in no call: it leaves nothing behind there. */
function given(calls: ToolCall[], agent: Agent): { step: number; at: string }[] {
  const names = [agent.id, agent.name.toLowerCase()]
  return calls.flatMap(call => {
    const { step, to } = named(call)
    const its =
      call.id === agent.tool_call_id ||
      (call.name === 'message_agent' && names.includes(String(to).toLowerCase()) && at(call) >= agent.created_at)
    return its && Number(step) ? [{ step: Number(step), at: at(call) }] : []
  })
}
const at = (call: ToolCall) => call.started_at ?? ''

/** By step, the agents that were on it and are on another now (`on`): their record names only the last. */
export function goneFrom(state: ConvState, leads: Agent[], on: Map<number, Agent[]>): Map<number, Gone[]> {
  const ids = new Set(leads.map(one => one.id))
  const calls = state.toolCalls
    .filter(one => ids.has(one.agent_id) && ['spawn_agent', 'message_agent'].includes(one.name))
    .filter(one => one.status === 'succeeded' || one.status === 'running')
    .sort((a, b) => at(a).localeCompare(at(b)))
  const gone = new Map<number, Gone[]>()
  for (const [to, agents] of on)
    for (const agent of agents.filter(one => one.depth === 1)) {
      const steps = given(calls, agent)
      const last = new Map(steps.map(({ step }, i) => [step, i]))
      for (const [step, i] of last) {
        if (step === to) continue
        const its = { id: agent.id, name: titleOf(agent.name || agent.role_name), to }
        gone.set(step, [...(gone.get(step) ?? []), { ...its, ...cameTo(state, agent, steps[i].at, steps[i + 1]?.at) }])
      }
    }
  return gone
}

/** What it came to between two moments. */
function cameTo(state: ConvState, agent: Agent, from: string, till = '~'): Omit<Gone, 'id' | 'name' | 'to'> {
  const then = (when: string | null) => when !== null && when >= from && when < till
  const look = looksOf(state, agent).findLast(one => then(one.at))
  if (look) {
    const { look: found, words: line, whys } = foundState(look.findings, look)
    return { line, found, short: foundShort(look.findings, look), whys }
  }
  const said = state.channelMessages.findLast(
    one => one.from_agent_id === agent.id && ['report', 'reply'].includes(one.kind) && then(one.created_at),
  )
  return { line: firstLine(said?.content ?? '') }
}
