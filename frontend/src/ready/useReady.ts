import { useMemo } from 'react'
import { scopeOf, useApp } from '../state/store'
import { inScope, readyItems } from './ready'

/**
 * Ready for you's rows, from what the store holds: one list for the rail, the panel, the page and the chat's line - the
 * open project's chats' (`scopeOf`; every project's with All projects picked on Chats, or no project open).
 */
export function useReady() {
  const conv = useApp(s => s.conv)
  const chats = useApp(s => s.readyChats)
  const projectId = useApp(s => s.projectId)
  const backlog = useApp(s => s.backlog)
  const memory = useApp(s => s.memory)
  const scope = useApp(scopeOf)
  return useMemo(
    () =>
      readyItems({ conv, chats, projectId, backlog, memory }).filter(
        item => item.what !== 'card' || inScope(item.state.conversation.project_id, scope),
      ),
    [conv, chats, projectId, backlog, memory, scope],
  )
}
