import { Check } from '@phosphor-icons/react'
import { type KeyboardEvent, type ReactNode, type RefObject, useEffect, useId, useRef, useState } from 'react'
import type { GitStatus as Git } from '../api/types'
import { fold } from '../shell/fold'
import { usePanel } from '../shell/usePanel'
import { pickRows, type PickRow, useSwitch, useWatch } from './scm'

const NEW = '+ New branch…'
/** The most branches the server lists, the latest committed to first (app/git/status.py's MOST_LISTED). */
const LISTED = 50

interface Props {
  projectId: string
  git: Git
  /** The button that opens it: its class, its title and what it says. */
  className: string
  title: string
  children: ReactNode
  /** Asked to open from elsewhere (All commands' Switch branch and New branch - on its form where `naming`), once each. */
  asked?: { n: number; naming: boolean } | null
}

/**
 * The branch picker, as an editor has it (0.1.11): from the project's panel and from Source control's branch. A field
 * that filters, New branch, and the local branches - the one the project is on marked, a click or Enter switches to
 * another, and one that cannot be switched to says why. Arrows move, Esc or a click elsewhere closes; the rest of
 * what git knows is on Source control's full page.
 */
export function BranchPicker({ projectId, git, className, title, children, asked }: Props) {
  // K-git-not: New branch, folded until its row is picked.
  const [naming, setNaming] = useState(false)
  // (an ask made before it was drawn is not one for it)
  const [took, setTook] = useState(asked?.n ?? 0)
  const [nameAsked, setNameAsked] = useState(false)
  const form = useRef<HTMLFormElement>(null)
  const field = useRef<HTMLInputElement>(null)
  // The panel takes Esc first: in the open New branch it folds that, not the picker.
  const { open, setOpen, close, button, panel } = usePanel(() => {
    if (!naming || !form.current?.contains(document.activeElement)) return true
    setNaming(false)
    field.current?.focus()
    return false
  })
  useWatch(open)
  if (asked && asked.n !== took) {
    setTook(asked.n)
    setNameAsked(asked.naming)
    setOpen(true)
  }
  // (New branch once the picker took the focus as it opened - its field's, else the name's empty field folds again)
  useEffect(() => {
    if (!open || !nameAsked) return
    setNameAsked(false)
    setNaming(true)
  }, [open, nameAsked])
  const id = useId()
  const { switching, refused, switchTo } = useSwitch(projectId)
  const done = () => {
    setNaming(false)
    close()
  }
  return (
    <>
      <button
        ref={button}
        type="button"
        className={className}
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-controls={open ? id : undefined}
        title={title}
        onClick={() => (open ? done() : setOpen(true))}
      >
        {children}
      </button>
      {open && (
        <div
          ref={panel}
          id={id}
          tabIndex={-1}
          role="dialog"
          aria-label="Switch to a branch"
          className="allow-list-panel git-pick"
        >
          <Branches
            git={git}
            field={field}
            busy={switching}
            onNew={() => setNaming(true)}
            onPick={row => (row.here ? done() : switchTo(row.name, false, done))}
          >
            {naming && (
              <NewBranch
                form={form}
                blocked={git.switch_blocked}
                busy={switching}
                onMake={name => switchTo(name, true, done)}
                onFold={() => setNaming(false)}
              />
            )}
            {refused && (
              <p role="alert" className="git-note">
                {refused}
              </p>
            )}
          </Branches>
        </div>
      )}
    </>
  )
}

