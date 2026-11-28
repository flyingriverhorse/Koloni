import { useId, type FocusEvent, type KeyboardEvent, type ReactNode } from 'react'
import { usePanel } from '../shell/usePanel'

/**
 * An entry of a menu of the bar: a way to do something - off, with why, where it cannot be done now, the rule it holds
 * to under its name, and the choices it is made with (`ticked`: "signed off · no hooks") - or a choice that is ticked
 * or not (it stays ticked till it is clicked again).
 */
export type Entry =
  | { name: string; act: () => void; why?: string; rule?: string; ticked?: string }
  | { name: string; act: () => void; checked: boolean }
/** A menu's entries in groups, one under another - with a small heading where the group has one. */
export type Group = { head?: string; entries: Entry[] }

/** Why an entry that could be done is off: a request of the bar is on its way. */
const WAIT = 'Wait for what is running to end.'

/** Up and down move between a menu's entries (as memory/records.tsx's menus do), over the groups; Home and End to the ends. */
function moveFocus(event: KeyboardEvent<HTMLDivElement>) {
  const items = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('[role^="menuitem"]'))
  const at = items.indexOf(document.activeElement as HTMLElement)
  const last = items.length - 1
  const to = (
    {
      ArrowDown: at < 0 ? 0 : (at + 1) % items.length,
      ArrowUp: at < 0 ? last : (at + last) % items.length,
      Home: 0,
      End: last,
    } as Record<string, number>
  )[event.key]
  if (to === undefined) return
  event.preventDefault()
  items[to]?.focus()
}

/**
 * A button that opens a menu (`usePanel`: Esc or a click elsewhere closes it, the focus back on the button) - one
 * flat list, its groups under small headings. An entry off stays in the list, says why under its name and does nothing
 * when picked; all are off while a request of the bar is on its way (`working`). The focus gone elsewhere (Tab) closes
 * it too: one menu of the bar open at a time.
 */
export function MenuButton({
  label,
  title,
  className,
  groups,
  working = false,
  children,
}: {
  label: string
  title: string
  className: string
  groups: Group[]
  working?: boolean
  children: ReactNode
}) {
  const { open, setOpen, close, button, panel } = usePanel()
  const id = useId()
  // (not `close`: it would take the focus back from where it went)
  const onBlur = (event: FocusEvent<HTMLDivElement>) => {
    const to = event.relatedTarget
    if (to && !event.currentTarget.contains(to) && !button.current?.contains(to)) setOpen(false)
  }
  return (
    <>
      <button
        ref={button}
        type="button"
        className={className}
        aria-label={label}
        title={title}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => (open ? close() : setOpen(true))}
      >
        {children}
      </button>
      {open && (
        <div
          ref={panel}
          tabIndex={-1}
          className="allow-list-panel msg-menu scm-menu"
          role="menu"
          aria-label={label}
          onKeyDown={moveFocus}
          onBlur={onBlur}
        >
          {groups.map((group, g) => (
            <div
              key={g}
              role="group"
              aria-labelledby={group.head ? `${id}-${g}` : undefined}
              className="scm-menu-group"
            >
              {group.head && (
                <div id={`${id}-${g}`} aria-hidden className="kicker scm-menu-head">
                  {group.head}
                </div>
              )}
              {group.entries.map((entry, n) => (
                <MenuEntry key={entry.name} id={`${id}-${g}-${n}`} entry={entry} working={working} close={close} />
              ))}
            </div>
          ))}
        </div>
      )}
    </>
  )
}

/** One entry: a choice ticked or not (the menu stays open), or a way to do something (the menu closes first). */
function MenuEntry({ id, entry, working, close }: { id: string; entry: Entry; working: boolean; close: () => void }) {
  if ('checked' in entry)
    return (
      <button type="button" role="menuitemcheckbox" aria-checked={entry.checked} onClick={entry.act}>
        <span aria-hidden className="scm-check">
          {entry.checked ? '✓' : ''}
        </span>
        {entry.name}
      </button>
    )
  const why = entry.why ?? (working ? WAIT : undefined)
  // (why it is off, and its rule, each once: the rule broken is the reason)
  const note = [...new Set([why, entry.rule])].filter(Boolean).join(' ')
  const described = [note && id, entry.ticked && `${id}-t`].filter(Boolean).join(' ')
  return (
    <button
      type="button"
      role="menuitem"
      aria-label={entry.name}
      aria-describedby={described || undefined}
      aria-disabled={why !== undefined || undefined}
      onClick={() => {
        if (why !== undefined) return
        close()
        entry.act()
      }}
    >
      {entry.name}
      {note && (
        <small id={id} className="muted">
          {note}
        </small>
      )}
      {entry.ticked && (
        <small id={`${id}-t`} className="muted">
          {entry.ticked}
        </small>
      )}
    </button>
  )
}
