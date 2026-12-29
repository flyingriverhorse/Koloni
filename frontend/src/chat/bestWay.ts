const WISH = /^\/best(?=\s|$)\s*(\S*)/i

/**
 * The user's wish a message asks for, read from what they typed: `/best` (any case) at its start, and a whole number
 * right after it as their own number. Null: no such command. The message itself is sent as typed.
 */
export function bestArgs(text: string): { most: number | null } | null {
  const found = WISH.exec(text.trim())
  return found && { most: /^\d+$/.test(found[1]) ? Number(found[1]) : null }
}

/**
 * Why such a message is not sent, said over the box: a number outside 2 to 5, or above Settings' number
 * (`most`; null: Settings not read yet - the server holds it), or no task after the command and its number (`files`: a
 * file added says what to do). Null: it may be sent - or no such command.
 */
export function bestWrong(text: string, most: number | null, files = 0): string | null {
  const wish = bestArgs(text)
  if (!wish) return null
  if (wish.most !== null && (wish.most < 2 || wish.most > 5)) return `/best takes 2 to 5 - not ${wish.most}`
  if (wish.most !== null && most !== null && wish.most > most)
    return `You asked for ${wish.most}: Settings › Limits and money allows ${most} - change it there`
  const [, word] = WISH.exec(text.trim()) ?? []
  const task = text
    .trim()
    .replace(WISH, wish.most === null ? word : '')
    .trim()
  return task || files ? null : 'Write the task after /best'
}
