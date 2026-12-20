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
