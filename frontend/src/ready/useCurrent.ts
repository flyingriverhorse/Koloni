import { useState } from 'react'
import { readyId } from './ready'

/**
 * Which card is shown: the one picked or, answered or gone, the one after it. One that arrives never takes its place.
 * `picks`: how often the user chose.
 */
export function useCurrent(items: { key: string }[], asked?: string | null) {
  const keys = items.map(item => item.key)
  const [at, setAt] = useState<{ key: string | null; order: string[]; picks: number }>({
    key: null,
    order: [],
    picks: 0,
  })
  const wanted = keys.find(key => readyId(key) === asked)
  let next = at
  if (wanted && wanted !== at.key) next = { key: wanted, order: keys, picks: at.picks + 1 }
  else if (!at.key || !keys.includes(at.key)) {
    const later = at.order.slice(at.order.indexOf(at.key ?? '') + 1)
    next = { ...at, key: later.find(key => keys.includes(key)) ?? keys[0] ?? null, order: keys }
  } else if (at.order.join() !== keys.join()) next = { ...at, order: keys }
  if (next !== at && (next.key !== at.key || next.order.join() !== at.order.join())) setAt(next)
  const pick = (key: string) => setAt(was => ({ ...was, key, picks: was.picks + 1 }))
  return { key: next.key, keys, picks: next.picks, pick }
}
