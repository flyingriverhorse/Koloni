import type { KeyboardEvent } from 'react'
import { usePanel } from '../shell/usePanel'

/** Up and down move between a menu's items. */
function moveFocus(event: KeyboardEvent<HTMLDivElement>) {
  const step = ({ ArrowDown: 1, ArrowUp: -1 } as Record<string, number>)[event.key]
  if (!step) return
  event.preventDefault()
  const items = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('[role="menuitem"]'))
  const at = items.indexOf(document.activeElement as HTMLElement)
  items[at < 0 ? (step > 0 ? 0 : items.length - 1) : (at + step + items.length) % items.length]?.focus()
}

/** The page's less frequent actions, behind one quiet button. */
export function MoreMenu({ items }: { items: { name: string; why: string; act: () => void }[] }) {
  const { open, setOpen, close, button, panel } = usePanel()
  return (
    <>
      <button
        ref={button}
        type="button"
        className="memory-more"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => (open ? close() : setOpen(true))}
      >
        More
      </button>
      {open && (
        <div
          ref={panel}
          tabIndex={-1}
          className="allow-list-panel msg-menu"
          role="menu"
          aria-label="More"
          onKeyDown={moveFocus}
        >
          {items.map(({ name, why, act }) => (
            <button
              key={name}
              type="button"
              role="menuitem"
              title={why}
              onClick={() => {
                close()
                act()
              }}
            >
              {name}
            </button>
          ))}
        </div>
      )}
    </>
  )
}
