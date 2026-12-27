import { useSyncExternalStore } from 'react'

/** On a phone one thing fits: the chat, the Canvas or a file, a tab each (theme/base.css and bar.css have the same line). */
const PHONE = '(max-width: 800px)'
export const onPhone = () => window.matchMedia?.(PHONE).matches ?? false

const watched = (told: () => void) => {
  const media = window.matchMedia?.(PHONE)
  media?.addEventListener?.('change', told)
  return () => media?.removeEventListener?.('change', told)
}
export const useOnPhone = () => useSyncExternalStore(watched, onPhone)
