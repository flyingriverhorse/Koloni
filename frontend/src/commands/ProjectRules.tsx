import { X } from '@phosphor-icons/react'
import { useCallback, useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { ChatRules } from '../api/types'
import { webRule } from './AllowList'

/**
 * The Project page › Runs without asking (0.1.11; This project's When you’re asked before, tek-ev): each chat's "Always run" commands and web rules, by the chat's
 * title, each removed here as it was in the chat. The open chat is listed even with none. (No host is added here since
 * 0.2.1: a bare GET goes without asking, and anything that sends is judged.)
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
      ? [{ conversation_id: chat.id, title: chat.title, commands: [], web: [] }, ...chats]
      : chats
  return (
    <section aria-label="Commands and requests by chat" className="field">
      <h4>Commands and requests, by chat</h4>
      {listed?.length === 0 && (
        <p className="muted">
          None. No card makes a rule any more: these are rules from before, and can only be removed.
        </p>
      )}
      {listed?.map(rules => (
        <div key={rules.conversation_id} role="group" aria-label={rules.title} className="rules-chat">
          {/* (Counted as the chat's own link counts them: its commands and requests, and the project's sites.) */}
          <div className="kicker">
            {rules.title} · {rules.commands.length + rules.web.length + sites} run without asking
          </div>
          {[
            ...rules.commands.map(rule => ({
              id: rule.id,
              text: rule.prefix,
              danger: rule.danger,
              remove: `/allowed-commands/${rule.id}`,
            })),
            ...rules.web.map(rule => ({
              id: rule.id,
              text: webRule(rule),
              danger: '',
              remove: `/allowed-web/${rule.id}`,
            })),
          ].map(rule => (
            <div key={rule.id} className="allow-list-rule">
              <span className="mono">{rule.text}</span>
              {/* (A rule kept from before slice 90 for a command that is asked every time now.) */}
              {rule.danger && (
                <span className="muted" title={rule.danger}>
                  covers nothing now - it deletes or names a secret
                </span>
              )}
              <button
                type="button"
                className="icon-btn"
                aria-label={`Remove rule ${rule.text}`}
                onClick={() => void act(api.delete(rule.remove))}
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
