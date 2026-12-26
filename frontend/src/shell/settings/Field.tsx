import { type KeyboardEvent, useEffect } from 'react'
import { several } from '../../usage/budgetText'
import { opensAll } from './list'
import type { Around, Now } from './now'
import { change, commit, drop, leave, shownValue, type, useSaves, wrongOf } from './saves'
import { type Setting, shownNumber, type Value } from './setting'

interface FieldProps {
  setting: Setting
  value: Value | undefined
  now: Now
  around: Around
  /** Not to be changed now. */
  off: boolean
}

export const fieldId = (setting: Setting) => `set-${setting.key}`
export const lineId = (setting: Setting) => `set-${setting.key}-line`
export const moreId = (setting: Setting) => `set-${setting.key}-more`
/** Its line, then what is behind its ⓘ. */
const describedBy = (setting: Setting) => (setting.more ? `${lineId(setting)} ${moreId(setting)}` : lineId(setting))

/** By the user's own hand: what follows it (the voice heard as it is chosen) does. */
function choose(setting: Setting, value: Value) {
  change(setting, value)
  setting.chosen?.()
}

function Pick({ setting, value, now, off }: FieldProps) {
  return (
    <div className="st-pick" role="radiogroup" aria-label={setting.name} aria-describedby={describedBy(setting)}>
      {setting.options!(now).map(([one, word]) => (
        <label key={String(one)}>
          <input
            type="radio"
            name={fieldId(setting)}
            checked={one === value}
            disabled={off || (opensAll(setting, one) && !!now.settings?.elevated)}
            onChange={() => choose(setting, one)}
          />
          <span>{word}</span>
        </label>
      ))}
    </div>
  )
}

function Choose({ setting, value, now, off }: FieldProps) {
  const listed = setting.options!(now)
  const chosen = String(value ?? '')
  return (
    <select
      id={fieldId(setting)}
      className="input"
      value={chosen}
      disabled={off}
      aria-describedby={describedBy(setting)}
      onChange={e => choose(setting, listed.find(([one]) => String(one) === e.target.value)?.[0] ?? e.target.value)}
    >
      {listed.map(([one, word]) => (
        <option key={String(one)} value={String(one)}>
          {word}
        </option>
      ))}
      {chosen && !listed.some(([one]) => String(one) === chosen) && (
        <option value={chosen}>{setting.lost?.(chosen, now) ?? chosen}</option>
      )}
    </select>
  )
}

function Switch({ setting, value, off }: FieldProps) {
  return (
    <input
      type="checkbox"
      role="switch"
      className="st-switch"
      id={fieldId(setting)}
      checked={value === true}
      disabled={off}
      aria-describedby={describedBy(setting)}
      onChange={e => choose(setting, e.target.checked)}
    />
  )
}

/** What a field that is typed in has in common: it is saved on Enter or as it is left - as the page closes too - and
 *  Escape drops what is typed, and that alone. */
function useTyped(setting: Setting, shown: string) {
  const typed = useSaves(s => s.typed[setting.key])
  useEffect(() => () => commit(setting), [setting])
  return {
    id: fieldId(setting),
    value: typed?.text ?? shown,
    'aria-invalid': wrongOf(setting, typed) !== null || undefined,
    'aria-describedby': describedBy(setting),
    onChange: (e: { target: { value: string } }) => type(setting, e.target.value),
    onBlur: () => leave(setting),
    onKeyDown: (e: KeyboardEvent) => {
      if (e.nativeEvent.isComposing) return
      if (e.key === 'Escape' && drop(setting)) {
        e.preventDefault()
        e.stopPropagation()
      }
      if (e.key !== 'Enter' || e.shiftKey) return
      e.preventDefault()
      commit(setting)
    },
  }
}

function Typed({ setting, value, off }: FieldProps) {
  const field = useTyped(setting, String(value ?? ''))
  if (setting.control === 'area')
    return <textarea {...field} className="input" rows={2} disabled={off} placeholder={setting.hint} />
  const list = setting.list && `${fieldId(setting)}-list`
  return (
    <>
      <input {...field} className="input" disabled={off} placeholder={setting.hint} list={list} />
      {setting.list && (
        <datalist id={list}>
          {setting.list.map(one => (
            <option key={one} value={one} />
          ))}
        </datalist>
      )}
    </>
  )
}

function Amount({ setting, value, around: { spend }, off }: FieldProps) {
  const numbers = setting.numbers!
  const field = useTyped(setting, shownNumber(setting, value))
  // (Prices in several currencies: the row's line names them.)
  const unit = numbers.money ? spend && !several(spend) && spend.currency : numbers.unit
  const step = (by: number) => {
    // (As it is at the press: what was typed in the field is saved by it first.)
    const at = Number(shownValue(setting))
    choose(setting, Math.max(numbers.low, Math.min(numbers.high, at + by)))
  }
  const press = (by: number, word: string, sign: string, end: number) => (
    <button
      type="button"
      aria-label={`${word}: ${setting.name}`}
      disabled={off || value === end}
      onClick={() => step(by)}
    >
      {sign}
    </button>
  )
  return (
    <div className={`st-num${numbers.step ? '' : ' st-num-long'}`} data-wrong={field['aria-invalid']}>
      {numbers.step && press(-numbers.step, 'Less', '−', numbers.low)}
      <input {...field} inputMode={numbers.money ? 'decimal' : 'numeric'} disabled={off} placeholder={numbers.empty} />
      {unit && <span>{unit}</span>}
      {numbers.step && press(numbers.step, 'More', '+', numbers.high)}
    </div>
  )
}

/** A slider: seen as it goes, saved as it is let go - the browser's own `change`, which React gives as every step. */
function Slider({ setting, value, off }: FieldProps) {
  const typed = useSaves(s => s.typed[setting.key])
  const at = typed ? Number(typed.text) : Number(value ?? 1)
  function letGo(slider: HTMLInputElement | null) {
    const chosen = () => choose(setting, Number(slider!.value))
    slider?.addEventListener('change', chosen)
    return () => slider?.removeEventListener('change', chosen)
  }
  return (
    <>
      <input
        ref={letGo}
        id={fieldId(setting)}
        type="range"
        min={0.5}
        max={2}
        step={0.1}
        value={at}
        disabled={off}
        aria-valuetext={`${at}×`}
        onChange={e => type(setting, e.target.value)}
      />
      <b className="st-rate" aria-hidden="true">
        {at}×
      </b>
    </>
  )
}

const FIELDS = {
  pick: Pick,
  choose: Choose,
  switch: Switch,
  text: Typed,
  area: Typed,
  number: Amount,
  range: Slider,
}

/** A setting's control: its own where it has one, else its kind's. */
export function Field(props: FieldProps) {
  const { setting, value } = props
  if (setting.Control)
    return (
      <setting.Control
        id={fieldId(setting)}
        value={String(value ?? '')}
        onChoose={one => choose(setting, one)}
        describedBy={describedBy(setting)}
      />
    )
  const Kind = FIELDS[setting.control]
  return <Kind {...props} />
}
