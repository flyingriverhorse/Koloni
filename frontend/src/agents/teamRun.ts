import type { Question } from '../api/types'

// Teams and recipes are gone (0.2.1): what is left here reads an old chat's stored cards, and colours who talked.

/** The text KOLONİ's card started with where an old chat's recipes met (app/agent.py READY_FOR_YOU, before 0.2.0). */
export const READY_FOR_YOU = 'Ready for you'
/** How a question of a ☾ Away job (before 0.2.0) parked for the morning ended: that list is gone. */
export const PARKED_ENDED = 'not answered: it waited for a ☾ Away morning - ask again in a new message'
/** The Orchestrator's own question you did not answer in Settings' minutes (k-soru-2): it went on. */
export const WENT_ON = 'went on without your answer - the Orchestrator decided: see its answer'
/** That card's title as shown (sample A): "Ready for you" is left to the panel; the card is still known by its prefix. */
export const TEAMS_READY = "Teams' work is ready"
/** KOLONİ's own Ready for you card: KOLONİ's (`leave`), and by its prefix - an agent's question that starts so is the agent's. */
export const isReadyCard = (q: Pick<Question, 'question' | 'leave'>) => q.leave && q.question.startsWith(READY_FOR_YOU)
/** A question's text as shown: KOLONİ's Ready for you card under its own title, its prefix left out. */
export const shownQuestion = (q: Pick<Question, 'question' | 'leave'>) =>
  isReadyCard(q) ? `${TEAMS_READY}${q.question.slice(READY_FOR_YOU.length)}` : q.question
/** KOLONİ's options shown in the one word for no (a leave for a tool says "Deny"); sent as they are. An agent's stand as it wrote them. */
export const shownOption = (option: string, leave: boolean) => (leave && option === 'Deny' ? 'Reject' : option)

// Who talked with whom on a canvas: saturated, a talk line dotted; no red or amber (findings and the accent), each next
// one far from those before it.
const TALK_HUES = [205, 135, 295, 170, 330, 250]

/**
 * A colour for each pair of agents that talked on one canvas (`pairs`: sorted ids joined), in turn from TALK_HUES: two
 * pairs are far apart. shortcut: past six pairs colours repeat (who is on the 💬's hover).
 */
export const talkColours = (pairs: string[]): Map<string, string> =>
  new Map(
    [...pairs]
      .sort((a, b) => a.localeCompare(b))
      .map((pair, at) => [pair, `hsl(${TALK_HUES[at % TALK_HUES.length]} 65% 48%)`]),
  )
