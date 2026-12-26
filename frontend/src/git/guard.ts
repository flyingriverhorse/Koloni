/** How long after a button came to mean something else, or came to stand where another one stood, a press on it is not taken. */
const SETTLES = 700
const PRESSED = 'button, [role="option"]'

/** A button, and what pressing it means: its words, but for how many files or commits they count. */
interface Seen {
  button: Element | null
  means: string
}

const wordsOf = (one: Element | null) => one?.getAttribute('aria-label') ?? one?.textContent ?? ''
const buttonOf = (one: EventTarget | null) => (one instanceof Element ? one.closest(PRESSED) : null)
const meansOf = (words: string | null) => ` ${words ?? ''}`.replace(/ \d+( \w+)?(?=,| |$)/g, ' #')
const seen = (button: Element | null): Seen => ({ button, means: meansOf(wordsOf(button)) })
/** The button whose words this change made to mean something else. */
function reworded({ target, oldValue }: MutationRecord): Element | null {
  if (oldValue === null) return null
  const [one, words] =
    target instanceof Element ? [target, target.getAttribute('aria-label')] : [target.parentElement, target.nodeValue]
  return meansOf(oldValue) === meansOf(words) ? null : buttonOf(one)
}
/** Whether Enter here is a new line: in the message, without Ctrl or ⌘. */
const isNewLine = (event: KeyboardEvent) =>
  event.target instanceof HTMLTextAreaElement && !event.ctrlKey && !event.metaKey

/**
 * A press meant for one thing never does the next one: "Commit 2 files" is "Push 1 commit" once the commit is made, on
 * the same button, with the pointer and the focus still on it. In all of `place` a press counts only for the words the
 * button had as the press began; a key held down counts once; and for a short time after a button came to mean something
 * else - its words changed, or it moved under the pointer or was given the focus - a press on it is not taken.
 * Returns what ends it.
 */
export function guardPresses(place: HTMLElement): () => void {
  // (when each came to mean something else: for a press by the pointer, and by a key)
  const fresh = { pointer: new WeakMap<Element, number>(), key: new WeakMap<Element, number>() }
  let at: { x: number; y: number } | null = null
  let under = seen(null)
  let focused = seen(null)
  let press: { button: Element | null; words: string; by: keyof typeof fresh; began: number } | null = null
  let byEnter = false
  let held: EventTarget | null = null
  const isFresh = (one: Element, by: keyof typeof fresh, when: number) =>
    when - (fresh[by].get(one) ?? -Infinity) < SETTLES
  const begin = (button: Element | null, by: keyof typeof fresh) =>
    (press = { button, words: wordsOf(button), by, began: performance.now() })
  const stop = (event: Event) => {
    event.preventDefault()
    event.stopPropagation()
  }

  const onPointer = (event: PointerEvent) => {
    at = { x: event.clientX, y: event.clientY }
    under = seen(buttonOf(event.target))
    if (event.type !== 'pointerdown') return
    byEnter = false
    begin(under.button, 'pointer')
  }
  const onKey = (event: KeyboardEvent) => {
    const to = event.target as Element
    if (event.key !== 'Enter' && event.key !== ' ') {
      byEnter = false
      fresh.key.delete(to)
      return
    }
    // (held down: only new lines in the message, begun there, and spaces come again and again)
    if (!event.repeat) held = to
    const again = event.repeat && !(isNewLine(event) && to === held)
    if (event.key === 'Enter' && (again || isFresh(to, 'key', performance.now()))) return stop(event)
    if (event.repeat) return
    byEnter = event.key === 'Enter' || buttonOf(to) !== null
    begin(buttonOf(to), 'key')
  }
  // The focus put somewhere by what a key pressed: the next press of it was not meant for that.
  const onFocus = (event: FocusEvent) => {
    focused = seen(buttonOf(event.target))
    if (byEnter) fresh.key.set(event.target as Element, performance.now())
  }
  const onClick = (event: MouseEvent) => {
    const button = buttonOf(event.target)
    if (!button) return
    // (none begun on it: pressed by a program, a screen reader's say, on what has the focus)
    const { words, by, began } =
      press?.button === button ? press : { words: wordsOf(button), by: 'key' as const, began: performance.now() }
    press = null
    if (words !== wordsOf(button) || isFresh(button, by, began)) stop(event)
  }
  // Something was drawn anew: the buttons that say something else now, and the one that came under the pointer.
  const look = (records: MutationRecord[]) => {
    const now = performance.now()
    for (const button of records.map(reworded)) {
      if (!button) continue
      fresh.pointer.set(button, now)
      fresh.key.set(button, now)
    }
    const hit = at && document.elementFromPoint?.(at.x, at.y)
    const there = seen(hit && place.contains(hit) ? buttonOf(hit) : null)
    if (there.button && there.means !== under.means) fresh.pointer.set(there.button, now)
    under = there
    if (!focused.button?.isConnected) return
    const again = seen(focused.button)
    if (again.means !== focused.means) fresh.key.set(focused.button, now)
    focused = again
  }

  const drawn = new MutationObserver(look)
  drawn.observe(place, {
    subtree: true,
    childList: true,
    characterDataOldValue: true,
    attributeOldValue: true,
    attributeFilter: ['aria-label'],
  })
  const ends = new AbortController()
  const on = { capture: true, signal: ends.signal }
  for (const type of ['pointerdown', 'pointermove', 'pointerover'] as const) place.addEventListener(type, onPointer, on)
  place.addEventListener('keydown', onKey, on)
  place.addEventListener('focusin', onFocus, on)
  place.addEventListener('click', onClick, on)
  return () => {
    drawn.disconnect()
    ends.abort()
  }
}
