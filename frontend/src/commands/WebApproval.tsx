import { Check, Checks, X } from '@phosphor-icons/react'
import { useState } from 'react'
import { errorText } from '../api/client'
import type { ToolCall, WebRequest } from '../api/types'
import { CardMore } from '../shell/CardMore'
/** A web request's card's answer: once, always (its host or site on the chat's list), or no. */
export type WebDecision = 'once' | 'always' | 'reject'

interface Props {
  request: WebRequest
  /** The call that asks for it: its recorded arguments hold the body that would leave. */
  call?: ToolCall
  /** Asked for an expert, whose every search is asked (K-uzman): no "always" is offered. */
  expert?: boolean
  onDecide: (decision: WebDecision) => Promise<void>
}

/** K-tarayici-disari A2: what each action on a site's page asks. */
const ACTS: Partial<Record<WebRequest['kind'], string>> = {
  form: 'Send this form?',
  password: 'Type into a password field?',
  sign: 'Click this?',
  field: 'Type into this field?',
}

/** One text argument of the call that asks (the body a request would send, a page read's question), as its
 *  record has it; null without one. */
function argOf(call: ToolCall | undefined, name: 'body' | 'question'): string | null {
  try {
    const value = (JSON.parse(call?.arguments ?? '{}') as Record<string, unknown>)[name]
    return typeof value === 'string' && value ? value : null
  } catch {
    return null
  }
}

/** k-web-cli: a page read (`read_page`) is asked as a GET is - with its question, and who may read it. */
function questionOf(call: ToolCall | undefined) {
  const question = call?.name === 'read_page' ? argOf(call, 'question') : null
  return (
    question !== null && (
      <>
        <pre className="mono cmd-approval-command" aria-label="The question it asks">
          {question}
        </pre>
        {/* (Which one reads is not on the card's record: who may, and what Copilot's read costs.) */}
        <div className="muted cmd-approval-note">
          Read by a CLI you set up - Claude Code, Codex or GitHub Copilot CLI - on your plan: the address and this
          question go to it (where it is Copilot, the read is one premium request). Where none can read it, KOLONİ
          fetches the page itself.
        </div>
      </>
    )
  )
}

/** Where a search or a request goes: a search's query leaves this machine; a request's host, its headers (no values) and its body's size. */
function whereOf(request: WebRequest, search: boolean) {
  return (
    <div className="cmd-approval-where">
      {search ? (
        <span className="mono muted">The query leaves this machine.</span>
      ) : (
        <>
          <span className="tag">{request.host}</span>
          {request.headers.map(name => (
            <span key={name} className="mono muted">
              {name}: ***
            </span>
          ))}
          {request.body_chars !== null && (
            <span className="mono muted">with a body of {request.body_chars} characters</span>
          )}
        </>
      )}
    </div>
  )
}

/** Why no "always" is offered: what is asked every time. */
const everyTime = (request: WebRequest, search: boolean) =>
  search
    ? 'An expert’s search is asked every time.'
    : `A ${request.method}${request.method === 'GET' ? ' with a body or headers of its own' : ''} is asked every time.`

/**
 * Asks before a web search or an HTTP request leaves this machine: what goes out and where,
 * and whether to remember the answer. The address and the body are shown as they will be
 * sent; header values are never shown - they are kept nowhere.
 */
