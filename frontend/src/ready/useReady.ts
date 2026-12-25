import { useMemo } from 'react'
import { waitCount } from '../board/waiting'
import { scopeOf, useApp } from '../state/store'
import { inScope, mergeItems, readyItems } from './ready'

/**
 * What stops the user in the open project's chats (`scopeOf`; every project's with All projects picked on Chats, or no
 * project open): the cards that are read - the open chat's, and the others' while Work or Chats is shown -, `merges`, all
 * work to take in among them (while its chat is at work it does not stop them yet), the chats
 * not read, with how many the Board counts in each, and `count`, all of them: the rail's number.
 */
export function useReady() {
  const conv = useApp(s => s.conv)
  const chats = useApp(s => s.readyChats)
  const everywhere = useApp(s => s.everywhere)
  const scope = useApp(scopeOf)
  return useMemo(() => {
    const open = conv?.conversation.id
    const read = [...(conv ? [conv] : []), ...Object.values(chats).filter(chat => chat.conversation.id !== open)]
    const shown = read.filter(chat => inScope(chat.conversation.project_id, scope))
    const items = readyItems(shown)
    const unread = (everywhere?.conversations ?? [])
      .filter(c => c.conversation_id !== open && !(c.conversation_id in chats) && inScope(c.project_id ?? null, scope))
      .map(c => ({ id: c.conversation_id, title: c.title, count: waitCount(c) }))
      .filter(c => c.count > 0)
    return { items, merges: mergeItems(shown), unread, count: unread.reduce((sum, c) => sum + c.count, items.length) }
  }, [conv, chats, everywhere, scope])
}
