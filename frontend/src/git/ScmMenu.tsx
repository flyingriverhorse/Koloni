import { useId, type KeyboardEvent, type ReactNode } from 'react'
import { usePanel } from '../shell/usePanel'

/**
 * An entry of a menu of the bar: a way to do something - off, with why, where it cannot be done now, and the rule it
 * holds to under its name - or a choice that is ticked or not (it stays ticked till it is clicked again).
 */
export type Entry =
  { name: string; act: () => void; why?: string; rule?: string } | { name: string; act: () => void; checked: boolean }
/** A menu's entries in groups, one under another - with a small heading where the group has one. */
export type Group = { head?: string; entries: Entry[] }

/** Up and down move between a menu's entries (as memory/records.tsx's menus do), over the groups. */
function moveFocus(event: KeyboardEvent<HTMLDivElement>) {
  const step = ({ ArrowDown: 1, ArrowUp: -1 } as Record<string, number>)[event.key]
  if (!step) return
  event.preventDefault()
  const items = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('[role^="menuitem"]'))
  const at = items.indexOf(document.activeElement as HTMLElement)
  items[at < 0 ? (step > 0 ? 0 : items.length - 1) : (at + step + items.length) % items.length]?.focus()
}

/**
 * A button that opens a menu (`usePanel`: Esc or a click elsewhere closes it, the focus back on the button) - one
 * flat list, its groups under small headings. An entry off stays in the list, says why under its name and does nothing
 * when picked; all are off while a request of the bar is on its way (`working`).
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
  // (why it is off, and its rule, each once: the rule broken is the reason)
  const note = [...new Set([entry.why, entry.rule])].filter(Boolean).join(' ')
  const off = entry.why !== undefined || working
  return (
    <button
      type="button"
      role="menuitem"
      aria-label={entry.name}
      aria-describedby={note ? id : undefined}
      aria-disabled={off || undefined}
      onClick={() => {
        if (off) return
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
    </button>
  )
}
