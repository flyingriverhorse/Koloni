import {
  createContext,
  type KeyboardEvent,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from 'react'
import { useConfirm } from './Confirm'

/** What Tab can reach in a window. */
const REACHABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

/** Where the focus goes when what opened the window is gone (its list regrouped): the open project's tab, else the
 *  page's main region. */
const fallback = () =>
  document.querySelector<HTMLElement>('.open-chat-open [role="tab"]') ?? document.querySelector<HTMLElement>('.main')

/** The first or the last control Tab reaches in the window (the window itself, where it has none). */
function edge(box: HTMLElement, last: boolean) {
  const all = Array.from(box.querySelectorAll<HTMLElement>(REACHABLE)).filter(one => !one.closest('[hidden]'))
  return (last ? all.at(-1) : all[0]) ?? box
}

/**
 * A window over the app (0.1.11: the Project page, a plain chat's runs), on `.dialog-back` as the Models page's provider
 * window and the folder browser are: modal - Tab stays inside it, the page behind does not scroll; it takes the focus
 * when it opens and gives it back to what opened it (or, that gone, to the open project's tab). Esc, a click on the
 * dimmed back and its own ✕ all ask `onDismiss`, which decides: what is typed and not saved - its Save's, and a field
 * with a button of its own (`useDraft`) - is asked about first. (Opening a chat of another folder closes the window
 * with its project; what was not saved in it is not kept.) `hidden`: kept, not shown - left for Settings by a link in
 * it, so what is typed in it stays, as Settings keeps its sections.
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
    const inside = (at: EventTarget | null) => at instanceof Node && !!box.current?.contains(at)
    // The focus fallen out of it - to nowhere (a rule's ✕ removed, a question answered), or behind it: Tab brings it
    // back in, and Esc is the window's alone (a panel behind that hears Esc with the focus nowhere does not close too).
    // (Ctrl+K's box, over it, keeps its own keys.)
    const out = () => {
      const at = document.activeElement
      return !inside(at) && (!at || at === document.body || !at.closest('[role="dialog"], [role="alertdialog"]'))
    }
    const onCapture = (event: globalThis.KeyboardEvent) => {
      if (!box.current || !out() || (event.key !== 'Tab' && event.key !== 'Escape')) return
      event.preventDefault()
      event.stopPropagation()
      if (event.key === 'Tab') edge(box.current, event.shiftKey).focus()
      else dismiss.current()
    }
    // In it: a question's own Esc, in it, is its no - it marks the key taken.
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key !== 'Escape' || event.defaultPrevented || !inside(event.target)) return
      event.preventDefault()
      dismiss.current()
    }
    document.addEventListener('keydown', onCapture, true)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onCapture, true)
      document.removeEventListener('keydown', onKey)
      page.style.overflow = scroll
      ;(back?.isConnected && back !== document.body ? back : fallback())?.focus({ preventScroll: true })
    }
  }, [hidden])
  // Tab from its last control goes to its first, Shift+Tab from its first to its last.
  const trap = (event: KeyboardEvent) => {
    if (event.key !== 'Tab' || !box.current) return
    const [first, last] = [edge(box.current, false), edge(box.current, true)]
    const at = document.activeElement
    if (event.shiftKey && (at === first || at === box.current)) {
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

/** A window's forms with a button of their own say here whether something is typed in them (`useDraft`). */
const Drafts = createContext<((key: string, typed: boolean) => void) | null>(null)
export const DraftsProvider = Drafts.Provider

/** The window's side: whether any of its forms holds something typed, and what they report to. */
export function useDrafts() {
  const [typed, setTyped] = useState<ReadonlySet<string>>(new Set())
  const report = useCallback(
    (key: string, on: boolean) =>
      setTyped(was => {
        if (was.has(key) === on) return was
        const next = new Set(was)
        if (on) next.add(key)
        else next.delete(key)
        return next
      }),
    [],
  )
  return { typed: typed.size > 0, report }
}

/** A form's side: something typed in it and not added yet - closing its window asks first. Outside a window, nothing. */
export function useDraft(typed: boolean) {
  const report = useContext(Drafts)
  const key = useId()
  useEffect(() => {
    report?.(key, typed)
    return () => report?.(key, false)
  }, [report, key, typed])
}

/** Closing a window - its ✕, Esc, a click beside it: with something in it not saved, or typed and not added, asked
 *  first ("Close without saving what you changed?" - Keep editing keeps it all). */
export function useClosing(unsaved: boolean, onClose: () => void) {
  const confirm = useConfirm()
  const dismiss = () => {
    if (confirm.asking) confirm.cancel()
    else if (unsaved) confirm.ask('Close without saving what you changed?', 'Close without saving', onClose)
    else onClose()
  }
  return { dismiss, question: confirm.shown() }
}