/** The field and the list under it: what is typed filters the rows, the arrows move among them, Enter picks. */
function Branches({
  git,
  field,
  busy,
  onNew,
  onPick,
  children,
}: {
  git: Git
  field: RefObject<HTMLInputElement | null>
  busy: boolean
  onNew: () => void
  onPick: (row: PickRow) => void
  children: ReactNode
}) {
  const [words, setWords] = useState('')
  // The row the arrows are on, by its branch's name (New branch's: ''): a list read again in another order keeps it.
  // (one gone, or filtered out: the first)
  const [at, setAt] = useState('')
  const list = useId()
  // (after the panel took the focus as it opened: `usePanel`)
  useEffect(() => field.current?.focus(), [field])
  const wanted = fold(words.trim())
  // (null: New branch)
  const shown = [null, ...pickRows(git)].filter(row => fold(row ? row.name : NEW).includes(wanted))
  const active = Math.max(
    0,
    shown.findIndex(row => (row?.name ?? '') === at),
  )
  const why = (row: PickRow | null) => (row ? row.why : git.switch_blocked)
  const pick = (row: PickRow | null | undefined) => {
    if (row === undefined || why(row) || (busy && !row?.here)) return
    if (row) onPick(row)
    else onNew()
  }
  const onKeyDown = (event: KeyboardEvent) => {
    if (shown.length === 0) return
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      setAt(shown[(active + (event.key === 'ArrowDown' ? 1 : shown.length - 1)) % shown.length]?.name ?? '')
    } else if (event.key === 'Enter') {
      event.preventDefault()
      pick(shown[active])
    }
  }
  // What is said beside the rows, each read with the field: why nothing switches now; under them, that nothing fits
  // what is typed, and that the list stops at the server's latest.
  const notes = {
    blocked: git.switch_blocked && `Can't switch branches now: ${git.switch_blocked}.`,
    none: shown.length === 0 && 'No branch matches.',
    more: git.branches.length >= LISTED && `Only the ${LISTED} most recent are listed.`,
  }
  const note = (key: keyof typeof notes) =>
    notes[key] && (
      <p id={`${list}-${key}`} className="muted git-note">
        {notes[key]}
      </p>
    )
  const described = Object.entries(notes).flatMap(([key, said]) => (said ? [`${list}-${key}`] : []))
  return (
    <>
      <input
        ref={field}
        className="input"
        role="combobox"
        aria-label="Switch to a branch"
        aria-expanded="true"
        aria-controls={list}
        aria-autocomplete="list"
        aria-activedescendant={shown.length > 0 ? `${list}-${active}` : undefined}
        aria-describedby={described.join(' ') || undefined}
        placeholder="Switch to a branch…"
        value={words}
        onChange={event => {
          setWords(event.target.value)
          setAt('')
        }}
        onKeyDown={onKeyDown}
      />
      {note('blocked')}
      {children}
      <ul id={list} role="listbox" aria-label="Branches" className="palette-list">
        {shown.map((row, index) => (
          <Option
            key={row?.name ?? ''}
            id={`${list}-${index}`}
            row={row}
            // (the heading over the first branch)
            first={!!row && !shown[index - 1]}
            active={index === active}
            off={!!why(row) || (busy && !row?.here)}
            title={
              why(row) ??
              (row
                ? row.here
                  ? 'the project is on it'
                  : `the project goes onto ${row.name}`
                : `a branch made where ${git.branch || 'the project'} stands, and the project onto it`)
            }
            onPick={() => pick(row)}
          />
        ))}
      </ul>
      {note('none')}
      {note('more')}
    </>
  )
}

/** One row of the list: New branch, or a branch - the one the project is on with its mark. */
function Option({
  id,
  row,
  first,
  active,
  off,
  title,
  onPick,
}: {
  id: string
  row: PickRow | null
  first: boolean
  active: boolean
  off: boolean
  title: string
  onPick: () => void
}) {
  return (
    <>
      {first && (
        <li role="presentation" className="kicker git-pick-head">
          Branches
        </li>
      )}
      <li
        id={id}
        role="option"
        aria-selected={active}
        aria-disabled={off || undefined}
        aria-current={row?.here || undefined}
        className="palette-row"
        title={title}
        ref={active ? shown => shown?.scrollIntoView?.({ block: 'nearest' }) : undefined}
        // (A click keeps the focus in the field until it picks.)
        onMouseDown={event => event.preventDefault()}
        onClick={onPick}
      >
        {row && (
          <span className="git-pick-mark" aria-hidden>
            {row.here && <Check size={12} weight="bold" />}
          </span>
        )}
        <span className={`palette-name${row ? ' mono' : ''}`}>{row ? row.name : NEW}</span>
        {row?.note && <span className="muted palette-kind">{row.note}</span>}
      </li>
    </>
  )
}

/** K-git-not: New branch, opened from its row - its name and Create: made where the project stands, and the project onto it. */
function NewBranch({
  form,
  blocked,
  busy,
  onMake,
  onFold,
}: {
  form: RefObject<HTMLFormElement | null>
  blocked: string | null
  busy: boolean
  onMake: (name: string) => void
  onFold: () => void
}) {
  const [made, setMade] = useState('')
  return (
    <form
      ref={form}
      className="git-new"
      onSubmit={event => {
        event.preventDefault()
        onMake(made.trim())
      }}
      // (left empty: folded again)
      onBlur={event => {
        if (!made.trim() && !event.currentTarget.contains(event.relatedTarget)) onFold()
      }}
    >
      <input
        className="mono"
        aria-label="New branch name"
        placeholder="new-branch-name"
        value={made}
        maxLength={200}
        autoFocus
        onChange={event => setMade(event.target.value)}
      />
      <button
        type="submit"
        className="btn btn-small"
        disabled={busy || !!blocked || !made.trim()}
        title={blocked ?? undefined}
      >
        Create
      </button>
    </form>
  )
}
