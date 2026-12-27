import { CaretDown } from '@phosphor-icons/react'
import { type ReactNode, useId } from 'react'

/** What few need, folded: a button that says what is in it, and what of it is yours. */
export function Fold({
  label,
  yours,
  open,
  onOpen,
  children,
}: {
  label: string
  yours?: string
  open: boolean
  onOpen: (open: boolean) => void
  children: ReactNode
}) {
  const id = useId()
  return (
    <>
      <button
        type="button"
        className="st-fold"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => onOpen(!open)}
      >
        <CaretDown size={15} aria-hidden />
        <span>
          {label} {yours && <b>Yours: {yours}</b>}
        </span>
      </button>
      {open && <div id={id}>{children}</div>}
    </>
  )
}
