import type { ChatTeam, ChatTeamState } from '../api/types'

/** The entry a message's Candidates hold on their turn (`Run.teams`): app/teams/candidates_chat.py CANDIDATES_TEAM. */
export const CANDIDATES_TEAM = 'koloni-candidates'
/** The Evolve wish's target, as the server sets it (candidates_chat.EVOLVE_TARGET). */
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

/** A turn's Candidates entry while they work (one waiting, or ended - taken in, stopped - is not drawn); null: none. */
export const candidatesOf = (teams: ChatTeam[] | null | undefined) =>
  (teams ?? []).find(
    (row): row is ChatTeam & { state: ChatTeamState } =>
      row.team_id === CANDIDATES_TEAM && row.state?.status === 'running',
  ) ?? null

/**
 * The line over the box while they work: "Candidates · 3 × Coder"; Evolve's with its round, its best so far and its
 * target - "Evolve · 3 × Coder · Round 2 of 4 · best 71 · target 80" ("Round 2" where a turn kept no total).
 */
export function candidatesLine(state: ChatTeamState): string {
  const step = state.steps[0]
  const [role, many] = Object.entries(step?.draws ?? {})[0] ?? []
  const evolve = state.team === 'Evolve'
  return [
    state.team,
    ...(role ? [`${many} × ${role}`] : []),
    ...(evolve && step ? [`Round ${(step.round ?? 0) + 1}${step.rounds ? ` of ${step.rounds}` : ''}`] : []),
    ...(evolve && step?.best != null ? [`best ${step.best}`] : []),
    ...(evolve ? [`target ${EVOLVE_TARGET}`] : []),
  ].join(' · ')
}

/**
 * A chat's teams run by their leads (two teams or more, a lead on), by name - their candidates are a lead's to open,
 * which is not here yet (as the server's `candidates_chat.led`); none in a chat with no teams.
 */
export function ledTeams(
  conversation: { teams_mode: string; teams: { team_id: string }[] },
  teams: { id: string; name: string; lead_on: boolean }[],
): string[] {
  if (conversation.teams_mode === 'none' || conversation.teams.length < 2) return []
  return conversation.teams.flatMap(row =>
    teams.filter(team => team.id === row.team_id && team.lead_on).map(t => t.name),
  )
}
