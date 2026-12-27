import { Command as CommandIcon, X } from '@phosphor-icons/react'
import { Fragment, useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import { commandsOf, found, type Command } from './commands'
import type { Repo } from './repo'
import { useGit } from './scm'

/**
 * All commands: everything that works here now, in plain sentences with git's own form beside them - found by either.
 * Arrows move, Enter does it, Esc closes. One that cannot be done now stays in the list and says why.
 */
export function CommandsDialog({ repo }: { repo: Repo }) {
  const [open, setOpen] = useState(false)
  const button = useRef<HTMLButtonElement>(null)
  const top = useGit(repo.projectId)
  const close = () => {
    setOpen(false)
    button.current?.focus()
  }
  return (
    <>
      <button ref={button} type="button" className="btn" aria-haspopup="dialog" onClick={() => setOpen(true)}>
        <CommandIcon size={15} aria-hidden />
        All commands
      </button>
      {open && <Dialog commands={commandsOf(repo, top)} working={repo.actions.working} onClose={close} />}
    </>
  )
}

function Dialog({ commands, working, onClose }: { commands: Command[]; working: boolean; onClose: () => void }) {
  const [words, setWords] = useState('')
  // (kept by its name: git read again meanwhile may put others before it - gone, nothing is chosen for you)
  const [at, setAt] = useState(commands[0]?.name)
  const list = useId()
  const shown = found(commands, words)
  const active = shown.findIndex(one => one.name === at)
  // (Esc is its own while it is open, before what stands under it hears it: as `Palette`)
  const closing = useRef(onClose)
  useEffect(() => {
    closing.current = onClose
  })
  useEffect(() => {
    const onEsc = (event: globalThis.KeyboardEvent) => {
      if (event.key !== 'Escape') return
      event.stopPropagation()
      closing.current()
    }
    window.addEventListener('keydown', onEsc, true)
    return () => window.removeEventListener('keydown', onEsc, true)
  }, [])
  const run = (one: Command | undefined) => {
    if (!one || one.why || working) return
    // (closed first, the focus on its button: what the command opens or asks takes it from there)
    onClose()
    one.act()
  }
  const onKeyDown = (event: KeyboardEvent) => {
    const step = { ArrowDown: 1, ArrowUp: active < 0 ? 0 : shown.length - 1 }[event.key]
    if (event.key === 'Tab') event.preventDefault() // the box and its list are all there is to it
    if (shown.length === 0) return
    if (step !== undefined) {
      event.preventDefault()
      setAt(shown[(active + step + shown.length) % shown.length].name)
    } else if (event.key === 'Enter') {
      event.preventDefault()
      if (!event.repeat) run(shown[active])
    }
  }
  return (
    <div className="palette-back" onMouseDown={event => event.target === event.currentTarget && onClose()}>
      <div className="palette scm-commands" role="dialog" aria-modal="true" aria-label="All commands">
        <header>
          <h2>All commands</h2>
          <button type="button" className="icon-btn" tabIndex={-1} aria-label="Close" title="Close" onClick={onClose}>
            <X size={16} />
          </button>
        </header>
        <input
          className="input"
          role="combobox"
          aria-label="Find a command"
          aria-expanded="true"
          aria-controls={list}
          aria-autocomplete="list"
          aria-activedescendant={active >= 0 ? `${list}-${active}` : undefined}
          placeholder="Say it in your words, or as git does"
          autoFocus
          value={words}
          onChange={event => {
            setWords(event.target.value)
            setAt(found(commands, event.target.value)[0]?.name)
          }}
          onKeyDown={onKeyDown}
        />
        <ul id={list} role="listbox" aria-label="Commands" className="palette-list">
          {shown.map((one, index) => (
            <Fragment key={`${one.group}:${one.name}`}>
              {/* (found by a word, they stand by how well they fit, not by group) */}
              {!words.trim() && one.group !== shown[index - 1]?.group && (
                <li role="presentation" className="scm-commands-group">
                  {one.group}
                </li>
              )}
              <li
                id={`${list}-${index}`}
                role="option"
                aria-selected={index === active}
                aria-disabled={!!one.why || undefined}
                className="palette-row"
                ref={index === active ? row => row?.scrollIntoView?.({ block: 'nearest' }) : undefined}
                // (A click keeps the focus in the box until it is done.)
                onMouseDown={event => event.preventDefault()}
                onClick={() => run(one)}
              >
                <span>
                  <b>{one.name}</b>
                  <small>{one.why ?? one.say}</small>
                </span>
                {one.form && <code>{one.form}</code>}
              </li>
            </Fragment>
          ))}
        </ul>
        {shown.length === 0 && <p className="scm-note">No command has this word.</p>}
      </div>
    </div>
  )
}
