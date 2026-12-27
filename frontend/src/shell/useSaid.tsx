import { type ReactNode, useCallback, useEffect, useRef, useState } from 'react'

/** How a deletion went, said in its card; it takes the focus where the button that asked for it is gone. */
export function useSaid(): { say: (text: string | null, bad?: boolean) => void; shown: ReactNode } {
  const [said, setSaid] = useState<{ text: string; bad: boolean } | null>(null)
  const at = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (said && (!document.activeElement || document.activeElement === document.body)) at.current?.focus()
  }, [said])
  const say = useCallback((text: string | null, bad = false) => setSaid(text === null ? null : { text, bad }), [])
  const shown = said && (
    <div ref={at} tabIndex={-1} role={said.bad ? 'alert' : 'status'} className={said.bad ? 'alert' : 'st-told'}>
      <p>{said.text}</p>
    </div>
  )
  return { say, shown }
}
