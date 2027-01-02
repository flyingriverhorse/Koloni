import type { ReactNode } from 'react'

interface Props {
  /** What is so, in a plain line. */
  said?: string
  /** ...or that and the ways to go on (`GoOn`). */
  children?: ReactNode
  /** The one thing to do about it. */
  step?: string | null
  /** Where to see what is left of the plan (`planConsole`). */
  planLink?: string | null
  /** The provider's own words, folded. */
  raw?: string | null
  who: string | null
}

/** A plan at its limit: nothing broke, so it is told as a fact, not as a failure. */
export function LimitNote({ said, children, step, planLink, raw, who }: Props) {
  return (
    <div role="status" className="cmd-approval card-tell">
      {said && <p className="card-said">{said}</p>}
      {children}
      {step && <p className="card-said">{step}</p>}
      {planLink && (
        <a href={planLink} target="_blank" rel="noreferrer">
          See what is left in Alibaba's console
        </a>
      )}
      {raw && (
        <details className="card-more">
          <summary>What {who ?? 'its provider'} said</summary>
          <p className="card-said">{raw}</p>
        </details>
      )}
    </div>
  )
}
