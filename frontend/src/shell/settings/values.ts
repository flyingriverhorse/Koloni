import { nameOf } from '../sectionNames'
import { SETTINGS } from './list'
import { type Around, type Now, useNow } from './now'
import { useSaves } from './saves'
import type { Setting, Values } from './setting'

/** Each setting as the page shows it: as chosen while that is saved, else as kept. */
export function useValues(): { now: Now; values: Values } {
  const now = useNow()
  const going = useSaves(s => s.going)
  const values: Values = Object.fromEntries(
    SETTINGS.map(one => [one.key, going[one.key] ? going[one.key]!.value : one.read(now)]),
  )
  return { now, values }
}

/** Not its default - and one that is not read yet is not said to be. */
export const isYours = (setting: Setting, values: Values) =>
  values[setting.key] !== undefined && values[setting.key] !== setting.usual

/** Whether each of the words asked for is in it, in any order. */
export const hasWords = (text: string, words: string) =>
  words
    .toLowerCase()
    .split(/\s+/)
    .every(word => text.toLowerCase().includes(word))

/** Whether it has the words asked for: in its name, its line, its explanation, its card, its section's name. */
function matches(setting: Setting, words: string, section: string, values: Values, now: Now, around: Around) {
  const value = values[setting.key]
  const says = value === undefined ? '' : setting.says?.(value, values, now, around)
  const options = setting.control === 'pick' ? setting.options!(now).map(([, word]) => word) : []
  const all = [setting.name, says, setting.group, setting.find, setting.more, section, ...options]
  return hasWords(all.join(' '), words)
}

/** The settings with these words - or those that are not their defaults. */
export const findSettings = (
  words: string,
  mine: boolean,
  { values, now, around }: { values: Values; now: Now; around: Around },
) =>
  SETTINGS.filter(
    one =>
      !one.hidden?.(now) &&
      (!mine || isYours(one, values)) &&
      (!words || matches(one, words, nameOf(one.section), values, now, around)),
  )
