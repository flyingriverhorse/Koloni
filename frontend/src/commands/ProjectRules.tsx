import { X } from '@phosphor-icons/react'
import { useCallback, useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { ChatRules } from '../api/types'
import { webRule } from './AllowList'

/**
 * The Project page › Runs without asking (0.1.11; This project's When you’re asked before, tek-ev): each chat's web rules, by the chat's
 * title, each removed here as it was in the chat. (The old "Always run" commands went in 0.2.1.) The open chat is listed even with none, so a host can be allowed for it.
 * No <form>: it sits in the Project page's own form, so Enter and the button add the host and never send the settings.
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
  const [hosts, setHosts] = useState<Record<string, string>>({})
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
  const allow = (id: string) => {
    const host = (hosts[id] ?? '').trim()
    if (!host) return
    void act(api.post(`/conversations/${id}/allowed-web`, { host }).then(() => setHosts(was => ({ ...was, [id]: '' }))))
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
          <div className="allow-list-rule">
            <input
              className="input mono"
              aria-label={`Allow GET to a host in ${rules.title}`}
              placeholder="Allow GET to a host…"
              value={hosts[rules.conversation_id] ?? ''}
              maxLength={500}
              onChange={e => setHosts(was => ({ ...was, [rules.conversation_id]: e.target.value }))}
              onKeyDown={e => {
                if (e.key !== 'Enter') return
                e.preventDefault()
                allow(rules.conversation_id)
              }}
            />
            <button
              type="button"
              className="btn btn-small"
              disabled={!hosts[rules.conversation_id]?.trim()}
              onClick={() => allow(rules.conversation_id)}
            >
              Allow
            </button>
          </div>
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
