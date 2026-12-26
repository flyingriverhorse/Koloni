import { useState } from 'react'
import { errorText, newLink, pageLink } from '../api/client'

export const WHOEVER = 'Whoever has this link can use KOLONİ on this computer.'
export const NEW_NOTE =
  'If someone else may have the link, make a new one: the old one stops working at once, and your other browsers ask for the new one. This browser goes on.'

/** The link, ready to copy by hand: the keyboard on it, all of it selected. */
const selected = (field: HTMLInputElement | null) => {
  field?.focus()
  field?.select()
}

/**
 * Settings › Your data: the link that lets another browser of this computer in - made here from the key this page holds, never asked
 * of the server - and a new one in its place.
 */
export function PageLink() {
  const [busy, setBusy] = useState(false)
  const [said, setSaid] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  // The link itself, only where the browser refuses the clipboard.
  const [byHand, setByHand] = useState<string | null>(null)

  const copy = async () => {
    setError(null)
    const link = pageLink()
    try {
      await navigator.clipboard.writeText(link) // (none at all on some pages: the same answer)
      setByHand(null)
      setSaid(`Copied. ${WHOEVER}`)
    } catch {
      setByHand(link)
      setSaid(`The browser did not let KOLONİ copy it: copy it from the field. ${WHOEVER}`)
    }
  }

  const make = async () => {
    setBusy(true)
    setError(null)
    setSaid(null)
    setByHand(null)
    try {
      await newLink()
      setSaid('The new link is made. Copy it here for another browser; it is in KOLONİ’s window too.')
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="page-link" aria-label="The link to KOLONİ">
      <div className="kicker">The link to KOLONİ</div>
      <p className="muted">
        Another browser on this computer needs it once. Paste it there; the plain address works from then on.
      </p>
      <div className="change-actions">
        <button type="button" className="btn btn-small" disabled={busy} onClick={() => void copy()}>
          Copy the link
        </button>
        <button
          type="button"
          className="btn btn-small"
          disabled={busy}
          aria-describedby="new-link-note"
          onClick={() => void make()}
        >
          Make a new link
        </button>
      </div>
      {/* (On the page before it says anything: a live region that comes already filled is not read out.) */}
      <span role="status">{said}</span>
      {byHand && <input readOnly ref={selected} className="mono" aria-label="The link" value={byHand} />}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <p id="new-link-note" className="muted">
        {NEW_NOTE}
      </p>
    </section>
  )
}
