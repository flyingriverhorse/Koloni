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

/** Why such a message is not sent: a number outside 2 to 5, or above Settings' Candidates at most (`most`); null: it is. */
export function candidatesWrong(wish: CandidatesWish | null, most: number): string | null {
  if (wish?.most == null) return null
  if (wish.most < 2 || wish.most > 5) return `/${wish.kind} takes 2 to 5 - not ${wish.most}`
  return wish.most > most
    ? `You asked for ${wish.most}: Settings › Limits and money allows ${most} - change it there`
    : null
}

/** A turn's Candidates entry, once its step is opened (a waiting one is not drawn); null: none. */
export const candidatesOf = (teams: ChatTeam[] | null | undefined) =>
  (teams ?? []).find(
    (row): row is ChatTeam & { state: ChatTeamState } =>
      row.team_id === CANDIDATES_TEAM && !!row.state && row.state.status !== 'waiting',
  ) ?? null

/**
 * The line over the box while they work: "Candidates · 3 × Coder"; Evolve's with its round, its best so far and its
 * target - "Evolve · 3 × Coder · Round 2 · best 71 · target 80".
 */
export function candidatesLine(state: ChatTeamState): string {
  const step = state.steps[0]
  const [role, many] = Object.entries(step?.draws ?? {})[0] ?? []
  const evolve = state.team === 'Evolve'
  return [
    state.team,
    ...(role ? [`${many} × ${role}`] : []),
    ...(evolve && step ? [`Round ${(step.round ?? 0) + 1}`] : []),
    ...(evolve && step?.best != null ? [`best ${step.best}`] : []),
    ...(evolve ? [`target ${EVOLVE_TARGET}`] : []),
  ].join(' · ')
}
