import { type KeyboardEvent, type ReactNode, useEffect, useLayoutEffect, useRef } from 'react'

/** What Tab can reach in a window. */
const REACHABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

/**
 * A window over the app (0.1.11: the Project page, a plain chat's runs), on `.dialog-back` as the Models page's provider
 * window and the folder browser are: modal - Tab stays inside it, the page behind does not scroll; it takes the focus
 * when it opens and gives it back to what opened it. Esc, a click on the dimmed back and its own ✕ all ask
 * `onDismiss`, which decides: what is typed and not saved is asked about first, never dropped unasked. `hidden`: kept,
 * not shown - left for Settings by a link in it, so what is typed in it stays, as Settings keeps its sections.
 */
export function Modal({
  labelledBy,
  className,
  onDismiss,
  hidden = false,
  children,
}: {
  labelledBy: string
  className?: string
  hidden?: boolean
  onDismiss: () => void
  children: ReactNode
}) {
  const box = useRef<HTMLDivElement>(null)
  const dismiss = useRef(onDismiss)
  useLayoutEffect(() => {
    dismiss.current = onDismiss
  })
  useEffect(() => {
    if (hidden) return
    const back = document.activeElement as HTMLElement | null
    const page = document.documentElement
    const scroll = page.style.overflow
    page.style.overflow = 'hidden'
    box.current?.focus({ preventScroll: true })
    // In it, or nowhere (the focus lost with what it was on).
    const mine = (at: EventTarget | null) => at === document.body || (at instanceof Node && !!box.current?.contains(at))
    const onKey = (event: globalThis.KeyboardEvent) => {
      // (A question's own Esc, in it, is its no: it marks the key taken. One from something over it - Ctrl+K - is its own.)
      if (event.key !== 'Escape' || event.defaultPrevented || !mine(event.target)) return
      event.preventDefault()
      dismiss.current()
    }
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      page.style.overflow = scroll
      back?.focus({ preventScroll: true })
    }
  }, [hidden])
  const trap = (event: KeyboardEvent) => {
    if (event.key !== 'Tab' || !box.current) return
    const all = Array.from(box.current.querySelectorAll<HTMLElement>(REACHABLE)).filter(one => !one.closest('[hidden]'))
    const [first, last] = [all[0], all.at(-1)]
    const at = document.activeElement
    if (!first || !last) event.preventDefault()
    else if (event.shiftKey && (at === first || at === box.current)) {
      event.preventDefault()
      last.focus()
    } else if (!event.shiftKey && at === last) {
      event.preventDefault()
      first.focus()
    }
  }
  return (
    // (A press on the dimmed back, not one that began in the window and ended outside it.)
    <div
      className="dialog-back modal-back"
      hidden={hidden}
      onMouseDown={event => event.target === event.currentTarget && onDismiss()}
    >
      <div
        ref={box}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        className={`modal ${className ?? ''}`}
        onKeyDown={trap}
      >
        {children}
      </div>
    </div>
  )
}
