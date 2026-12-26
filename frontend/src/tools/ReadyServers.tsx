import { type FormEvent, type ReactNode, useState } from 'react'
import { flushSync } from 'react-dom'
import { errorText } from '../api/client'
import type { McpServer, NewMcpServer } from '../api/types'
import { FlowerHead } from './Flower'
import { freeName, READY, type Ready, readyOf, titleOfServer } from './ready'
import { WhatElse } from './WhatElse'

const saysWord = (ready: Ready, wanted: string) =>
  `${ready.want}\n${ready.title}\n${ready.line}`.toLowerCase().includes(wanted)

/** The value a ready server needs, asked for in its place. Kept out of the page's markup: the field is not controlled. */
function AskFor({
  ready,
  busy,
  onAdd,
  onCancel,
}: {
  ready: Ready
  busy: boolean
  onAdd: (value: string) => void
  onCancel: () => void
}) {
  const [typed, setTyped] = useState(false)
  const ask = ready.ask!
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const value = String(new FormData(event.currentTarget).get('value') ?? '').trim()
    if (value) onAdd(value)
  }
  return (
    <form className="ready-ask" onSubmit={submit}>
      <label htmlFor="ready-value">{ask.label}</label>
      <div className="ready-ask-row">
        <input
          id="ready-value"
          name="value"
          className="input mono"
          type="password"
          autoComplete="off"
          autoFocus
          placeholder={ask.placeholder}
          aria-describedby="ready-value-notes"
          onChange={event => setTyped(event.target.value.trim() !== '')}
        />
        <button type="submit" className="btn btn-primary" disabled={busy || !typed}>
          Add
        </button>
        <button type="button" className="btn" onClick={onCancel}>
          Cancel
        </button>
      </div>
      <div id="ready-value-notes" className="ready-ask-notes">
        {ask.care && <p className="ready-care">{ask.care}</p>}
        {ask.where && (
          <p>
            {ask.where.href ? (
              <a href={ask.where.href} target="_blank" rel="noreferrer noopener">
                {ask.where.text}
              </a>
            ) : (
              ask.where.text
            )}
          </p>
        )}
        {ask.notes?.map(note => (
          <p key={note}>{note}</p>
        ))}
        <p>
          It is kept in plain text in KOLONİ’s database on this computer, given to this server alone and never shown
          again.
        </p>
      </div>
    </form>
  )
}

/**
 * The ready servers not connected yet, each by what it does for you; one that asks for something stays, for a second
 * one of another database or account. Adding one starts nothing: its flower opens on
 * what is to be started, and asks.
 */
export function ReadyServers({
  servers,
  wanted,
  lead,
  onAdd,
  onAdded,
  onShow,
}: {
  servers: McpServer[]
  /** What is typed in the search over the page. */
  wanted: string
  lead: ReactNode
  onAdd: (values: NewMcpServer) => Promise<McpServer>
  onAdded: (id: string) => void
  /** Opens one that is connected already. */
  onShow: (id: string) => void
}) {
  const [asked, setAsked] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState<{ name: string; why: string } | null>(null)
  const connected = (ready: Ready) => servers.find(server => readyOf(server) === ready)
  const found = READY.filter(ready => saysWord(ready, wanted))
  // Connected already: one of these, or your own by its name.
  const have = servers.filter(
    server => wanted && (server.name.includes(wanted) || found.some(ready => readyOf(server) === ready)),
  )

  async function add(ready: Ready, value?: string) {
    setBusy(true)
    setFailed(null)
    try {
      const env = { ...ready.env, ...(ready.ask && value ? { [ready.ask.variable]: value } : {}) }
      const made = await onAdd({ name: freeName(ready.name, servers), command: ready.command, env })
      setAsked(null)
      onAdded(made.id)
    } catch (err) {
      setFailed({ name: ready.name, why: errorText(err) })
    } finally {
      setBusy(false)
    }
  }

  const addButton = (ready: Ready) => (
    <button
      id={`ready-add-${ready.name}`}
      type="button"
      className="btn"
      aria-label={`Add ${ready.title}`}
      disabled={busy}
      onClick={() => (ready.ask ? setAsked(ready.name) : void add(ready))}
    >
      Add
    </button>
  )
  const under = (ready: Ready) => (
    <>
      {asked === ready.name && (
        <AskFor
          ready={ready}
          busy={busy}
          onAdd={value => void add(ready, value)}
          onCancel={() => {
            flushSync(() => {
              setAsked(null)
              setFailed(null)
            })
            document.getElementById(`ready-add-${ready.name}`)?.focus()
          }}
        />
      )}
      {failed?.name === ready.name && (
        <div role="alert" className="alert">
          {ready.title} was not added: {failed.why}
        </div>
      )}
    </>
  )
  return (
    <WhatElse
      id="ready-servers"
      title="What else should your agents be able to do?"
      lead={lead}
      have={
        have.length > 0 && (
          <>
            <b>You have it already</b>
            {have.map(server => (
              <button key={server.id} type="button" className="btn" onClick={() => onShow(server.id)}>
                Show {titleOfServer(server)}
              </button>
            ))}
          </>
        )
      }
      offers={found
        .filter(ready => ready.ask || !connected(ready))
        .map(ready => ({
          key: ready.name,
          mark: (
            <svg viewBox="-46 -46 92 92" aria-hidden="true">
              <FlowerHead kind={ready} look="bud" />
            </svg>
          ),
          want: ready.want,
          line: `${ready.title}. ${connected(ready) ? 'You have one: this adds another. ' : ''}${ready.line}`,
          action: asked === ready.name ? null : addButton(ready),
          under: asked === ready.name || failed?.name === ready.name ? under(ready) : undefined,
        }))}
      none={
        <>
          <b>{wanted ? 'None of these does that' : 'You have added them all'}</b>
          <span className="muted">
            Add your own with the button at the top: paste the setup text from the server’s page.
          </span>
        </>
      }
    />
  )
}
