import type { Message } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { isFrame } from './AgentSaid'

/** Whether the chat draws `m`: not KOLONİ's reminder or end of an agent's question - its row and KOLONİ's line say that. */
export const drawn = (m: Message) => m.role !== 'agent' || !m.question || m.question.part === 'asked'

/**
 * What the chat lists of a conversation's messages: the Lead's - not a sub-agent's, a discussion's, a note's -, no frame of a
 * report, nor KOLONİ's reminder or end of an agent's question (the question's row and KOLONİ's line say it), nor an old chat's
 * `checked` message (what KOLONİ checked at a turn's end before Checked was removed: kept, never drawn).
 */
export function chatMessages(state: ConvState): Message[] {
  const subAgents = new Set(state.agents.filter(a => a.depth > 0).map(a => a.id))
  return state.messages.filter(
    m =>
      !m.discussion_id &&
      !m.board_post_id &&
      (!m.agent_id || !subAgents.has(m.agent_id)) &&
      !isFrame(m) &&
      drawn(m) &&
      m.role !== 'checked',
  )
}

/** The chat's newest answer, as the chat draws it: the run of its last message that starts none - its Copy and Read aloud always in sight. */
export function newestTurn(state: ConvState): string | undefined {
  const turn = new Map(state.runs.map((r, index) => [r.id, index]))
  const at = (m: Message) => turn.get(m.run_id ?? '') ?? Infinity
  const said = chatMessages(state).filter(m => m.role !== 'user' && m.role !== 'trigger')
  return (
    said.reduce<Message | undefined>((last, m) => (!last || at(m) >= at(last) ? m : last), undefined)?.run_id ??
    undefined
  )
}
