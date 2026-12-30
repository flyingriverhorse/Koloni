import { Handle, type Node, type NodeProps, Position } from '@xyflow/react'
import { type CSSProperties, useContext } from 'react'
import { noteId } from '../chat/talk'
import { useApp } from '../state/store'
import { PREVIEW_OF } from '../views/views'
import type { SharedData, SharedRow } from './sharedColumn'
import { NodeActions, ToggleGroup } from './toggleGroup'

interface RowsProps {
  data: SharedData
  onMemory?(): void
  onMore(): void
}
/** A card's rows, each opening what it names: a note, a file made, the memory. */
export function SharedRows({ data, onMemory, onMore }: RowsProps) {
  const row = (one: SharedRow, at: number) => {
    const kind = <span className={`shared-kind shared-kind-${one.kind}`}>{one.kind}</span>
    if (one.kind === 'notebook' && one.note) {
      const note = one.note
      return (
        <button
          key={at}
          type="button"
          className="shared-row nodrag"
          title={one.title}
          aria-label={`${one.text} - open it on the Talk tab`}
          onClick={() => useApp.getState().showChatTab('Talk', true, noteId(note))}
        >
          {kind}
          <span className="shared-said">{one.text}</span>
        </button>
      )
    }
    // K-belge-ciktilari: a file an agent made - its preview in the Workspace; "+N more" / "Fewer" unfold its card.
    if (one.kind === 'output' && one.path) {
      const path = one.path
      return (
        <button
          key={at}
          type="button"
          className="shared-row nodrag"
          title={one.title}
          aria-label={`Preview ${path} in the Workspace`}
          onClick={() => useApp.getState().openFiles(`${PREVIEW_OF}${path}`)}
        >
          <span className="shared-kind shared-kind-output">{one.what}</span>
          <span className="shared-name">{one.text}</span>
        </button>
      )
    }
    if (one.kind === 'more' && data.all)
      return (
        <button key={at} type="button" className="shared-row nodrag shared-more" onClick={onMore}>
          {one.text}
        </button>
      )
    if (one.kind === 'memory')
      return (
        <button
          key={at}
          type="button"
          className="shared-row nodrag"
          title={one.title}
          aria-label={`Memory: ${one.text} - open the Memory page`}
          onClick={onMemory}
        >
          {kind}
          <span className="shared-said">{one.text}</span>
        </button>
      )
    return (
      <div key={at} className="shared-row shared-more muted">
        {one.text}
      </div>
    )
  }
  return data.rows.map(row)
}

/**
 * What one agent (or everyone) noted and remembered in the turn, a card by its box: its notes - in full on hover, the
 * Talk tab at it on a click -, and the memory it was given, looked up and wrote to - the Memory page on a click. Its name
 * lights its agent. No fold, no close.
 */
export function SharedNode({ id, data }: NodeProps<Node<SharedData & Record<string, unknown>>>) {
  const { light, openMemory } = useContext(NodeActions)
  const toggle = useContext(ToggleGroup)
  const head = data.count ? `${data.who} · ${data.count}` : data.who
  return (
    <section
      className="shared-block"
      style={{ '--k': data.colour } as CSSProperties}
      aria-label={data.rows[0]?.kind === 'output' ? `${head}: what it made` : `${head}: shared, noted, remembered`}
    >
      {data.who && (
        <button
          type="button"
          className="shared-who nodrag"
          aria-label={`Show ${head}’s line`}
          onClick={() => light?.(id)}
        >
          <span className="shared-whose">{data.who}</span>
          {data.count && <span className="shared-count">· {data.count}</span>}
        </button>
      )}
      <SharedRows data={data} onMemory={openMemory} onMore={() => toggle(id)} />
      {/* (Where its line ends, for React Flow: the line itself runs where the layout put it.) */}
      <Handle type="target" position={Position.Left} isConnectable={false} className="shared-handle" />
    </section>
  )
}
