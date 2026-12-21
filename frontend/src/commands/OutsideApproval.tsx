import { Check, Checks, Key, X } from '@phosphor-icons/react'
import { useRef, useState } from 'react'
import { api, errorText } from '../api/client'
import type { ToolCall } from '../api/types'

/* 0.2.1's k-yol-kartsiz: KOLONİ's own file tools raise no card any more - each step outside the ordinary goes to Full
 * auto's judge. These cards are a CLI's own tools' (they ask KOLONİ first), and `ask_secret`'s. */
export type OutsideDecision = 'once' | 'folder' | 'reject'

const VERB: Record<string, string> = {
  read_file: 'read',
  list_dir: 'list',
  search: 'search in',
  write_file: 'change',
  edit_file: 'change',
  run_command: 'run a command that reaches',
}
/** The calls that only look: their card opens a folder to read in, never to change files. */
const READS = new Set(['read_file', 'list_dir', 'search'])
/** A card's title's verb (sample A: each title a question): what the call does there. */
const ask = (call: ToolCall) =>
  READS.has(call.name) ? 'Read' : call.name === 'run_command' ? 'Run a command' : 'Change'

function argsOf(call: ToolCall): { path?: unknown; cwd?: unknown; why?: unknown; name?: unknown } {
  try {
    return JSON.parse(call.arguments)
  } catch {
    return {}
  }
}

function pathOf(call: ToolCall): string {
  const args = argsOf(call)
  // (A command: the folder it runs in or names, where it really is.)
  const path = call.name === 'run_command' ? (call.outside_folder ?? args.cwd) : args.path
  return typeof path === 'string' ? path : ''
}

interface Props {
  call: ToolCall
  who: string
  onDecide: (decision: OutsideDecision) => Promise<void>
}

/** The user's word on a card: busy while it is sent, and why it could not be. */
function useDecide(onDecide: Props['onDecide']) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function decide(decision: OutsideDecision) {
    setBusy(true)
    setError(null)
    try {
      await onDecide(decision)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, decide }
}

/** Asks before a CLI's own tool opens a path outside the project and the folders it also works in, or a secret file. */
export function OutsideApproval(props: Props) {
  if (props.call.name === 'ask_secret') return <SecretWanted {...props} />
  return props.call.why_asked ? <SecretAsked {...props} /> : <PathAsked {...props} />
}

/** A secret file in the project (.env, a key) a CLI's own tool would open: only on your word, this once. The card says
 * why, in the backend's words. */
function SecretAsked({ call, who, onDecide }: Props) {
  const { busy, error, decide } = useDecide(onDecide)

  return (
    <div className="cmd-approval">
      <div className="kicker cmd-approval-kicker">{READS.has(call.name) ? 'Read' : 'Open'} a secret file?</div>
      <div className="cmd-approval-where">
        {who} wants to {VERB[call.name] ?? 'open'} <span className="mono">{call.outside_folder ?? pathOf(call)}</span>
      </div>
      <div className="cmd-approval-where">{call.why_asked}</div>
      <div className="change-actions">
        <button type="button" className="btn btn-small btn-primary" disabled={busy} onClick={() => decide('once')}>
          <Check size={13} />
          Allow once
        </button>
        <button type="button" className="btn btn-small" disabled={busy} onClick={() => decide('reject')}>
          <X size={13} />
          Reject
        </button>
      </div>
      <div className="muted cmd-approval-note">
        A CLI’s own tools ask you for a secret file every time, Full auto too. KOLONİ’s own file tools ask Full auto’s
        judge instead, and a command that names one is told to it as a fact. agy started to only read does not ask. A
        script that does not name the file can still read it, unless it runs in Copilot’s sandbox with secret files
        hidden (Settings › When you’re asked, under More).
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}

function PathAsked({ call, who, onDecide }: Props) {
  const { busy, error, decide } = useDecide(onDecide)
  const reads = READS.has(call.name)

  return (
    <div className="cmd-approval">
      <div className="kicker cmd-approval-kicker">{ask(call)} outside the project?</div>
      <div className="cmd-approval-where">
        {who} wants to {VERB[call.name] ?? 'open'} <span className="mono">{pathOf(call)}</span>, outside the project
      </div>
      <div className="change-actions">
        <button type="button" className="btn btn-small btn-primary" disabled={busy} onClick={() => decide('once')}>
          <Check size={13} />
          Allow once
        </button>
        {/* Where the path really leads: what the conversation would work in from now on. None for a folder not there yet. */}
        {call.outside_folder && (
          <button type="button" className="btn btn-small" disabled={busy} onClick={() => decide('folder')}>
            <Checks size={13} />
            {reads ? 'Allow reading this folder' : 'Allow changes in this folder'}:{' '}
            <span className="mono">{call.outside_folder}</span>
          </button>
        )}
        <button type="button" className="btn btn-small" disabled={busy} onClick={() => decide('reject')}>
          <X size={13} />
          Reject
        </button>
      </div>
      <div className="muted cmd-approval-note">
        {reads
          ? '“Allow reading this folder” lets this conversation read there from now on; a change there is still asked about.'
          : '“Allow changes in this folder” lets this conversation work there from now on, at its permission level.'}{' '}
        A CLI’s own tools ask you here for a path outside the project; KOLONİ’s own file tools ask Full auto’s judge
        instead. A secret file there is never opened.
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}

/**
 * An agent asks, saying why, for a secret its commands need by its variable's name (ask_secret, slice 91). The value is
 * sent once from here, for that turn's commands only, and is never shown again - nor told to the model.
 */
function SecretWanted({ call, who }: Props) {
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
        {who} asks for <span className="mono">{String(name)}</span>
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
        is hidden; a command you approve can still print it encoded, send it, or write it to a file. KOLONİ does not
        tell it to the model or keep it, and it is gone when the work on this message ends.
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}
