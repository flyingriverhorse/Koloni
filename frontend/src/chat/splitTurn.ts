import type { ReactNode } from 'react'
import type { Message, ToolCall } from '../api/types'

/**
 * One part of a message's group in the chat, in its place: `folds` - at its turn's end it may go into the turn's steps;
 * `leads` - it stands before them (where the topic changes, a message of yours read as your yes to a plan).
 */
export type Piece = { key: string; node: ReactNode; folds: boolean; calls?: ToolCall[]; leads?: boolean }
/** What the chat draws of one message, part by part. */
export type Group = { message: Message; pieces: Piece[] }

/** The tools that only write a sentence down: a step with none but these is still its answer (`KEEPS`, app/agent/rooms_mixin.py). */
export const KEEPS = new Set([
  'post_note',
  'remember',
  'note_decision',
  'note_model',
  'suggest_preference',
  'mark_findings',
  'tell_user',
])

const onlyKeeps = (message: Message, calls: ToolCall[]) =>
  message.role === 'assistant' && calls.length > 0 && calls.every(call => KEEPS.has(call.name))

/**
 * Each turn's answer: its last words of the Lead's, and before them those of steps that only kept a sentence (`KEEPS`) -
 * "I noted that." after the answer is not the answer -, where they are longer than the last ones: "Let me save what I
 * found." is no answer. Unlike a sub-agent's report (`_final_words`), which keeps every part, as a word dropped there is
 * lost - here it only folds -, and knows what a CLI said between its steps. One said whole again later is left out.
 */
export function answersOf(messages: Message[], callsOf: Map<string, ToolCall[]>): Map<string, Message[]> {
  const answers = new Map<string, Message[]>()
  const begun = new Set<string>()
  for (const message of [...messages].reverse()) {
    const { id, run_id, role, content } = message
    if (begun.has(run_id) || !['user', 'agent', 'assistant'].includes(role)) continue
    const parts = answers.get(run_id)
    if (parts && !onlyKeeps(message, callsOf.get(id) ?? [])) begun.add(run_id)
    else if (role === 'assistant' && content && !parts?.some(later => later.content.includes(content.trim())))
      answers.set(run_id, [message, ...(parts ?? [])])
  }
  for (const [run, parts] of answers) {
    const last = parts.at(-1)!
    const longer = (one: Message) => one.content.trim().length > last.content.trim().length
    answers.set(
      run,
      parts.filter(one => one === last || longer(one)),
    )
  }
  return answers
}

/**
 * A finished turn's groups: what before its answer folds (null under two steps), what of it stays out - in its order -,
 * and the answer on. Each step is one piece - the Lead's words, a line of calls, a row -, and `calls` all the folded ones.
 */
export function splitTurn(
  groups: Group[],
  answerId: string,
): { leads: Piece[]; fold: Group[] | null; kept: Group[]; rest: Group[]; count: number; calls: ToolCall[] } {
  const at = groups.findIndex(group => group.message.id === answerId)
  const before = groups.slice(0, Math.max(at, 0))
  // (A message's group split in two keeps its message: kept outside, it is the group it was while the turn ran.)
  const part = (folds: boolean) =>
    before
      .map(group => ({
        message: group.message,
        pieces: group.pieces.filter(piece => piece.folds === folds && !piece.leads),
      }))
      .filter(group => group.pieces.length > 0)
  const fold = part(true)
  const count = fold.reduce((n, group) => n + group.pieces.length, 0)
  if (count < 2) return { leads: [], fold: null, kept: [], rest: groups, count, calls: [] }
  const leads = before.flatMap(group => group.pieces.filter(piece => piece.leads))
  return {
    leads,
    fold,
    kept: part(false),
    rest: groups.slice(at),
    count,
    calls: fold.flatMap(group => group.pieces.flatMap(piece => piece.calls ?? [])),
  }
}
