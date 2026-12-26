/**
 * Settings has no Save: each change is saved as it is made (26 Dec 2026). They go one after another, each with only
 * what it changes; it is shown as chosen while it goes, and as it was where it is refused. What is typed is kept until
 * Enter or until its field is left. Kept beside the page, not in it: a field left as Settings closes is saved too.
 */
import { create } from 'zustand'
import { errorText } from '../../api/client'
import { ELEVATED_SAID } from '../../chat/levels'
import { useSettings } from '../../state/settings'
import { opensAll } from './list'
import { nowOf } from './now'
import { ruleOf, type Setting, type Value, valueOf, wordOf } from './setting'

interface Asking {
  setting: Setting
  value: Value
  /** Undo's: only while the setting still is this. */
  left?: Value
}

interface Said {
  text: string
  bad?: boolean
  undo?: { setting: Setting; was: Value; left: Value }
}

interface Saves {
  /** On their way to the server: shown as chosen. `turn` tells a setting's newest from the ones before it. */
  going: Record<string, { value: Value; turn: number } | undefined>
  /** What is in a field and not sent; `refused`: it was tried, and is none that can be. */
  typed: Record<string, { text: string; refused: boolean } | undefined>
  /** What was refused, and why: it can be tried again. */
  failed: Record<string, { value: Value; why: string } | undefined>
  /** Full access, waiting for a yes. */
  asking: Asking | null
  /** What was saved last, with its Undo - or what was not. */
  said: Said | null
}

export const useSaves = create<Saves>()(() => ({ going: {}, typed: {}, failed: {}, asking: null, said: null }))

const { getState, setState } = useSaves
type PerSetting = 'going' | 'typed' | 'failed'
const put = <F extends PerSetting>(field: F, key: string, value: Saves[F][string]) =>
  setState(s => ({ [field]: { ...s[field], [key]: value } }) as Partial<Saves>)

let turns = 0
let line = Promise.resolve()

/** A setting as the page shows it: as chosen while that is on its way, else as it is kept. */
export const shownValue = (setting: Setting): Value | undefined => {
  const going = getState().going[setting.key]
  return going ? going.value : setting.read(nowOf())
}

/**
 * Sets one: the one way to, from its row wherever that is, its "Back to", a retry or an Undo - so that Full access asks
 * first from every one of them (`sure`: the yes was given).
 */
export function change(setting: Setting, value: Value, { sure = false, left }: { sure?: boolean; left?: Value } = {}) {
  const { key } = setting
  const shown = shownValue(setting)
  put('typed', key, undefined)
  put('failed', key, undefined)
  // (Not read yet: nothing is written over what is not known.)
  if (shown === undefined) return
  if (shown === value) return setState({ asking: null })
  if (opensAll(setting, value)) {
    if (useSettings.getState().settings?.elevated) return put('failed', key, { value, why: ELEVATED_SAID })
    if (!sure) return setState({ asking: { setting, value, left } })
  }
  const turn = ++turns
  put('going', key, { value, turn })
  setState({ asking: null, said: null })
  if (setting.here) void send({ setting, value, left }, turn)
  else line = line.then(() => send({ setting, value, left }, turn))
}

async function send({ setting, value, left }: Asking, turn: number) {
  const { key, name } = setting
  const newest = () => getState().going[key]?.turn === turn
  try {
    if (left !== undefined) await setting.reload()
    const was = setting.read(nowOf())
    if (left !== undefined && was !== left)
      return setState({ said: { text: `${name} was changed again since, so it stays as it is.` } })
    await setting.save(value)
    const now = nowOf()
    const kept = setting.read(now)
    const word = wordOf(setting, kept, now)
    setState({
      said:
        left !== undefined
          ? { text: `${name} is back to ${word}.` }
          : {
              text: `Saved. ${name}: ${word}`,
              undo: was === undefined || kept === undefined ? undefined : { setting, was, left: kept },
            },
    })
  } catch (err) {
    const why = errorText(err)
    if (newest()) put('failed', key, { value, why })
    setState({ said: { text: `Not saved. ${name}: ${why}`, bad: true } })
  } finally {
    if (newest()) put('going', key, undefined)
  }
}

/** Takes back what was saved last, that alone - and only while it still is as that left it. */
export function undo() {
  const back = getState().said?.undo
  if (back) change(back.setting, back.was, { left: back.left })
}

export const type = (setting: Setting, text: string) =>
  put('typed', setting.key, { text, refused: getState().typed[setting.key]?.refused ?? false })

/** What is typed in it is sent, where it can be: Enter, or the field left. */
export function commit(setting: Setting) {
  const typed = getState().typed[setting.key]
  if (!typed) return
  const value = valueOf(setting, typed.text)
  if (value === undefined) put('typed', setting.key, { ...typed, refused: true })
  else change(setting, value)
}

/** Why what is in its field is not saved; null where nothing is wrong with it. */
export function wrongOf(setting: Setting, typed: Saves['typed'][string]) {
  return typed?.refused && valueOf(setting, typed.text) === undefined ? `Not saved. ${ruleOf(setting)}` : null
}

let pressed = false
if (typeof window !== 'undefined') {
  window.addEventListener('pointerdown', () => (pressed = true), true)
  for (const end of ['pointerup', 'pointercancel']) window.addEventListener(end, () => (pressed = false), true)
}

/**
 * A field left. By a press on another control: only as that press is a click - what is said of this one could move
 * the other from under the pointer, and the click would be lost - and before the click does anything.
 */
export function leave(setting: Setting) {
  if (!pressed) return commit(setting)
  const now = () => {
    clearTimeout(late)
    window.removeEventListener('click', now, true)
    commit(setting)
  }
  // (No click may come: a list opened, a press let go elsewhere.)
  const late = setTimeout(now, 300)
  window.addEventListener('click', now, true)
}

export function resetSavesForTests() {
  setState(useSaves.getInitialState(), true)
  line = Promise.resolve()
}
