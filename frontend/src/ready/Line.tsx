import { type HTMLAttributes, type ReactNode, useId } from 'react'
import { Cell } from '../shell/Cell'
import { CELL, type Stands } from './cells'

interface Props extends Omit<HTMLAttributes<HTMLLIElement>, 'className'> {
  stands: Stands
  /** How it stands, in a word: its cell never says it alone. */
  word: string
  /** The word is for a screen reader only: the row says it another way, or it is the plain state. */
  quiet?: boolean
  what: ReactNode
  /** Small words after its name: High, Bug, new. */
  marks?: string[]
  /** The same, plainer: Low. */
  quietMarks?: string[]
  /** Who and when. */
  facts?: string[]
  /** A second line: why it is stuck, that an agent says it is done. */
  why?: string | null
  /** Its rest is open - in place (`children`), or, `beside`, in the panel at its right. */
  open: boolean
  beside?: boolean
  onOpen: () => void
  /** A button that stands on the row itself. */
  button?: ReactNode
  /** What was asked of it did not go through: said under it, open or not. */
  error?: string | null
  children?: ReactNode
}

/** Small words after a name - a space before each: the line's button is named by its parts. */
const Marks = ({ of, quiet = false }: { of: string[]; quiet?: boolean }) =>
  of.map(mark => (
    <span key={mark}>
      {' '}
      <span className={quiet ? 'wk-mark wk-mark-quiet' : 'wk-mark'}>{mark}</span>
    </span>
  ))

/** Who and when, beside its name; a comma between them where they stand on one line. */
function Facts({ of }: { of: string[] }) {
  if (of.length === 0) return null
  return (
    <span className="wk-line-facts">
      {of.map((fact, i) => (
        <span key={i}>
          {i > 0 && <span className="wk-line-comma">, </span>}
          {fact}
        </span>
      ))}
    </span>
  )
}

/** A line of the Work page's lists - Finished, Decided for you, a story's tasks: a button, which opens the rest of it. */
export function Line(props: Props) {
  const {
    stands,
    word,
    quiet,
    what,
    marks = [],
    quietMarks = [],
    facts = [],
    why,
    open,
    beside,
    onOpen,
    button,
    error,
    children,
    ...li
  } = props
  const id = useId()
  return (
    <li {...li} className={open ? 'wk-line wk-line-on' : 'wk-line'}>
      <button
        type="button"
        className="wk-line-go"
        {...(beside
          ? { 'aria-current': open || undefined }
          : { 'aria-expanded': open, 'aria-controls': open ? id : undefined })}
        onClick={onOpen}
      >
        <Cell {...CELL[stands]} label={word} hidden />
        <span className="wk-line-what">
          {what}
          <Marks of={marks} />
          <Marks of={quietMarks} quiet />
        </span>{' '}
        <Facts of={facts} /> <span className={quiet ? 'visually-hidden' : `wk-line-word wk-is-${stands}`}>{word}</span>
        {why && <span className="wk-line-why"> {why}</span>}
      </button>
      {button}
      {error && (
        <p role="alert" className="wk-refused">
          {error}
        </p>
      )}
      {!beside && open && (
        <div id={id} className="wk-line-body">
          {children}
        </div>
      )}
    </li>
  )
}
