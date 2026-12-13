import type { ChatTeam, ChatTeamState } from '../api/types'

/** The entry a message's Candidates hold on their turn (`Run.teams`): app/teams/candidates_chat.py CANDIDATES_TEAM. */
export const CANDIDATES_TEAM = 'koloni-candidates'
/** The Evolve wish's target, as the server sets it (app/agent/chat_candidates.py TARGET). */
export const EVOLVE_TARGET = 80

export interface CandidatesWish {
  kind: 'candidates' | 'evolve'
  most: number | null
}

const WISH = /^\/(candidates|evolve)(?=\s|$)\s*(\S*)/i

/**
 * The user's wish a message asks for, read from what they typed: `/candidates` or `/evolve` (any case) at its start, and
 * a whole number right after it as their own number. Null: no such command. The message itself is sent as typed.
 */
export function candidatesArgs(text: string): CandidatesWish | null {
  const found = WISH.exec(text.trim())
  if (!found) return null
  const kind = found[1].toLowerCase() as CandidatesWish['kind']
  return { kind, most: /^\d+$/.test(found[2]) ? Number(found[2]) : null }
}

/**
 * Why such a message is not sent, said over the box: a number outside 2 to 5, or above Settings' Candidates at most
 * (`most`; null: Settings not read yet - the server holds it), or no task after the command and its number (`files`: a
 * file added says what to do). Null: it may be sent - or no such command.
 */
export function candidatesWrong(text: string, most: number | null, files = 0): string | null {
  const wish = candidatesArgs(text)
  if (!wish) return null
  if (wish.most !== null && (wish.most < 2 || wish.most > 5)) return `/${wish.kind} takes 2 to 5 - not ${wish.most}`
  if (wish.most !== null && most !== null && wish.most > most)
    return `You asked for ${wish.most}: Settings › Limits and money allows ${most} - change it there`
  const [, , word] = WISH.exec(text.trim()) ?? []
  const task = text
    .trim()
    .replace(WISH, wish.most === null ? word : '')
    .trim()
  return task || files ? null : `Write the task after /${wish.kind}`
}

/**
 * A turn's Candidates while they work: its entry (one waiting, or ended - taken in, stopped - is not drawn), or - in a
 * chat run by its leads, where they run on the row of the role's team - that row, running the wish's step (its recipe
 * named as the entry's team: "Candidates" or "Evolve"); null: none.
 * shortcut: another row of the same turn running a recipe of the user's named "Candidates" or "Evolve" is taken the
 * same way; mark the row the server put them on if that is met.
 */
export function candidatesOf(teams: ChatTeam[] | null | undefined) {
  const rows = (teams ?? []).filter((row): row is ChatTeam & { state: ChatTeamState } => !!row.state)
  const entry = rows.find(row => row.team_id === CANDIDATES_TEAM)
  if (!entry) return null
  if (entry.state.status === 'running') return entry
  return rows.find(row => row.state.status === 'running' && row.state.recipe === entry.state.team) ?? null
}

/**
 * The line over the box while they work: "Candidates · 3 × Coder" ("Candidates · Web app · 2 × Coder" on a team's row);
 * Evolve's with its round, its best so far and its target - "Evolve · 3 × Coder · Round 2 of 4 · best 71 · target 80"
 * ("Round 2" where a turn kept no total).
 */
export function candidatesLine(state: ChatTeamState): string {
  const step = state.steps[0]
  const [role, many] = Object.entries(step?.draws ?? {})[0] ?? []
  return [
    ...(state.recipe && state.recipe !== state.team ? [state.recipe] : []),
    state.team,
    ...(role ? [`${many} × ${role}`] : []),
    ...(state.recipe === 'Evolve' ? evolveParts(step) : []),
  ].join(' · ')
}

/** An Evolve's round (of its rounds in all, where kept), its best so far and its target. */
function evolveParts(step: ChatTeamState['steps'][number] | undefined): string[] {
  return [
    ...(step ? [`Round ${(step.round ?? 0) + 1}${step.rounds ? ` of ${step.rounds}` : ''}`] : []),
    // (Whose number, as the server says it - "best 71 by the Judge"; a row from before: the number.)
    ...(step?.best != null ? [`best ${step.best_said ?? step.best}`] : []),
    `target ${EVOLVE_TARGET}`,
  ]
}
