import type { KeyboardEvent } from 'react'
import { type Part, PARTS, partId } from './memoryText'

/**
 * The Memory page's parts as tabs: what the project learned, your rules, and the sources to look things up in (what was
 * the Knowledge page; Ctrl+K's Knowledge opens it). `badges`: what a tab says after its name - a count, or what waits.
 */
export function MemoryParts({
  part,
  parts = PARTS.map(([one]) => one),
  onPart,
  badges,
}: {
  part: Part
  parts?: Part[]
  onPart: (part: Part) => void
  badges: Partial<Record<Part, string | null>>
}) {
  // The arrows go round, Home to the first and End to the last - on the tab that has the focus (the tablist itself takes none).
  const onKey = (event: KeyboardEvent<HTMLButtonElement>) => {
    const at = parts.indexOf(part)
    const to = (
      { ArrowRight: at + 1, ArrowLeft: at - 1 + parts.length, Home: 0, End: parts.length - 1 } as Record<string, number>
    )[event.key]
    if (to === undefined) return
    event.preventDefault()
    const next = parts[to % parts.length]
    onPart(next)
    document.getElementById(partId(next))?.focus()
  }
  return (
    <div role="tablist" aria-label="Memory’s parts" className="tabs memory-tabs">
      {PARTS.filter(([one]) => parts.includes(one)).map(([one, words]) => (
        <button
          key={one}
          id={partId(one)}
          type="button"
          role="tab"
          className="tab"
          aria-selected={one === part}
          aria-controls={`${partId(one)}-panel`}
          tabIndex={one === part ? 0 : -1}
          onClick={() => onPart(one)}
          onKeyDown={onKey}
        >
          {words}
          {badges[one] && (
            <>
              {' '}
              <span className="memory-badge">{badges[one]}</span>
            </>
          )}
        </button>
      ))}
    </div>
  )
}
