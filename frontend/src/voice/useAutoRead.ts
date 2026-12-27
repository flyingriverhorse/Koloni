import { useEffect, useRef } from 'react'
import type { Message, Run } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { planParts } from '../chat/planText'
import { answersOf } from '../chat/splitTurn'
import { callsByMessage } from '../chat/toolRuns'
import { firstTwo, sentences, speakable, WORDS } from './speakable'
import { loadModels, read, useVoice } from './voice'

/** Read to its end, or stopped: nothing more of it is read by itself. */
const DONE = -1

/** The label of a last line to say: a Lead once asked for one (a short summary) may go on writing it. The server takes it off at the turn's end, after this has read it. */
const LABEL = /(^|\n)\*{0,2}Say:(?=[^\n]*$)\*{0,2}[ \t]*/
export const withoutLabel = (answer: string) => answer.trimEnd().replace(LABEL, '$1')

/** By the conversation (`cid`): what it held when opened, how many sentences of each answer were queued, and the stops counted so far. */
type Known = { cid: string; past: Set<string>; queued: Map<string, number>; stops: number }

/** The Lead's own answers in the chat: not a sub-agent's, not a discussion's, not a note handed to it. */
export function leadAnswers(conv: ConvState): Message[] {
  const lead = new Set(conv.agents.filter(a => a.depth === 0).map(a => a.id))
  return conv.messages.filter(
    m => m.role === 'assistant' && m.agent_id !== null && lead.has(m.agent_id) && !m.discussion_id && !m.board_post_id,
  )
}

/**
 * Auto-read (slice 32a): while it is on, or the user talks (Talk), the Lead's answer is read as it comes - the whole of
 * it, a sentence as soon as the sentence is written, or the short line to be said once the
 * turn is over. What was there when the conversation was opened is not read, and a stop
 * (typing, the mic, sending, Stop) ends the reading of what was being written.
 */
export function AutoReader() {
  // A leaf of its own: a stop at every key draws it again, not the chat.
  const conv = useApp(s => s.conv)
  const autoRead = useVoice(s => s.autoRead || s.talking)
  const mode = useVoice(s => s.mode)
  const stops = useVoice(s => s.stops)
  // By the conversation: what it held when opened, and how many sentences of each answer were queued.
  const known = useRef<Known | null>(null)
  // Which speech models are here: known once the page is open.
  useEffect(() => void loadModels(), [])

  useEffect(() => {
    if (!conv) return
    const answers = leadAnswers(conv)
    const k = known.current
    if (!k || k.cid !== conv.conversation.id) {
      known.current = {
        cid: conv.conversation.id,
        past: new Set([...conv.messages, ...conv.runs].map(each => each.id)),
        queued: new Map(),
        stops,
      }
      return
    }
    const stopped = k.stops !== stops
    k.stops = stops
    const planTurns = new Set(conv.runs.filter(run => run.plan_turn).map(run => run.id))
    const saidBefore = answers.some(m => m.spoken)
    for (const message of answers) {
      const said = saidBefore ? withoutLabel(message.content) : message.content
      // (a plan's details are folded on the page: not read out)
      const content = planTurns.has(message.run_id) ? planParts(said).plain : said
      readWhole(k, { ...message, content }, !autoRead || mode !== 'whole' || stopped)
    }
    for (const run of conv.runs) readSummary(k, run, conv, answers, !autoRead || mode !== 'summary')
  }, [conv, autoRead, mode, stops])
  return null
}

/** The whole of an answer as it comes: its sentences not queued yet are read; `off`, nothing more of it is. */
function readWhole(k: Known, message: Message, off: boolean) {
  if (k.past.has(message.id) || k.queued.get(message.id) === DONE) return
  if (off) {
    k.queued.set(message.id, DONE)
    return
  }
  const writing = message.status === 'streaming'
  const { done, rest } = sentences(speakable(message.content, writing))
  const parts = (writing ? done : [...done, rest]).filter(part => WORDS.test(part))
  for (const part of parts.slice(k.queued.get(message.id) ?? 0)) read(message.id, part, true)
  k.queued.set(message.id, writing ? parts.length : DONE)
}

/** A turn that is over, once: the short line of its Lead's answer is said - `off`, it is not. */
function readSummary(k: Known, run: Run, conv: ConvState, answers: Message[], off: boolean) {
  if (k.past.has(run.id) || run.status !== 'completed') return
  k.past.add(run.id)
  if (off) return
  // (Its parts, as the chat has them: "I noted that." after the answer is not what is said.)
  const its = conv.messages.filter(m => m.run_id === run.id && (m.role !== 'assistant' || answers.includes(m)))
  const parts = answersOf(its, callsByMessage(conv.toolCalls)).get(run.id)
  const last = parts?.at(-1)
  if (!parts || !last) return
  // shortcut: the line to say shows in the answer while the turn runs, without its label, and is taken off at the
  // turn's end; upgrade to hiding the line itself if it distracts.
  const said = last.spoken ?? firstTwo(parts.map(one => one.content).join('\n\n'))
  if (!said) return // (dots alone: it waits for the rest of what the user says)
  if (!last.spoken) useVoice.setState(s => ({ fromStart: { ...s.fromStart, [last.id]: said } }))
  read(last.id, said)
}
