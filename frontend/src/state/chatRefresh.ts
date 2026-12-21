/**
 * What a reload and the board's event batching need, beside the main store (`state/store.ts` is at its size limit).
 */
import type { ListedConversation } from '../api/types'

let boardTimer: ReturnType<typeof setTimeout> | undefined
let boardDirty = false

/** Forget a batch waiting to fire. */
export function clearBoardBatch() {
  clearTimeout(boardTimer)
  boardTimer = undefined
  boardDirty = false
}

/** A board read began: a change that came before it is answered by it. */
export function boardReadBegan() {
  boardDirty = false
}

/** Read immediately, then at most once per 100 ms while changes keep arriving. */
export function refreshBoardOnEvent(read: () => void) {
  if (boardTimer !== undefined) {
    boardDirty = true
    return
  }
  read()
  boardTimer = setTimeout(() => {
    boardTimer = undefined
    if (boardDirty) refreshBoardOnEvent(read)
  }, 100)
}

/** Only a reload resumes this browser history entry. A fresh visit opens the newest active chat. */
export function initialChat(conversations: ListedConversation[]) {
  const navigation = globalThis.performance?.getEntriesByType?.('navigation')[0] as
    PerformanceNavigationTiming | undefined
  if (navigation?.type === 'reload') {
    const id = history.state?.chat
    const saved = conversations.find(c => c.id === id && !c.archived_at)
    if (saved) return saved
  }
  return conversations.find(c => !c.archived_at)
}
