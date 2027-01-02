/**
 * What the chat's closed line says, and how wide it is open: kept apart from the panel so
 * that each can be checked on its own.
 */
import { titleOf } from '../agents/agentStatus'
import { isReadyCard } from '../agents/teamRun'
import type { Message, Question } from '../api/types'
import { readyItems } from '../ready/ready'
import { activeRun, TERMINAL, type ConvState } from '../state/applyEvent'
import { drawn } from './checked'
import { shortWords } from './planText'
import { questionLine } from './questionNote'
import { answersOf } from './splitTurn'
import { callsByMessage } from './toolRuns'
import { type Waiting, waitingOf } from './waiting'

export const WIDTH_KEY = 'koloni-chat-width'
/** How wide the open column is, in px: at first, at least, at most (base.css also holds it to 60% of the stage). */
export const WIDTH = 420
export const NARROWEST = 340
export const WIDEST = 760

/** The width this browser kept for the open chat; the default where there is none it can have. */
export function storedWidth(): number {
  try {
    const kept = Number(localStorage.getItem(WIDTH_KEY) ?? NaN)
    return kept >= NARROWEST && kept <= WIDEST ? kept : WIDTH
  } catch {
    return WIDTH
  }
}

/** What waits for the user's word in the conversation and can be answered now (K-bekleyenler). */
export const waitingCards = (conv: ConvState): number => waitingOf(conv).filter(row => row.current).length

/** What the Lead and the agents said in the chat that was not there when it was last open: the closed line's number (spec 38 §2). */
export const unreadOf = (inChat: Message[], seen: ReadonlySet<string>): number =>
  inChat.filter(m => (m.role === 'assistant' || m.role === 'agent') && !seen.has(m.id)).length

/** Shown as plain text: without the marks of a heading or of bold words. */
export const firstLine = (text: string) =>
  (
    text
      .split('\n')
      .map(part => part.trim())
      .find(Boolean) ?? ''
  )
    .replace(/^#{1,6} +/, '')
    .replace(/\*\*(\S|\S.*?\S)\*\*/g, '$1')

/** The card over the message box that holds the Orchestrator's question (AskCard): its line in the turn takes the focus there. */
export const ASK_CARD_ID = 'ask-card'

/** The Orchestrator's own question, asked or over: not KOLONİ's card about one of its calls, nor its Ready for you card. */
export const isLeadAsk = (conv: ConvState, q: Question): boolean =>
  !q.leave && !isReadyCard(q) && conv.agents.some(a => a.id === q.agent_id && a.depth === 0)

/** Only the cards that need the user's answer, in the same order as on Work. */
export function heldCards(conv: ConvState | null): Waiting[] {
  if (!conv) return []
  return readyItems([conv])
    .map(item => item.row)
    .filter(row => {
      if (row.what === 'question') return isLeadAsk(conv, row.item) && !row.item.goes_on_at
      if (row.what === 'plan') return row.item.plan_turn || TERMINAL.has(row.item.status)
      return true
    })
}

/** The Orchestrator's open questions in the order asked. */
export const leadQuestions = (conv: ConvState): Question[] =>
  conv.questions.filter(q => q.status === 'pending' && isLeadAsk(conv, q))

/** The Orchestrator's question that waits for your answer: the first. */
export const leadQuestion = (conv: ConvState): Question | undefined => leadQuestions(conv)[0]

/** Where the answer `last` ends begins: "I noted that." after it is not its first line (`answersOf`). */
function beginOf(conv: ConvState, inChat: Message[], last: Message): Message {
  if (last.role !== 'assistant') return last
  const its = inChat.filter(m => m.run_id === last.run_id)
  return answersOf(its, callsByMessage(conv.toolCalls)).get(last.run_id)?.[0] ?? last
}

/** What the closed chat says happened last: what the Orchestrator asks, else who is at work, else the first line of the newest message in it. */
export function latestOf(conv: ConvState, inChat: Message[]): string {
  // (Its turn waits on the question, whoever else is at work: 0.1.4.)
  const asked = leadQuestion(conv)
  const asker = asked && conv.agents.find(a => a.id === asked.agent_id)
  if (asked && asker) return `${titleOf(asker.name || asker.role_name)} asks: ${firstLine(asked.question)}`
  const run = activeRun(conv)
  const worker = run && conv.agents.findLast(a => a.run_id === run.id && a.status === 'running')
  if (worker) return `${titleOf(worker.name || worker.role_name)} is working`
  // (B-205: KOLONİ's line on where the work is stands under the answer in the chat; here the answer is the line, R178.)
  // (Not an old chat's `checked` message: what KOLONİ checked at a turn's end before Checked was removed is never drawn.)
  const last = answerLast(inChat.filter(m => m.role !== 'landed' && m.role !== 'checked' && drawn(m))).at(-1)
  // (KOLONİ's note of an agent's question is the model's to read: the line says the chat's row of it.)
  if (last?.role === 'agent' && last.question) {
    const { who, said } = questionLine(conv, last)
    return `${who}: ${said}`
  }
  return last ? firstLine(shortWords(beginOf(conv, inChat, last).content ?? '')) : ''
}

// KOLONİ's line, in an old chat (from before Checked was removed), on a whole suite that failed after the answer (the
// backend writes it no more): news after it, under it.
export const LATE_FAILED = 'The full tests finished after the answer and failed: '
// A command KOLONİ ended minutes after the answer said it would tell of its end (`observe_mixin.CUT_LINE`): news too.
export const COMMAND_ENDED = /^KOLONİ ended the command .+ had left in the background, /

/** R178: KOLONİ's lines that came right after a Lead's answer ("Tester was not opened.") stand just above it, so
 * the answer stays the turn's last word - read with it, not under it (or on the closed chat's line) in its place. */
export function answerLast(messages: Message[]): Message[] {
  const out = [...messages]
  // (Each swap carries the answer one line on: past every KOLONİ line after it, theirs in their order.)
  for (let i = 1; i < out.length; i++) {
    const [answer, note] = [out[i - 1], out[i]]
    if (
      note.role === 'koloni' &&
      !note.content?.startsWith(LATE_FAILED) &&
      !COMMAND_ENDED.test(note.content ?? '') &&
      answer.role === 'assistant' &&
      answer.content &&
      answer.run_id === note.run_id
    ) {
      ;[out[i - 1], out[i]] = [note, answer]
    }
  }
  return out
}
