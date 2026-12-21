import { X } from '@phosphor-icons/react'
import { useCallback, useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { ChatRules } from '../api/types'
import { webRule } from './AllowList'

/**
 * The Project page › Runs without asking (0.1.11; This project's When you’re asked before, tek-ev): each chat's web rules, by the chat's
 * title, each removed here as it was in the chat. (The old "Always run" commands went in 0.2.1.) The open chat is listed even with none.
 * (No host is added here since 0.2.1: a bare GET goes without asking, and anything that sends is judged.)
 */
export function ProjectRules({
  projectId,
  chat,
  sites = 0,
}: {
  projectId: string
  chat?: { id: string; title: string }
  sites?: number
}) {
  const [chats, setChats] = useState<ChatRules[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const read = useCallback(
    () => api.get<ChatRules[]>(`/projects/${projectId}/allowed`).then(setChats, err => setError(errorText(err))),
    [projectId],
  )
  useEffect(() => void read(), [read])

  async function act(work: Promise<unknown>) {
    setError(null)
    try {
      await work
    } catch (err) {
      setError(errorText(err))
    }
    await read()
  }
  const listed =
    chats && chat && !chats.some(c => c.conversation_id === chat.id)
      ? [{ conversation_id: chat.id, title: chat.title, web: [] }, ...chats]
      : chats
  return (
    <section aria-label="Requests by chat" className="field">
      <h4>Requests, by chat</h4>
      {listed?.length === 0 && <p className="muted">None.</p>}
      {listed?.map(rules => (
        <div key={rules.conversation_id} role="group" aria-label={rules.title} className="rules-chat">
          {/* (Counted as the chat's own link counts them: its requests, and the project's sites.) */}
          <div className="kicker">
            {rules.title} · {rules.web.length + sites} run without asking
          </div>
          {rules.web.map(rule => (
            <div key={rule.id} className="allow-list-rule">
              <span className="mono">{webRule(rule)}</span>
              <button
                type="button"
                className="icon-btn"
                aria-label={`Remove rule ${webRule(rule)}`}
                onClick={() => void act(api.delete(`/allowed-web/${rule.id}`))}
              >
                <X size={12} />
              </button>
            </div>
          ))}
        </div>
      ))}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </section>
  )
}