export function WebApproval({ request, call, expert = false, onDecide }: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const search = request.kind === 'search'
  const body = search ? null : argOf(call, 'body')
  // Only searching, and GET from one place, can be allowed for the conversation. A host
  // alone is that host over https on its usual port; anything else is written in full.
  // A GET with a body or headers of the agent's own is covered by no rule: none is offered.
  const bare = request.headers.length === 0 && request.body_chars === null
  const always = search
    ? expert
      ? null
      : 'Always allow searching in this conversation'
    : request.method === 'GET' && bare && request.host
      ? `Always allow GET to ${request.host}`
      : null
  const place = request.host?.includes('://') ? request.host : `https://${request.host}`

  async function decide(decision: WebDecision) {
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

  /** What the agent's browser would do on a site's page: once or not at all. */
  const actCard = (act: string) => (
    <div className="cmd-approval">
      <div className="kicker cmd-approval-kicker">{act}</div>
      {/* (The site apart: the page's own words, which it chooses, are only in what is quoted.) */}
      <div className="cmd-approval-where">{request.host && <span className="tag">{request.host}</span>}</div>
      <pre className="mono cmd-approval-command">{request.target}</pre>
      <div className="muted cmd-approval-note">
        Sending a form, a password, a sign-in or a payment on a site is asked every time, Full auto too.
      </div>
      <div className="change-actions">
        <button type="button" className="btn btn-small btn-primary" disabled={busy} onClick={() => decide('once')}>
          <Check size={13} />
          Yes, this once
        </button>
        <button type="button" className="btn btn-small" disabled={busy} onClick={() => decide('reject')}>
          <X size={13} />
          Reject
        </button>
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )

  /** A site to open: this time, for good, or not. */
  const pageCard = () => (
    <div className="cmd-approval">
      <div className="kicker cmd-approval-kicker">Open this site?</div>
      <pre className="mono cmd-approval-command">{request.target}</pre>
      <div className="cmd-approval-where">
        <span className="tag">{request.host}</span>
      </div>
      <div className="muted cmd-approval-note">
        The agent’s own browser opens it, with an empty profile: none of your sign-ins. “Allow this site” lets every
        chat of this project open it without asking, unless you mark it Ask first.
      </div>
      <div className="change-actions">
        <button type="button" className="btn btn-small btn-primary" disabled={busy} onClick={() => decide('once')}>
          <Check size={13} />
          This time
        </button>
        <button type="button" className="btn btn-small" disabled={busy} onClick={() => decide('always')}>
          <Checks size={13} />
          Allow this site
        </button>
        <button type="button" className="btn btn-small" disabled={busy} onClick={() => decide('reject')}>
          <X size={13} />
          Reject
        </button>
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )

  /** A search or an HTTP request: what goes out and where, and whether to remember the answer. */
  const requestCard = () => (
    <div className="cmd-approval">
      <div className="kicker cmd-approval-kicker">{search ? 'Search the web?' : 'Make this request?'}</div>
      <pre className="mono cmd-approval-command">{search ? request.target : `${request.method} ${request.target}`}</pre>
      {questionOf(call)}
      {whereOf(request, search)}
      {body !== null && (
        <pre className="mono cmd-approval-command" aria-label="The body it sends">
          {body}
        </pre>
      )}
      {!search && (
        <div className="muted cmd-approval-note">
          Anything written in the address or the body is sent as it is, and kept in the record, except values of fields
          named like a secret.
        </div>
      )}
      <div className="change-actions">
        <button type="button" className="btn btn-small btn-primary" disabled={busy} onClick={() => decide('once')}>
          <Check size={13} />
          {search ? 'Search once' : 'Send once'}
        </button>
        {always && (
          <button type="button" className="btn btn-small" disabled={busy} onClick={() => decide('always')}>
            <Checks size={13} />
            {always}
          </button>
        )}
        <button type="button" className="btn btn-small" disabled={busy} onClick={() => decide('reject')}>
          <X size={13} />
          Reject
        </button>
      </div>
      {!always && <CardMore>{everyTime(request, search)}</CardMore>}
      {always && !search && (
        <div className="muted cmd-approval-note">“Always” is for GET to {place} only: this scheme, host and port.</div>
      )}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )

  // K-tarayici-disari A2: what the agent's browser would do on a site's page - asked every time.
  const act = ACTS[request.kind]
  if (act) return actCard(act)

  // K-tarayici-disari: a site the agent's own browser would open.
  if (request.kind === 'page') return pageCard()

  return requestCard()
}
