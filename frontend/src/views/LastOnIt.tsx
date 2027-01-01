import { X } from '@phosphor-icons/react'
import { titleOf } from '../agents/agentStatus'
import type { FileHistory } from '../api/types'
import { useApp } from '../state/store'
import { DID } from './changeGroups'
import { useAsked } from './reading'
import { clock } from './views'

/**
 * The last agents on a file (K-devir-4), as KOLONİ has them on record: each with the way to that agent - or, in another
 * chat, to that chat -, what it did and whether that is in the project.
 */
export function LastOnIt({
  projectId,
  path,
  stamp,
  onClose,
}: {
  projectId: string
  path: string
  stamp: string
  onClose(): void
}) {
  const { read, failed } = useAsked<FileHistory[] | null>(
    `/projects/${projectId}/file-history?path=${encodeURIComponent(path)}`,
    stamp,
  )
  const chat = useApp(s => s.conv?.conversation.id)
  const told = failed === undefined ? read : null
  if (told === undefined) return null
  return (
    <section className="viewer-history" aria-label="Its history">
      <header>
        <h3>Its history</h3>
        <button type="button" className="icon-btn" aria-label="Close its history" title="Close" onClick={onClose}>
          <X size={14} />
        </button>
      </header>
      {told?.length ? (
        <ul>
          {told.map(one => (
            <li key={`${one.agent_id} ${one.at}`}>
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
              <span className="muted">
                {DID[one.kind]}, {one.status === 'discarded' ? 'thrown away' : one.status}
                {one.conversation_id !== chat && `, in chat ${one.conversation_title}`}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">KOLONİ has nothing on record of it.</p>
      )}
    </section>
  )
}
