import { useEffect } from 'react'
import { api } from './client'

/**
 * herdr's rule (28 Nov 2026): a desktop notice is shown only where nobody looks at the chat. This page says, for the
 * chat it has open, whether it is on screen now: its view shown (not another page of KOLONİ's over it), its tab seen,
 * its window not elsewhere - as its event stream opens (`openEvents`), and again on each change.
 */

/** This page's own id, for as long as it is open: its stream and its word go together. */
export const CLIENT = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`

/** The chat shown on screen now, if any (`useLooking`). */
let shown: string | null = null

/** Whether the tab is seen and the window has the focus - a frame of the page's own holding it counts. */
const seen = () => typeof document === 'undefined' || (!document.hidden && document.hasFocus())

/** Whether this page has the chat `conversationId` on screen now. */
export const lookingAt = (conversationId: string) => shown === conversationId && seen()

/** What this page said last is on its way: the next word waits for it (`tell`). */
let sending: Promise<unknown> = Promise.resolve()

/** One word at a time, in order: the server keeps the last to arrive, so a slow "on screen" sent first must not land after the "not on screen" sent after it - the chat would count as seen. */
function tell(conversationId: string, looking: boolean) {
  // (caught on the chain: a word that fails, even before it is sent, never stops the words after it - nor one that
  // never gets an answer: given up after 5 s, as `takes` gives up its look)
  const body = { client: CLIENT, looking }
  sending = sending
    .then(() => api.post(`/conversations/${conversationId}/looking`, body, AbortSignal.timeout(5000)))
    .catch(() => {})
}

/** For the tests, whose files share this module (isolate: false): no word of an earlier file is still on its way. */
export function resetLookingForTests() {
  sending = Promise.resolve()
  shown = null
}

/** As the chat's stream opens: said again, the server's own record of it is new - "not on screen" too, as the page may have left the chat while its stream opened as on screen. */
export function streamOpened(conversationId: string) {
  tell(conversationId, lookingAt(conversationId))
}

/** Says whether the chat shown (`conversationId`; null: none, another page is) is looked at, on each change. */
export function useLooking(conversationId: string | null) {
  useEffect(() => {
    shown = conversationId
    if (!conversationId) return
    let last: boolean | null = null
    const say = () => {
      const now = lookingAt(conversationId)
      if (now !== last) tell(conversationId, (last = now))
    }
    // (A blur may be the focus going into a frame of the page - the Workspace's preview: looked at again after it.)
    const later = () => setTimeout(say, 0)
    say()
    document.addEventListener('visibilitychange', say)
    window.addEventListener('focus', say)
    window.addEventListener('blur', later)
    return () => {
      document.removeEventListener('visibilitychange', say)
      window.removeEventListener('focus', say)
      window.removeEventListener('blur', later)
      if (shown === conversationId) shown = null
      if (last) tell(conversationId, false)
    }
  }, [conversationId])
}
