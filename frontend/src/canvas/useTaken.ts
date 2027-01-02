import { type RefObject, useEffect, useRef } from 'react'
import { onCanvas, useTour } from './tour'

/** How long a place may take to be drawn: its records, or its turn, may still be on their way. */
const COMES_MS = 4000
/** How often what was drawn anew is looked for, until it is seen: the view moves by itself, and by the user. */
const LOOK_MS = 500

/**
 * The Canvas's own part of a tour (tour.ts): the view goes to the place it is at, through `centreRef`, as to a node picked
 * elsewhere. `reveal` unfolds what it lies in and gives the node to go to; null while there is none. And what was drawn
 * anew is looked for: `sees` says whether it is in sight, null while it is not drawn yet.
 */
export function useTaken(
  centreRef: RefObject<string | null>,
  reveal: (id: string) => string | null,
  sees: (id: string) => boolean | null,
) {
  const id = useTour(onCanvas)
  const n = useTour(s => s.tour?.n)
  const going = useRef<string | null>(null)
  useEffect(() => {
    going.current = id
    if (!id) return
    const late = window.setTimeout(() => {
      if (!going.current && !centreRef.current) return
      going.current = centreRef.current = null
      const { tour } = useTour.getState()
      if (tour?.n === n) useTour.setState({ tour: { ...tour!, gone: true } })
    }, COMES_MS)
    return () => window.clearTimeout(late)
  }, [id, n, centreRef])
  // (Each time it is drawn, until the place is there.)
  useEffect(() => {
    const node = going.current && reveal(going.current)
    if (!node) return
    going.current = null
    centreRef.current = node
  })

  const looking = useTour(s => s.drawn !== null)
  const look = useRef(sees)
  useEffect(() => void (look.current = sees))
  useEffect(() => {
    if (!looking) return
    const timer = window.setInterval(() => {
      const { drawn } = useTour.getState()
      const left = drawn?.places.filter(place => look.current(place.id) !== true)
      if (!drawn || !left) return
      const unseen = left.some(place => look.current(place.id) === false)
      if (left.length === drawn.places.length && unseen === drawn.unseen) return
      useTour.setState({ drawn: left.length > 0 ? { ...drawn, places: left, unseen } : null })
    }, LOOK_MS)
    return () => window.clearInterval(timer)
  }, [looking])
}
