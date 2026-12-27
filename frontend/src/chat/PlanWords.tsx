import { memo } from 'react'
import { Markdown } from './Markdown'
import { askedIn, planParts } from './planText'

interface PlanTextProps {
  children: string
  written?: boolean
  /** The plan waits for the user's word: a question under its details stands open. */
  waits?: boolean
}

/** A plan's words: what the user decides on, and under it, folded, what the one who does the work needs (`planParts`). */
export const PlanText = memo(function PlanText({ children, written = false, waits = false }: PlanTextProps) {
  const { plain, details } = planParts(children)
  return (
    <>
      <Markdown written={written}>{plain}</Markdown>
      {details && waits && <Asked>{askedIn(details)}</Asked>}
      {details && <PlanDetails>{details}</PlanDetails>}
    </>
  )
})

/** What a plan asks where it is folded (`askedIn`), each by itself: a list's line keeps its number. */
export const Asked = ({ children }: { children: string[] }) =>
  children.map((words, at) => <Markdown key={at}>{words}</Markdown>)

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
