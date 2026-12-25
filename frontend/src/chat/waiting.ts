import { AT_WORK } from '../agents/agentStatus'
import { isReadyCard } from '../agents/teamRun'
import type { Command, FileChange, Merge, Question, Run, ToolCall } from '../api/types'
import { keptToTake } from '../changes/copies'
import { type ConvState, TERMINAL } from '../state/applyEvent'
import { asksSecret } from './toolSummary'

/** What a thing that waits for you is (K-bekleyenler): a question, a decision on a card, a copy ready for Take in. */
export type WaitingKind = 'question' | 'decision' | 'ready'

/** One thing that waits for you, with the record its card is drawn from; `current`: false for a question no longer asked, and
 *  for work to take in while its chat is at work. */
export type Waiting = { kind: WaitingKind; key: string; agentId: string | null; current: boolean } & (
  | { what: 'question'; item: Question }
  | { what: 'change'; item: FileChange }
  | { what: 'secret'; item: ToolCall }
  | { what: 'plan'; item: Run }
  | { what: 'merge'; item: Merge }
)

const KINDS: WaitingKind[] = ['question', 'decision', 'ready']

/**
 * KOLONİ's own card about an agent - its work to take in (a kept copy too), a card of KOLONİ's (`leave`: its limit, its
 * slow model) - is "for" it: the agent asks nothing there. Its own question and what it asks to do are its own ask.
 */
export const koloniAbout = (row: Waiting) => row.what === 'merge' || (row.what === 'question' && row.item.leave)

const decision = { kind: 'decision' as const, current: true }

/**
 * B-156: whether a turn's copy holds anything to take in, as its records say - a change in it, or a command that ran.
 * shortcut: a command that ran counts whether or not it wrote anything (what it wrote is on record only once taken in,
 * B-126); upgrade if a turn whose commands wrote nothing is seen counted as a copy to take in.
 */
const holdsWork = (conv: ConvState, runId: string) =>
  conv.fileChanges.some(f => f.run_id === runId && f.status === 'in_copy') ||
  conv.commands.some(c => c.run_id === runId && c.started_at !== null)

/**
 * Everything of the chat that waits for you, in one list, whatever the chat could draw (B-99): its questions still asked -
 * and its last turn's never answered, no longer current - the cards that wait for a yes or a no (a Take in that met a
 * clash too, B-128), and the copies kept for Take in. A question answered and then asked again (superseded) waits for
 * nothing: its new card does. The one count of what waits, wherever it is shown (`waitingCards`).
 */
export function waitingOf(conv: ConvState): Waiting[] {
  const last = conv.runs.at(-1)
  // (Work to take in waits for you once no answer and no agent is at work: the Orchestrator may take it in itself.)
  const over = conv.runs.every(run => TERMINAL.has(run.status)) && !conv.agents.some(agent => AT_WORK.has(agent.status))
  // A recipe's "Ready for you" card over a copy that changed nothing still asks (Ask for changes), as a decision.
  const ready = (q: Question): WaitingKind =>
    !isReadyCard(q) ? 'question' : holdsWork(conv, q.run_id) ? 'ready' : 'decision'
  const rows: Waiting[] = [
    ...conv.questions
      .filter(
        q =>
          q.status === 'pending' || (q.run_id === last?.id && (q.status === 'cancelled' || q.status === 'interrupted')),
      )
      .map(q => ({
        kind: ready(q),
        key: q.id,
        agentId: q.agent_id,
        current: q.status === 'pending',
        what: 'question' as const,
        item: q,
      })),
    ...conv.fileChanges
      .filter(f => f.status === 'proposed')
      .map(f => ({ ...decision, key: f.id, agentId: f.agent_id, what: 'change' as const, item: f })),
    ...conv.toolCalls
      .filter(asksSecret)
      .map(t => ({ ...decision, key: t.id, agentId: t.agent_id, what: 'secret' as const, item: t })),
    // (Only the newest turn's plan can still be approved.)
    ...(last?.plan?.status === 'proposed'
      ? [{ ...decision, key: last.id, agentId: null, what: 'plan' as const, item: last }]
      : []),
    // (A card with a file to take in is ready to take in; one whose files are all to copy by hand, or not taken, waits
    // only for a look and a Discard: a card to answer.)
    ...conv.merges
      .filter(m => m.status === 'pending' || keptToTake(m))
      .map(m => ({
        // (G55: a waiting branch's card is ready to merge whatever its files say - git decides)
        kind:
          (m.branch && m.taken?.waits) || m.files.some(f => f.state === 'ready')
            ? ('ready' as const)
            : ('decision' as const),
        key: m.id,
        agentId: m.agent_id,
        current: over,
        what: 'merge' as const,
        item: m,
      })),
  ]
  return rows.sort((a, b) => KINDS.indexOf(a.kind) - KINDS.indexOf(b.kind))
}

/** What the Lead answered for you while you were away and you have not said OK to (K-vekil-karar): its "Decided for you". */
export const decidedOf = (conv: ConvState): Question[] =>
  conv.questions.filter(q => q.status === 'answered' && q.lead_why != null && q.seen_at == null)

/** The commands of this chat run where Full auto's judge could not look (its record "unasked": no model, no room, no
 *  answer to go by, its record's `why` says which), not yet OK'd: what the Work page's Decided for you reads again for
 *  (one row a turn there). */
export const unaskedCommands = (conv: ConvState): Command[] =>
  conv.commands.filter(c => c.judged?.verdict === 'unasked' && !c.judged.seen)

// What a row of the list is, in the canvas's one line: one, and more than one.
const WORDS: Record<Exclude<Waiting['what'], 'question'>, [string, string]> = {
  change: ['change', 'changes'],
  secret: ['secret', 'secrets'],
  plan: ['plan', 'plans'],
  merge: ['card to copy from or discard', 'cards to copy from or discard'],
}

/** What can be answered now, in one line - "1 question · 1 command · 1 copy to take in" - as the canvas says it. */
export function waitingSummary(rows: Waiting[]): string {
  const said = new Map<string, [number, [string, string]]>()
  for (const row of rows.filter(one => one.current)) {
    const words: [string, string] =
      row.kind === 'ready'
        ? ['copy to take in', 'copies to take in']
        : row.what === 'question'
          ? ['question', 'questions']
          : WORDS[row.what]
    said.set(words[0], [(said.get(words[0])?.[0] ?? 0) + 1, words])
  }
  return [...said.values()].map(([n, [one, more]]) => `${n} ${n === 1 ? one : more}`).join(' · ')
}
