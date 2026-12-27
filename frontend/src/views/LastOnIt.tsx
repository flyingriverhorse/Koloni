import { useEffect, useState } from 'react'
import { titleOf } from '../agents/agentStatus'
import { api } from '../api/client'
import type { FileHistory } from '../api/types'
import { useApp } from '../state/store'
import { LETTER, clock } from './views'

/**
 * The last agents on this file (K-devir-4), one quiet line: each a link to that agent - or, in another chat, to that chat -
 * with what it did and whether that is in the project. Nothing where KOLONİ has nothing on record; read once a stamp, as the
 * diff is.
 */
export function LastOnIt({ projectId, path, stamp }: { projectId: string; path: string; stamp: string }) {
  const [told, setTold] = useState<FileHistory[] | null>(null)
  const chat = useApp(s => s.conv?.conversation.id)
  useEffect(() => {
    // (not before git answered the first time: the stamp is '' till then and comes once the window is open - else twice)
    if (!stamp) return
    let gone = false
    api.get<FileHistory[] | null>(`/projects/${projectId}/file-history?path=${encodeURIComponent(path)}`).then(
      found => !gone && setTold(Array.isArray(found) ? found : null),
      () => !gone && setTold(null),
    )
    return () => {
      gone = true
    }
  }, [projectId, path, stamp])
  if (!told) return null
  return (
    <div className="view-last-on">
      <p className="muted">
        Last on this file:{' '}
        {told.map((one, i) => (
          <span key={`${one.agent_id} ${one.at}`}>
            {i > 0 && ' · '}
            <button
              type="button"
              className="link-btn"
              onClick={() =>
                one.conversation_id === chat
                  ? useApp.getState().select(`agent:${one.agent_id}`)
                  : void useApp.getState().openConversation(one.conversation_id)
              }
            >
              {titleOf(one.agent_name || one.agent_role)} {clock(one.at)}
            </button>
            {one.conversation_id !== chat && ` in chat ${one.conversation_title}`} ({LETTER[one.kind][2]}, {one.status})
          </span>
        ))}
      </p>
    </div>
  )
}
