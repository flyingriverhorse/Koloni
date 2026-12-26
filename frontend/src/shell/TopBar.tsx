import { type ReactNode, useLayoutEffect, useRef } from 'react'

/** How many steps the strip gives way in (theme/bar.css `data-fit`). */
const STEPS = 5

/**
 * The thin strip over every page: at its left what is left of the plans, at its right the state, Stop, the bell and Help.
 * It keeps to one line: with no room, its lesser things give way one step at a time - the tokens, the plans' names cut
 * short, then gone, then all plans but the one with the least left, and last who it is that works or waits, and Stop's word.
 */
export function TopBar({ plans, children }: { plans: ReactNode; children: ReactNode }) {
  const strip = useRef<HTMLElement>(null)
  const left = useRef<HTMLDivElement>(null)
  const right = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    if (typeof ResizeObserver === 'undefined') return
    const fit = () => {
      const [bar, one, other] = [strip.current, left.current, right.current]
      if (!bar || !one || !other) return
      // (From the widest each time: the same widths always end at the same step.)
      for (let step = 0; step <= STEPS; step++) {
        bar.dataset.fit = `${step}`
        if (one.scrollWidth + other.scrollWidth + 32 <= bar.clientWidth) return
      }
    }
    const watch = new ResizeObserver(fit)
    for (const box of [strip, left, right]) watch.observe(box.current!)
    return () => watch.disconnect()
  }, [])
  return (
    <header ref={strip} className="topbar">
      <div ref={left} className="topbar-left">
        {plans}
      </div>
      <div ref={right} className="topbar-right">
        {children}
      </div>
    </header>
  )
}
