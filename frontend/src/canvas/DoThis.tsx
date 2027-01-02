import { type FormEvent, useRef, useState } from 'react'
import { errorText } from '../api/client'
import { usePastedBox } from '../chat/pastedMarks'
import { activeRun } from '../state/applyEvent'
import { useApp } from '../state/store'
import { leftOut, saysOf } from './sketch'
import type { useDrawn } from './useDrawn'

const WHICH = [
  ['picked', 'Only what is picked'],
  ['all', 'All I drew'],
] as const

/**
 * "Do this" (0.2.6): what the user drew goes to the Orchestrator as their message in the chat, with a line of words of
 * their own or none - into the answer under way, where there is one, as Enter in the chat sends it.
 */
export function DoThis({ drawn }: { drawn: ReturnType<typeof useDrawn> }) {
  const box = usePastedBox()
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const line = useRef<HTMLInputElement>(null)
  const sketches = { picked: drawn.sketch('picked'), all: drawn.sketch('all') }
  const which = WHICH.filter(([one]) => sketches[one].boxes.length > 0)
  // (What was picked is let go of, or taken off: all of it is what is left.)
  const going = which.some(([one]) => one === drawn.making) ? drawn.making! : 'all'
  const sketch = sketches[going]

  const send = async (event: FormEvent) => {
    event.preventDefault()
    setSending(true)
    setError(null)
    try {
      const { conv, send } = useApp.getState()
      await send(box.value.trim(), {
        drawing: sketch.boxes,
        pasted: box.sent(),
        ...(conv && activeRun(conv) && { now: true }),
      })
      // (Put away meanwhile, and perhaps opened again: that one stays.)
      if (line.current) drawn.make(null)
    } catch (err) {
      setError(errorText(err))
      setSending(false)
    }
  }
  return (
    <form
      className="drawn-do"
      aria-label="Do this"
      onSubmit={event => void send(event)}
      onKeyDown={event => event.key === 'Escape' && drawn.make(null)}
    >
      {which.length > 1 && (
        <span role="group" aria-label="What to send" className="drawn-switch">
          {which.map(([one, label]) => (
            <button
              key={one}
              type="button"
              className="ag-pill"
              aria-pressed={going === one}
              onClick={() => {
                drawn.make(one)
                // (What they type next is for the line.)
                line.current?.focus()
              }}
            >
              {label}
            </button>
          ))}
        </span>
      )}
      <label>
        <span className="muted">
          {saysOf(sketch)} {sketch.boxes.length + sketch.arrows === 1 ? 'goes' : 'go'} to the Orchestrator, which makes
          the real thing. {leftOut(sketch)} Anything to add?
        </span>
        <input
          ref={line}
          // (Opened by a press of theirs: the line is where the keys go on.)
          autoFocus
          className="input"
          value={box.value}
          maxLength={2000}
          placeholder="As a page for the shop (or leave it empty)"
          onChange={box.onChange}
          onPaste={box.onPaste}
          onKeyDown={box.onKeyDown}
        />
      </label>
      {error && <span role="alert">{error}</span>}
      <span className="drawn-switch">
        <button type="submit" className="btn btn-primary btn-small" disabled={sending || sketch.boxes.length === 0}>
          Send
        </button>
        <button type="button" className="btn btn-small" onClick={() => drawn.make(null)}>
          Cancel
        </button>
      </span>
    </form>
  )
}
