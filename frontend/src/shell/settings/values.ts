import { SETTINGS } from './list'
import { type Now, useNow } from './now'
import { shownValue, useSaves } from './saves'
import type { Setting, Values } from './setting'

/** Each setting as the page shows it: as chosen while that is saved, else as kept. */
export const valuesOf = (now: Now): Values => Object.fromEntries(SETTINGS.map(one => [one.key, shownValue(one, now)]))

/** The same, followed as they change. */
export function useValues(): { now: Now; values: Values } {
  const now = useNow()
  useSaves(s => s.going)
  return { now, values: valuesOf(now) }
}

/** Not its default - and one that is not read yet is not said to be. */
export const isYours = (setting: Setting, values: Values) =>
  values[setting.key] !== undefined && values[setting.key] !== setting.usual

/** The settings that are not their defaults. */
export const yoursOf = (values: Values, now: Now) => SETTINGS.filter(one => !one.hidden?.(now) && isYours(one, values))
