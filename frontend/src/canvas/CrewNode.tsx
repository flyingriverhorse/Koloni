import type { Node, NodeProps } from '@xyflow/react'
import { Position } from '@xyflow/react'
import { type CrewData, placesOf } from './bestWay'
import { Doors, StepAgent, hangsFrom } from './PlanNodes'
import './bestWay.css'

/** Those opened side by side for a step, or for none (bestWay.ts): the ways of a round of "Best way" in its frame. */
export function CrewNode({ data, sourcePosition }: NodeProps<Node<CrewData & Record<string, unknown>>>) {
  const { round, note, whole, team } = data
  const { boxes, lines, size } = placesOf(data, sourcePosition !== Position.Right)
  const name = round === null ? undefined : `Best way · round ${round}`
  return (
    <div className={name && 'way-frame'} style={size} role={name && 'group'} aria-label={name}>
      <Doors />
      <svg className="way-lines" aria-hidden>
        {lines.map(line => (
          <path key={line} d={line} />
        ))}
      </svg>
      {name && <b className="way-badge">{name}</b>}
      {note && (
        <span className="way-note" title={whole}>
          {note}
        </span>
      )}
      {team.map((one, i) => {
        const { x, y, width, height } = boxes[i]
        return (
          <StepAgent
            key={one.id}
            agent={one}
            up={hangsFrom(team, i)}
            at={{ position: 'absolute', left: x, top: y, width, height, margin: 0 }}
          />
        )
      })}
    </div>
  )
}
