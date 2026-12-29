import { titleOf } from '../agents/agentStatus'
import type { BoardPost, ChannelMessage } from '../api/types'
import type { ConvState } from '../state/applyEvent'

/** Who wrote a note: an agent, KOLONİ (a round's result of /evolve), or you - in a chat from before 0.2.5. */
export function writerOf(state: ConvState, post: BoardPost): string {
  if (post.koloni) return 'KOLONİ'
  if (post.agent_id === null) return 'You'
  return titleOf(state.agents.find(a => a.id === post.agent_id)?.name || 'Agent')
}

/** A note's element in Talk, by its id: where the canvas's notebook row leads. */
export const noteId = (id: string) => `note-${id}`

/** KOLONİ's own note of where the work stood as its turn ended (`_continuation_note`): the next answer reads it, the
 *  chat says the same to you. */
function atItsEnd(state: ConvState, post: BoardPost): boolean {
  const ended = state.runs.find(r => r.id === post.run_id)?.ended_at
  return post.koloni && !!ended && Date.parse(post.created_at) >= Date.parse(ended)
}

/** What Talk holds, oldest first: what one agent said to another, and the notes left for all of them. */
export function talkOf(state: ConvState): ({ message: ChannelMessage } | { note: BoardPost })[] {
  const at = (row: { message: ChannelMessage } | { note: BoardPost }) =>
    Date.parse('note' in row ? row.note.created_at : row.message.created_at)
  return [
    ...state.boardPosts.filter(note => !atItsEnd(state, note)).map(note => ({ note })),
    ...state.channelMessages.map(message => ({ message })),
  ].sort((a, b) => at(a) - at(b))
}
