import { NodeToolbar } from '@xyflow/react'
import type { GraphEdge, GraphNode } from './deriveGraph'
import type { StepData } from './planMap'
import type { useDrawn } from './useDrawn'
import { type CanvasPut, saidOf } from './work'

interface Props {
  /** The box that is picked, while it is drawn. */
  node: GraphNode | undefined
  /** The turn's lines: what an agent's cards hang on. */
  edges: GraphEdge[]
  drawings: ReturnType<typeof useDrawn>
}

/** Something of it would be put away: a step's agents and words, an agent's cards. */
const canFold = ({ id, kind, data }: GraphNode, edges: GraphEdge[]) =>
  kind === 'step'
    ? (data as StepData).team.length > 0 || !!(data as StepData).said
    : edges.some(edge => edge.shared && edge.source === id)

/** What the user can do with a picked box of the work, beside opening it: no word of it changes. */
export function WorkTools({ node, edges, drawings }: Props) {
  if (!node || (node.kind !== 'step' && node.kind !== 'agent')) return null
  const own = saidOf(node, drawings.records)
  const set = (put: Omit<CanvasPut, 'id'>) => void drawings.keep(own?.id ?? node.id, put)
  const putBack = () => {
    // (The button goes: the keys go on at the box.)
    const box = document.getElementById(node.id) ?? document.querySelector(`.react-flow__node[data-id="${node.id}"]`)
    ;(box as HTMLElement | null)?.focus({ preventScroll: true })
    set({ in: null, at: null })
  }
  return (
    <NodeToolbar nodeId={node.id} isVisible align="end" offset={6} className="drawn-tools">
      <span>
        <button type="button" className="ag-pill" aria-pressed={!!own?.mark} onClick={() => set({ mark: !own?.mark })}>
          Mark
        </button>
        {(own?.fold || canFold(node, edges)) && (
          <button
            type="button"
            className="ag-pill"
            aria-pressed={!!own?.fold}
            onClick={() => set({ fold: !own?.fold })}
          >
            Fold
          </button>
        )}
        {(own?.at || own?.in) && (
          <button type="button" className="ag-pill" title="Back to its own place" onClick={putBack}>
            Put back
          </button>
        )}
      </span>
    </NodeToolbar>
  )
}
