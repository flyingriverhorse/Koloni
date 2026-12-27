import { type KeyboardEvent, type SyntheticEvent, useEffect, useRef, useState } from 'react'

/** How long after a card changed by itself a press on it still counts as one meant for what stood there before. */
const SETTLE_MS = 500
export const CHANGED = 'The card changed while you were pressing: nothing was done.'

/** The keys that press a button. */
const PRESSES = ['Enter', ' ']

/** What acts on a card: its buttons - and, with Enter, its fields too (an answer sent, a secret given). */
const acts = (event: SyntheticEvent, on: string) => {
  const at = event.target as Element
  return at.closest('[data-guarded]') !== null && at.closest(on) !== null
}

/**
 * A press acts only on the card the user saw. `stamp` says which card is shown and what is on it ('' for none); where it
 * changes by itself - it was answered elsewhere, its files moved, another took its place, at once or after a moment with
 * none - a press begun before, or made in the half second after, does nothing, and `refused` is true until the next.
 * `picks`: how often the user chose what is shown: their own choice is no surprise. The handlers go on an element around what is marked `data-guarded`.
 */
export function usePressGuard(stamp: string, picks: number) {
  // (`stood`: whether anything ever stood there.)
  const [seen, setSeen] = useState({ stamp, picks, stood: stamp !== '' })
  const [settling, setSettling] = useState(false)
  const [refused, setRefused] = useState(false)
  const pressed = useRef<string | null>(null)
  if (seen.stamp !== stamp || seen.picks !== picks) {
    setSeen({ stamp, picks, stood: seen.stood || stamp !== '' })
    // (Where nothing ever stood there was nothing to press.)
    setSettling(seen.stood && seen.stamp !== stamp && seen.picks === picks)
    if (seen.picks !== picks) setRefused(false)
  }
  useEffect(() => {
    if (!settling) return
    const timer = setTimeout(() => setSettling(false), SETTLE_MS)
    return () => clearTimeout(timer)
  }, [settling, stamp])
  const stop = (event: SyntheticEvent) => {
    event.preventDefault()
    event.stopPropagation()
    setRefused(true)
  }
  return {
    settling,
    refused,
    on: {
      onPointerDownCapture: () => void (pressed.current = stamp),
      onClickCapture: (event: SyntheticEvent) => {
        const other = pressed.current !== null && pressed.current !== stamp
        pressed.current = null
        if (!acts(event, 'button')) return
        if (settling || other) return stop(event)
        setRefused(false)
      },
      onKeyDownCapture: (event: KeyboardEvent) => {
        // (Only a key that presses a button: one typed or a Tab, with no click after it, would stand against a later click
        // that has no key or pointer of its own - a screen reader's.)
        if (!event.repeat) pressed.current = PRESSES.includes(event.key) && acts(event, 'button') ? stamp : null
        // (Enter in a field sends at once, with no click of its own: a secret's. In a text of lines it is a new line.)
        if (event.key === 'Enter' && settling && acts(event, 'input, button')) stop(event)
      },
    },
  }
}
