import { X } from '@phosphor-icons/react'
import { type KeyboardEvent, useEffect, useLayoutEffect, useRef } from 'react'
import { useApp } from '../state/store'
import { lastAsked } from '../views/tabs'
import { type Place, arrived, leaveTour, start, step, tabLeft, useTour } from './tour'
import './tour.css'

const more = (places: Place[]) => (places.length > 1 ? ` (and ${places.length - 1} more)` : '')

/** To the button that goes on, else Back; of one place alone, to Close. */
function toButton(strip: HTMLElement | null) {
  const ways = Array.from(strip?.querySelectorAll<HTMLElement>('.btn:not(:disabled)') ?? [])
  const to = ways.at(-1) ?? strip?.querySelector<HTMLElement>('.icon-btn')
  to?.focus()
}

/** What the strip says: of the place the user is at, or of what a press would take them to. */
function useWords() {
  const { tour, offer, drawn } = useTour()
  const shown = offer ?? tour ?? (drawn?.unseen ? drawn : null)
  if (!shown) return null
  if (shown !== tour) {
    const { say } = shown.places[shown.at]
    const what = shown === offer ? 'To show you' : 'New on the Canvas, out of sight'
    return { tour: null, shown, count: '', words: `${what}: ${say}${more(shown.places)}` }
  }
  const { at, places, gone } = tour!
  const words = gone ? `${places[at].say} (It is not on the Canvas now.)` : places[at].say
  return { tour, shown, count: places.length > 1 ? `${at + 1} / ${places.length}` : '', words }
}

/**
 * Where the Orchestrator takes the user (tour.ts), over every page: one sentence on the place they are at, and Back and
 * Next where there are more; or, where they were at something else, a line with a button that goes there. It takes no
 * focus as it comes: F6 goes to it, the arrows walk, Esc leaves, and the focus goes back where it was.
 * `onCanvas`: the Canvas is the page shown.
 */
export function Tour({ onCanvas }: { onCanvas: boolean }) {
  const now = useRef(onCanvas)
  const strip = useRef<HTMLElement>(null)
  const held = useRef(false)
  useLayoutEffect(() => void (now.current = onCanvas))
  useEffect(
    () =>
      // (Each as it comes - two may come before the page is drawn -, and of the chat that is open alone.)
      useApp.subscribe(({ conv, middles }, { conv: was, middles: tabs }) => {
        if (middles !== tabs) tabLeft(conv)
        if (conv?.conversation.id !== was?.conversation.id) {
          leaveTour()
          tabLeft(null)
        } else if (conv?.show && conv.show !== was?.show) {
          held.current = strip.current?.contains(document.activeElement) ?? false
          arrived(conv.show, conv, now.current)
        }
        // (Something else is asked for: a line not pressed is of the work before it.)
        else if (conv?.runs !== was?.runs && lastAsked(conv) !== lastAsked(was))
          useTour.setState({ offer: null, drawn: null })
      }),
    [],
  )
  const said = useWords()
  const from = useRef<Element | null>(null)
  const open = said !== null
  useEffect(() => {
    if (!open) return
    const toIt = (event: globalThis.KeyboardEvent) => {
      if (event.key !== 'F6' || strip.current?.contains(document.activeElement)) return
      event.preventDefault()
      from.current = document.activeElement
      toButton(strip.current)
    }
    document.addEventListener('keydown', toIt)
    return () => document.removeEventListener('keydown', toIt)
  }, [open])
  // (A button pressed that is gone, or has no further to go: the focus stays in the strip.)
  useLayoutEffect(() => {
    if (!held.current) return
    held.current = false
    const on = strip.current?.contains(document.activeElement) && document.activeElement
    if (!on || (on as HTMLButtonElement).disabled) toButton(strip.current)
  })

  const go = (way: () => void) => {
    held.current = true
    way()
  }
  const leave = () => {
    const back = from.current instanceof HTMLElement && from.current.isConnected ? from.current : null
    const inIt = strip.current?.contains(document.activeElement)
    from.current = null
    // (The line alone is closed where a tour is open under it.)
    if (useTour.getState().offer) useTour.setState({ offer: null })
    else leaveTour()
    if (inIt) (back ?? document.querySelector<HTMLElement>('.composer-input'))?.focus()
  }
  const keys = (event: KeyboardEvent) => {
    if (event.key === 'Escape') leave()
    else if (said?.tour && event.key === 'ArrowRight') go(() => step(1))
    else if (said?.tour && event.key === 'ArrowLeft') go(() => step(-1))
    else return
    event.preventDefault()
    event.stopPropagation()
  }
  return (
    <>
      <p role="status" className="visually-hidden">
        {said && [said.count.replace('/', 'of'), said.words].filter(Boolean).join(': ')}
      </p>
      {said && (
        <section
          ref={strip}
          className="tour"
          aria-label="Shown to you"
          onKeyDown={keys}
          onFocus={event => {
            if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget))
              from.current = event.relatedTarget
          }}
        >
          {said.count && <span className="tour-count">{said.count}</span>}
          <p>{said.words}</p>
          {said.tour && said.count && (
            <>
              <button
                type="button"
                className="btn btn-small"
                disabled={said.tour.at === 0}
                onClick={() => go(() => step(-1))}
              >
                Back
              </button>
              <button
                type="button"
                className="btn btn-small"
                disabled={said.tour.at === said.tour.places.length - 1}
                onClick={() => go(() => step(1))}
              >
                Next
              </button>
            </>
          )}
          {!said.tour && (
            <button type="button" className="btn btn-small" onClick={() => go(() => start(said.shown))}>
              Show me
            </button>
          )}
          <button type="button" className="icon-btn" aria-label="Close" onClick={leave}>
            <X size={14} />
          </button>
        </section>
      )}
    </>
  )
}
