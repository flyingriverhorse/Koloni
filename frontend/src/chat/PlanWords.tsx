import { memo } from 'react'
import { Markdown } from './Markdown'
import { planParts } from './planText'

/** A plan's words: what the user decides on, and under it, folded, what the one who does the work needs (`planParts`). */
export const PlanText = memo(function PlanText({ children, written = false }: { children: string; written?: boolean }) {
  const { plain, details } = planParts(children)
  return (
    <>
      <Markdown written={written}>{plain}</Markdown>
      {details && <PlanDetails>{details}</PlanDetails>}
    </>
  )
})

export function PlanDetails({ children, title = 'Details' }: { children: string; title?: string }) {
  return (
    <details className="card-more">
      <summary>{title}</summary>
      <div className="markdown">
        <Markdown>{children}</Markdown>
      </div>
    </details>
  )
}
