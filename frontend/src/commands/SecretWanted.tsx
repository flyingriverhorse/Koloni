import { titleOf } from '../agents/agentStatus'
import { Key, X } from '@phosphor-icons/react'
import { useRef, useState } from 'react'
import { api, errorText } from '../api/client'
import type { ToolCall } from '../api/types'

function argsOf(call: ToolCall): { why?: unknown; name?: unknown } {
  try {
    return JSON.parse(call.arguments)
  } catch {
    return {}
  }
}

/**
 * An agent asks, saying why, for a secret its commands need by its variable's name (ask_secret, slice 91). The value is
 * sent once from here, for that turn's commands only, and is never shown again - nor told to the model.
 * `onSent`: told once it was given (true) or refused - never what was given.
 */
export function SecretWanted({
  call,
  who,
  onSent,
}: {
  call: ToolCall
  who: string
  onSent?: (given: boolean) => void
}) {
  // Uncontrolled: a controlled input would put the value in the page, as its value attribute.
  const field = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { name, why } = argsOf(call)

  async function send(give: boolean) {
    setBusy(true)
    setError(null)
    try {
      await api.post(`/tool-calls/${call.id}/secret`, { value: give ? (field.current?.value ?? '') : null })
      if (field.current) field.current.value = ''
      onSent?.(give)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="cmd-approval">
      <div className="kicker cmd-approval-kicker">Give a secret to its commands?</div>
      <div className="cmd-approval-where">
        {titleOf(who)} asks for <span className="mono">{String(name)}</span>
      </div>
      {typeof why === 'string' && <div className="cmd-approval-where">“{why}”</div>}
      {/* shortcut: no <form>, so nothing is submitted for a browser to offer to save; Chrome may still offer it - a text field drawn as dots (-webkit-text-security) if that is seen. */}
      <input
        ref={field}
        className="input mono"
        type="password"
        autoComplete="new-password"
        spellCheck={false}
        aria-label={`Value of ${String(name)}`}
        disabled={busy}
        onKeyDown={e => e.key === 'Enter' && void send(true)}
      />
      <div className="change-actions">
        <button type="button" className="btn btn-small btn-primary" disabled={busy} onClick={() => send(true)}>
          <Key size={13} />
          Give
        </button>
        <button type="button" className="btn btn-small" disabled={busy} onClick={() => send(false)}>
          <X size={13} />
          Reject
        </button>
      </div>
      <div className="muted cmd-approval-note">
        Only the commands KOLONİ runs for this message get it, in their environment. If a command prints it as it is, it
        is hidden; a command can still print it encoded, send it, or write it to a file. KOLONİ does not tell it to the
        model or keep it, and it is gone when the work on this message ends.
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}
