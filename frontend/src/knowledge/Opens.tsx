import { type ReactNode, useEffect, useState } from 'react'
import { errorText } from '../api/client'

/** A row that opens to what it holds. */
export function Opens({
  name,
  note,
  open,
  onOpen,
  children,
}: {
  /** (Cut where a row has no room for it: whole under the pointer.) */
  name: string
  note?: string
  open: boolean
  onOpen: () => void
  children: ReactNode
}) {
  return (
    <li>
      <button type="button" className="source-row" aria-expanded={open} onClick={onOpen}>
        <span title={name}>{name}</span>
        {note && <span title={note}>{note}</span>}
      </button>
      {open && <div className="source-open">{children}</div>}
    </li>
  )
}

/** What an opened row reads from the server, once: its text, or that it could not be read. */
export function Kept<T>({ ask, children }: { ask: () => Promise<T>; children: (answer: T) => ReactNode }) {
  const [answer, setAnswer] = useState<{ got: T } | { failed: string } | null>(null)
  useEffect(() => {
    let gone = false
    ask().then(
      got => !gone && setAnswer({ got }),
      err => !gone && setAnswer({ failed: errorText(err) }),
    )
    return () => {
      gone = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- asked once, as its row opens
  }, [])
  if (!answer) return <p className="muted">Reading…</p>
  if ('failed' in answer) return <p className="alert">Could not be read: {answer.failed}</p>
  return children(answer.got)
}
