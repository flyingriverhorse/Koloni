import type { Board } from '../api/types'
import { waitCount } from '../board/waiting'

/** The other chats the Board says waits for you (not `open`), each with what of its row says so. */
export const waitingRows = (chats: Board['conversations'], open: string | undefined) =>
  new Map(
    chats
      .filter(c => c.conversation_id !== open && (waitCount(c) > 0 || c.merges_pending > 0))
      .map(c => [
        c.conversation_id,
        JSON.stringify([
          c.merges_pending,
          [c.turn?.id, c.turn?.status, c.turn?.plan_waits],
          c.agents.map(a => [a.id, a.status, a.changes_to_approve, a.questions]),
        ]),
      ]),
  )

const newLine = () => ({ free: 3, waiting: [] as (() => void)[] })
let line = newLine()

/** A read of such a chat, in its turn: three at a time, of the six requests a browser sends at once - a chat clicked
 *  meanwhile is read beside them, not after them all (K67). */
export async function inLine(read: () => Promise<void>) {
  const mine = line
  if (mine.free > 0) mine.free -= 1
  else await new Promise<void>(go => mine.waiting.push(go))
  try {
    await read()
  } finally {
    const next = mine.waiting.shift()
    if (next) next()
    else mine.free += 1
  }
}

/** Tests only. */
export function forgetLine() {
  line = newLine()
}
