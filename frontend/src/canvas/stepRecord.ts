import { AGENT_STATUS, titleOf } from '../agents/agentStatus'
import type { Agent, FileChange, Merge, MergeFile } from '../api/types'
import { isBeside, withoutTrials } from '../changes/copies'
import { MADE } from '../chat/toolRuns'
import { argsOf } from '../chat/toolSummary'
import type { ConvState } from '../state/applyEvent'
import type { StepDetails } from './planMap'

export const nameOf = (agent: Agent) => titleOf(agent.name || agent.role_name)

export function sourceName(state: ConvState, id: string) {
  const agent = state.agents.find(one => one.id === id)
  return agent && nameOf(agent)
}

type Entry = { at: string; words: string }

function marks({ history, agents }: StepDetails): Entry[] {
  const labels = { inProgress: 'Started', completed: 'Finished', left_out: 'Left out' }
  return history.flatMap(({ status, at }, i) => {
    if (!at || !status || status === 'pending' || status === history[i - 1]?.status) return []
    if (agents.length && status !== 'left_out') return []
    return [{ at, words: labels[status] }]
  })
}

export function soFar(state: ConvState, step: StepDetails) {
  const events = marks(step)
  for (const agent of step.agents) {
    const name = nameOf(agent)
    if (agent.started_at) events.push({ at: agent.started_at, words: `${name} started` })
    if (agent.ended_at) {
      const end = agent.status === 'completed' ? 'finished' : AGENT_STATUS[agent.status][0]
      events.push({ at: agent.ended_at, words: `${name} ${end}` })
    }
    for (const card of state.merges) {
      if (card.agent_id === agent.id && card.status === 'applied' && card.decided_at)
        events.push({ at: card.decided_at, words: `${name}’s work taken in` })
    }
  }
  for (const m of step.findings) {
    const from = sourceName(state, m.from_agent_id)
    events.push({ at: m.created_at, words: from ? `${from} sent it back with findings` : 'Sent back with findings' })
  }
  return events.sort((a, b) => Date.parse(a.at) - Date.parse(b.at))
}

type StepFile = Pick<MergeFile, 'path' | 'additions' | 'deletions'> & { copy?: string }

const recorded = (change: FileChange, tried: boolean) =>
  !isBeside(change) && (MADE.has(change.status) || (tried && change.status === 'discarded'))

export function filesOf(state: ConvState, agents: Agent[], tried: boolean) {
  const ids = new Set(agents.map(a => a.id))
  const files = new Map<string, StepFile>()
  for (const change of withoutTrials(state.fileChanges)) {
    if (!ids.has(change.agent_id) || !recorded(change, tried)) continue
    const copy = tried || change.status === 'in_copy' ? change.agent_id : undefined
    files.set(change.path, { ...change, copy })
  }
  for (const card of state.merges) {
    if (!ids.has(card.agent_id)) continue
    for (const file of card.files) {
      const copy = !tried && file.state === 'applied' ? undefined : card.agent_id
      files.set(file.path, { ...file, copy })
    }
  }
  return [...files.values()]
}

// A take-in can quote the user. Only the Orchestrator's own message belongs to it as an explanation.
export function decisionWords(state: ConvState, card: Merge, name: string) {
  if (card.taken?.by !== 'orchestrator') return
  const call = state.toolCalls.findLast(
    one =>
      one.run_id === card.run_id &&
      one.name === 'take_in' &&
      one.status === 'succeeded' &&
      argsOf(one.arguments)?.agent === name,
  )
  return call && state.messages.find(m => m.id === call.message_id && m.role === 'assistant')?.content.trim()
}
