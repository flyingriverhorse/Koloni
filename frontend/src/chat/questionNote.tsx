import { titleOf } from '../agents/agentStatus'
import type { ChannelMessage, Message } from '../api/types'
import type { ConvState } from '../state/applyEvent'

type Question = NonNullable<Message['question']>

// How a sub-agent's question to the Orchestrator ended, as Talk and the chat say it (`lead_questions._mark`).
const ENDED: Record<NonNullable<Question['outcome']>, string> = {
  answered: 'answered',
  unanswered: 'got no answer',
  in_reply: 'told to ask in its reply',
}

/** How the question of Talk row `row` ended, from whichever of KOLONİ's notes of it says so; null while it is open. */
function endOf(messages: Message[], row: string | null | undefined): string | null {
  const outcome = row ? messages.find(m => m.question?.row === row && m.question.outcome)?.question?.outcome : null
  return outcome ? ENDED[outcome] : null
}

/**
 * Talk's word on a sub-agent's question to the Orchestrator, or its answer, from KOLONİ's mark - never by their words,
 * which reach their reader in KOLONİ's note and as ask_user's return: the question is delivered once the Orchestrator
 * read its note, then says how it ended; the answer is delivered once the asker's ask_user returned with it. null: the
 * row is neither.
 */
export function questionDelivery(messages: Message[], row: ChannelMessage): string | null {
  if (messages.some(m => m.question?.answer_row === row.id)) return 'delivered'
  const marks = messages.filter(m => m.question?.row === row.id)
  if (!marks.length) return null
  const asked = marks.find(m => m.question?.part === 'asked')
  return endOf(messages, row.id) ?? (asked?.delivered_at ? 'delivered' : 'not delivered')
}

/** A sub-agent's question in the chat, in place of KOLONİ's note of it to the Orchestrator: who asked whom, its words as
 *  they are - data, no markdown - and how it ended. */
function QuestionSaid({ message, state }: { message: Message; state: ConvState }) {
  const question = message.question as Question
  const name = (id: string | null) => titleOf(state.agents.find(a => a.id === id)?.name || 'Agent')
  const end = endOf(state.messages, question.row)
  return (
    <p className="msg msg-from said-plain" role="note">
      <strong>
        {name(question.asker_id)} → {name(message.agent_id)}:
      </strong>{' '}
      {question.text}
      {question.options.length > 0 && ` (options: ${question.options.join(', ')})`}
      {end && <span className="muted"> · {end}</span>}
    </p>
  )
}

/** The chat's piece for KOLONİ's note of a question: the short row for the note that put it, nothing for its reminder and
 *  its end (KOLONİ's own line in the chat says that). */
export function questionPiece(message: Message, state: ConvState) {
  return message.question?.part === 'asked'
    ? { folds: true, node: <QuestionSaid message={message} state={state} /> }
    : null
}
