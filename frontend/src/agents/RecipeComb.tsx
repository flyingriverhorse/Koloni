import { Handle, type Node, type NodeProps, Position, useUpdateNodeInternals } from '@xyflow/react'
import { useEffect } from 'react'
import { PLATE_H, PLATE_W, combShape, hexPoints, plateWords } from './combGeometry'
import { type AttachedKind, MARKS } from './recipeGraph'

export interface CombData extends Record<string, unknown> {
  kind: AttachedKind
  most: number
  rounds: number
  target: number | null | undefined
  /** Its step's name: in its accessible name, as its panel's title says it. */
  step: string
  chosen: boolean
  /** Its step's role is not here: no role for it. */
  warn: boolean
  readOnly: boolean
  onPick: () => void
  onTakeOff: () => void
}

const WORD: Record<AttachedKind, string> = { candidates: 'Candidates', evolve: 'Evolve' }

/**
 * Candidates or Evolve on the board, left of its step: one cell a candidate, one row a round (every cell empty: the editor never
 * runs it), the plate with its words, and the stem to the knob on the step's left edge. One button chooses it (its panel opens);
 * ✕ while chosen, or Delete on it, takes it off.
 */
export function RecipeComb({ id, data, width, height }: NodeProps<Node<CombData>>) {
  // Its knob read again as the comb grows or shrinks with how many and rounds: React Flow reads a handle's place only when told.
  const handlesChanged = useUpdateNodeInternals()
  useEffect(() => handlesChanged(id), [handlesChanged, id, width, height])
  const shape = combShape(data.most, data.rounds)
  const words = plateWords(data, data.warn)
  const name = `${WORD[data.kind]} on ${data.step}: ${words.slice(1).join(', ').replaceAll(' · ', ', ')}`
  const on = data.chosen ? ' on' : ''
  return (
    <div className={`recipe-comb${data.chosen ? ' recipe-comb-chosen' : ''}${data.warn ? ' recipe-comb-warned' : ''}`}>
      <svg width={width} height={height} aria-hidden="true">
        {data.chosen &&
          shape.cells.map(cell => (
            <polygon
              key={`h${cell.cx},${cell.cy}`}
              className="recipe-comb-halo"
              points={hexPoints(cell.cx, cell.cy, cell.r + 3)}
            />
          ))}
        {shape.cells.map(cell => (
          <polygon
            key={`${cell.cx},${cell.cy}`}
            className={`recipe-cell${on}`}
            points={hexPoints(cell.cx, cell.cy, cell.r)}
          />
        ))}
        {data.chosen && <polygon className="recipe-comb-halo recipe-plate-halo" points={shape.plate} />}
        <polygon className={`recipe-plate${on}`} points={shape.plate} />
        <text className="recipe-plate-head" x={shape.words.x} y={shape.words.y[0]} textAnchor="end">
          {data.warn ? '⚠' : MARKS[data.kind]} {words[0]}
        </text>
        <text className="recipe-plate-line" x={shape.words.x} y={shape.words.y[1]} textAnchor="end">
          {words[1]}
        </text>
        <text className="recipe-plate-line recipe-plate-last" x={shape.words.x} y={shape.words.y[2]} textAnchor="end">
          {words[2]}
        </text>
        <line className="recipe-stem" x1={shape.stem.x1} y1={shape.stem.y} x2={shape.stem.x2} y2={shape.stem.y} />
      </svg>
      <button
        type="button"
        className="recipe-comb-open"
        aria-label={name}
        aria-pressed={data.chosen}
        onClick={data.onPick}
        onKeyDown={e => {
          if ((e.key === 'Delete' || e.key === 'Backspace') && !data.readOnly) data.onTakeOff()
        }}
      />
      {data.chosen && !data.readOnly && (
        <button
          type="button"
          className="recipe-comb-off"
          // (On the plate's top-right corner.)
          style={{ left: PLATE_W - 16, top: (height ?? PLATE_H) / 2 - PLATE_H / 2 - 9 }}
          aria-label={`Take ${WORD[data.kind]} off ${data.step}`}
          title="Take it off"
          onClick={data.onTakeOff}
        >
          ✕
        </button>
      )}
      {/* The knob: dragged onto another step, what is attached moves there (not on a ready recipe). */}
      <Handle
        type="source"
        position={Position.Right}
        id="attach-out"
        className="recipe-knob"
        isConnectable={!data.readOnly}
        title={data.readOnly ? undefined : 'Drag to another step'}
      />
    </div>
  )
}
