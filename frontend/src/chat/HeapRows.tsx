import { type ReactNode, useState } from 'react'
import type { FileChange, ToolCall } from '../api/types'
import { type Heap, heapsOf } from './heaps'

interface Props {
  calls: ToolCall[]
  fileChanges: FileChange[]
  /** A call's row, as the list shows it. */
  children: (call: ToolCall) => ReactNode
}

/** An agent's calls, a row each - but a heap of files made, or deleted, at one look one line, which opens to their rows. */
export function HeapRows({ calls, fileChanges, children }: Props) {
  return heapsOf(calls, fileChanges).map(one =>
    'line' in one ? <HeapLine key={one.calls[0].id} heap={one} row={children} /> : children(one),
  )
}

function HeapLine({ heap, row }: { heap: Heap; row: Props['children'] }) {
  const [open, setOpen] = useState(false)
  return (
    <details className="more" open={open} onToggle={e => setOpen(e.currentTarget.open)}>
      <summary>{heap.line}</summary>
      {open && heap.calls.map(row)}
    </details>
  )
}
