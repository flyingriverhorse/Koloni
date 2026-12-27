import { type ReactNode, useEffect, useId, useState } from 'react'

/** One question about a role, closed on its answer; opened, what changes it stands in place. */
export function Answer({ title, now, children }: { title: string; now: ReactNode; children: ReactNode }) {
  return (
    <details className="ag-answer">
      <summary>
        <span>{title}</span>
        <span className="ag-answer-now">{now}</span>
      </summary>
      <div className="ag-answer-body">{children}</div>
    </details>
  )
}

/** Something typed, kept when the field is left or by Enter - not at each letter: where it is kept, it is saved at once.
 *  Esc puts back what was there, and going to a button marked `data-discard` keeps nothing. */
export function Kept({
  value,
  onKeep,
  children,
}: {
  value: string
  onKeep: (text: string) => void
  children: (text: string, type: (text: string) => void) => ReactNode
}) {
  const [text, setText] = useState(value)
  useEffect(() => setText(value), [value])
  const keep = () => text !== value && onKeep(text)
  return (
    <span
      className="ag-kept"
      onBlur={e => !e.relatedTarget?.closest('[data-discard]') && keep()}
      onKeyDown={e => {
        if (e.key === 'Escape' && text !== value) {
          e.stopPropagation()
          setText(value)
        }
        if (e.key !== 'Enter' || !(e.target instanceof HTMLInputElement)) return
        // (Not the form's Create too.)
        e.preventDefault()
        keep()
      }}
    >
      {children(text, setText)}
    </span>
  )
}

/** Empty: none (null). A whole number from `least` to `most`: that, also with its thousands apart ("200,000", "200.000").
 *  Anything else is not kept (undefined). */
export function numberOf(text: string, least = 1, most = 10 ** 15) {
  const typed = text.trim()
  if (typed === '') return null
  const plain = /^\d{1,3}([,.\s])\d{3}(\1\d{3})*$/.test(typed) ? typed.replace(/\D/g, '') : typed
  const told = /^\d+$/.test(plain) ? Number(plain) : 0
  return told >= least && told <= most ? told : undefined
}

/** A whole number, or none: kept as `Kept` is, and only where it is one. */
export function NumberField({
  id,
  label,
  value,
  placeholder,
  wrong,
  least,
  most,
  onKeep,
  children,
}: {
  id: string
  label: string
  value: number | null
  placeholder: string
  /** What is said where it is no such number. */
  wrong: string
  least?: number
  most?: number
  onKeep: (value: number | null) => void
  children?: ReactNode
}) {
  const note = useId()
  const saved = value ? String(value) : ''
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <Kept
        value={saved}
        onKeep={text => {
          const told = numberOf(text, least, most)
          if (told !== undefined && told !== value) onKeep(told)
        }}
      >
        {(text, type) => (
          <>
            <input
              id={id}
              className="input mono"
              inputMode="numeric"
              value={text}
              placeholder={placeholder}
              aria-invalid={numberOf(text, least, most) === undefined || undefined}
              aria-describedby={note}
              onChange={e => type(e.target.value)}
            />
            <span id={note} className="choice-note">
              {numberOf(text, least, most) === undefined && <b className="warn">{wrong} </b>}
              {children}
            </span>
          </>
        )}
      </Kept>
    </div>
  )
}
