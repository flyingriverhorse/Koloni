import type { ComponentType } from 'react'
import type { AppSettings, AppSettingsPatch } from '../../api/types'
import { loadSettings, saveSettings } from '../../state/settings'
import { useVoice, type VoiceSettings } from '../../voice/voice'
import type { GuidePlace } from '../guide'
import { USUAL } from '../sections/usual'
import type { AppSection } from '../sectionNames'
import { type Around, askOwn, type Now, type Own, type OwnPath, putOwn } from './now'

/** A setting's value as the page holds it: one thing, a model as its provider and name together (`newChat.keyOf`). */
export type Value = string | number | boolean | null

/** The settings by their keys, as they stand on the page: what is on its way to the server too. */
export type Values = Record<string, Value | undefined>

export interface Numbers {
  low: number
  high: number
  /** One press of − or +; with none the field has no such buttons. */
  step?: number
  unit?: string
  /** Left empty it is null: no limit, in these words. */
  empty?: string
  /** An amount of money: a part of one too, above `low`. */
  money?: boolean
}

export interface Setting {
  key: string
  section: AppSection
  /** The card it is on; none under Rarely needed. */
  group?: string
  name: string
  /** What it does, in a line, as it stands. */
  says?: (value: Value, values: Values, now: Now, around: Around) => string
  /** The rest of it, behind ⓘ, with where the guide says more. */
  more?: string
  doc?: GuidePlace
  /** Something about its value to look at, in the warning's colour. */
  note?: (value: Value, now: Now) => string | false | undefined
  /** Other words it is found by. */
  find?: string
  control: 'pick' | 'switch' | 'choose' | 'number' | 'text' | 'area' | 'range'
  options?: (now: Now) => [Value, string][]
  /** Chosen before and no more in the list: what its row there says. */
  lost?: (value: string, now: Now) => string
  numbers?: Numbers
  hint?: string
  list?: string[]
  /** What is typed as it is sent; undefined where it cannot be, and `rule` says why. */
  tidy?: (text: string) => string | undefined
  rule?: string
  /** As a new KOLONİ has it, and in words where its own do not say it. */
  usual: Value
  usualSaid?: string
  /** Why it cannot be changed now; true: its line says it. */
  off?: (values: Values, now: Now, around: Around) => string | boolean
  hidden?: (now: Now) => boolean
  path?: OwnPath
  /** As the server or this browser keeps it; undefined until read. */
  read: (now: Now) => Value | undefined
  save: (value: Value) => Promise<unknown>
  /** Reads it again before an Undo: another page may have changed it. */
  reload: () => Promise<unknown>
  /** Kept by this browser: saved as it is chosen, in no line behind what goes to the server. */
  here?: boolean
  /** Its control, where it is one of its own. */
  Control?: ComponentType<{ id: string; value: string; onChoose: (value: string) => void; describedBy: string }>
  /** Beside its control, and under its row. */
  Beside?: ComponentType
  Under?: ComponentType
  /** After the user's own hand on it. */
  chosen?: () => void
}

type Kept = Pick<Setting, 'usual' | 'read' | 'save' | 'reload' | 'path' | 'here'>

/** One of the app's (`PATCH /api/settings`): only it is sent. `zero`: what the server keeps for no limit is 0. */
export const ofApp = <K extends keyof AppSettingsPatch & keyof typeof USUAL & keyof AppSettings>(
  key: K,
  none?: 'zero' | 'empty',
): Kept => {
  const shown = (kept: unknown) =>
    (none === 'zero' && kept === 0 ? null : none === 'empty' ? (kept ?? '') : kept) as Value
  return {
    usual: shown(USUAL[key]),
    read: ({ settings }) => (settings ? shown(settings[key]) : undefined),
    save: value => saveSettings({ [key]: none === 'zero' ? (value ?? 0) : value }),
    reload: loadSettings,
  }
}

/** One kept by an endpoint of its own. */
export const ofOwn = <P extends OwnPath>(path: P, key: keyof Own[P] & string, usual: Value): Kept => ({
  path,
  usual,
  read: ({ own }) => own[path]?.[key] as Value | undefined,
  save: value => putOwn(path, { [key]: value }),
  reload: () => askOwn(path),
})

/** One of this browser's (Voice). */
export const ofVoice = <K extends keyof VoiceSettings>(key: K, usual: VoiceSettings[K]): Kept => ({
  usual,
  read: ({ voice }) => voice[key],
  here: true,
  save: async value => useVoice.getState().set({ [key]: value }),
  reload: async () => {},
})

const grouped = (value: number) => value.toLocaleString('en', { maximumFractionDigits: 20 })

/** A number as its field shows it. */
export const shownNumber = (setting: Setting, value: Value | undefined) =>
  typeof value !== 'number' ? '' : setting.numbers?.money ? String(value) : grouped(value)

const MARKS = /[,. ](?=\d{3}(?:\D|$))/g

/** A number as typed: undefined where it is none that may be sent. "50,000" is 50000; an amount's "12,5" is 12.5, and
 *  its "1,000" is refused - a thousand, or one? */
function numberOf(typed: string, { low, high, empty, money }: Numbers): Value | undefined {
  if (typed === '') return empty === undefined ? undefined : null
  if (money) {
    if (/^[1-9]\d{0,2}(?:[.,]\d{3})+$/.test(typed)) return undefined
    const amount = typed.replace(',', '.')
    return /^\d*\.?\d+$/.test(amount) && Number(amount) > low && Number(amount) <= high ? Number(amount) : undefined
  }
  const whole = typed.replace(MARKS, '')
  return /^\d+$/.test(whole) && Number(whole) >= low && Number(whole) <= high ? Number(whole) : undefined
}

/** What is typed in a field, as it is sent; undefined where it cannot be. */
export function valueOf(setting: Setting, text: string): Value | undefined {
  const typed = text.trim()
  return setting.numbers ? numberOf(typed, setting.numbers) : setting.tidy ? setting.tidy(typed) : typed
}

/** What a field takes, said where what is typed is not that. */
export function ruleOf({ rule, numbers }: Setting) {
  if (rule || !numbers) return rule ?? ''
  const { low, high, empty } = numbers
  return `A whole number from ${grouped(low)} to ${grouped(high)}${empty === undefined ? '' : `, or empty for ${empty.toLowerCase()}`}.`
}

/** A value in words, as the toast, "Back to" and "Yours" say it. */
export function wordOf(setting: Setting, value: Value | undefined, now: Now): string {
  if (typeof value === 'boolean') return value ? 'on' : 'off'
  const listed = setting.options?.(now).find(([one]) => one === value)
  if (listed) return listed[1]
  if (setting.lost && value) return setting.lost(String(value), now)
  if (value === null || value === undefined || value === '')
    return (setting.numbers?.empty ?? setting.usualSaid ?? 'none').toLowerCase()
  return typeof value === 'number' ? numberSaid(setting, value) : value
}

function numberSaid({ control, numbers }: Setting, value: number) {
  if (control === 'range') return `${value}×`
  const unit = numbers?.unit
  return unit ? `${grouped(value)}${unit === '%' ? '' : ' '}${unit}` : grouped(value)
}

/** The way back to its default, in words. */
export const usualWord = (setting: Setting, now: Now) =>
  setting.usualSaid ?? wordOf(setting, setting.usual, now).replace(/^[A-Z](?=[a-z])/, one => one.toLowerCase())
