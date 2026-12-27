import { ArrowCounterClockwise } from '@phosphor-icons/react'
import { type KeyboardEvent, useEffect, useRef } from 'react'
import { Hint } from '../Hint'
import { Field, fieldId, lineId, moreId } from './Field'
import { opensAll } from './list'
import { type Around, type Now, readOwn, useOwn } from './now'
import { change, useSaves, wrongOf } from './saves'
import { type Setting, usualWord, type Value, type Values, wordOf } from './setting'

export interface RowProps {
  setting: Setting
  values: Values
  now: Now
  around: Around
  /** Gone to from the picture or Ctrl+K: lit for a moment. */
  lit?: boolean
}

export const rowId = (key: string) => `set-row-${key}`

/** The control of a row, or its button: where the focus goes. */
export const focusRow = (key: string) => {
  const row = document.getElementById(rowId(key))
  row?.scrollIntoView?.({ block: 'nearest' })
  const at =
    row?.querySelector<HTMLElement>('.st-control :is(input:checked, select, textarea, input:not([type=radio]))') ??
    row?.querySelector<HTMLElement>('button')
  at?.focus({ preventScroll: true })
}

/** Full access asks before it is chosen, from wherever: the no first. */
function Sure({ setting, value, left }: { setting: Setting; value: Value; left?: Value }) {
  const box = useRef<HTMLDivElement>(null)
  const no = () => {
    useSaves.setState({ asking: null })
    focusRow(setting.key)
  }
  // (Braces: Chrome's scrollIntoView gives a promise, which React would call as this effect's clean-up.)
  useEffect(() => {
    box.current?.scrollIntoView?.({ block: 'nearest' })
  }, [])
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== 'Escape') return
    event.preventDefault()
    event.stopPropagation()
    no()
  }
  return (
    <div
      ref={box}
      role="alertdialog"
      aria-labelledby="set-sure-title"
      aria-describedby="set-sure-text"
      className="st-sure"
      onKeyDown={onKeyDown}
    >
      <p>
        <b id="set-sure-title">Use Full access in every chat you start?</b>{' '}
        <span id="set-sure-text">
          Nothing is looked at before it runs, and nothing asks you: agents can push, send and delete as you can.
        </span>
      </p>
      <div className="st-buttons">
        <button
          type="button"
          className="btn btn-danger"
          onClick={e => {
            // (A double click on the choice: in a low window the question can come under its second press.)
            if (e.detail > 1) return
            change(setting, value, { sure: true, left })
            focusRow(setting.key)
          }}
        >
          Use Full access
        </button>
        <button type="button" className="btn" autoFocus onClick={no}>
          Keep Full auto
        </button>
      </div>
    </div>
  )
}

/** Another's sentence, with one full stop. */
const ended = (text: string) => (/[.!?…]$/.test(text) ? text : `${text}.`)

/** What was chosen and could not be saved, and why. */
function Refused({ setting, now }: Pick<RowProps, 'setting' | 'now'>) {
  const failed = useSaves(s => s.failed[setting.key])
  if (!failed) return null
  // (As administrator Full access is never taken: no other try can do it.)
  const never = opensAll(setting, failed.value) && now.settings?.elevated
  return (
    <p className="st-bad">
      Not saved: {ended(failed.why)} You chose {ended(wordOf(setting, failed.value, now))}{' '}
      {!never && (
        <button type="button" className="link-btn" onClick={() => change(setting, failed.value)}>
          Try again
        </button>
      )}
    </p>
  )
}

/** Under a row's name: what it does - or what is wrong with it, first. */
function Lines({ setting, value, values, now, around }: RowProps & { value: Value | undefined }) {
  const typed = useSaves(s => s.typed[setting.key])
  const unread = useOwn(s => (setting.path ? s.failed[setting.path] : undefined))
  const wrong = wrongOf(setting, typed)
  const off = setting.off?.(values, now, around)
  const note = value !== undefined && setting.note?.(value, now)
  const says = typeof off === 'string' ? off : value !== undefined && setting.says?.(value, values, now, around)
  const { path } = setting
  return (
    <>
      <div id={lineId(setting)}>
        {wrong ? (
          <p className="st-bad" role="alert">
            {wrong}
          </p>
        ) : (
          says && <p>{says}</p>
        )}
        {note && <p className="st-bad">{note}</p>}
      </div>
      <Refused setting={setting} now={now} />
      {unread && path && (
        <p className="st-bad" role="alert">
          It could not be read: {ended(unread)}{' '}
          <button type="button" className="link-btn" onClick={() => void readOwn(path)}>
            Try again
          </button>
        </p>
      )}
    </>
  )
}

/** One setting: its name, what it does, the way back to its default where it is yours, and its control. */
export function SettingRow(props: RowProps) {
  const { setting, values, now, around, lit } = props
  const value = values[setting.key]
  const asking = useSaves(s => (s.asking?.setting === setting ? s.asking : null))
  const yours = value !== undefined && value !== setting.usual
  const { Beside, Under, numbers, control, more } = setting
  const off = value === undefined || !!setting.off?.(values, now, around)
  return (
    <div
      className={`st-row${control === 'switch' || numbers?.step ? ' st-row-line' : ''}${lit ? ' st-lit' : ''}`}
      id={rowId(setting.key)}
      data-setting={setting.key}
    >
      <div>
        <div className="st-name">
          {control === 'pick' ? <span>{setting.name}</span> : <label htmlFor={fieldId(setting)}>{setting.name}</label>}
          {more && (
            <Hint id={moreId(setting)} doc={setting.doc}>
              {more}
            </Hint>
          )}
          {yours && (
            <button
              type="button"
              className="st-back"
              onClick={() => {
                change(setting, setting.usual)
                focusRow(setting.key)
              }}
            >
              <ArrowCounterClockwise size={13} aria-hidden />
              Back to {usualWord(setting, now)}
            </button>
          )}
        </div>
        <Lines {...props} value={value} />
      </div>
      <div className="st-control">
        <Field setting={setting} value={value} now={now} around={around} off={off} />
        {Beside && <Beside />}
      </div>
      {asking && <Sure setting={setting} value={asking.value} left={asking.left} />}
      {Under && (
        <div className="st-full">
          <Under />
        </div>
      )}
    </div>
  )
}
