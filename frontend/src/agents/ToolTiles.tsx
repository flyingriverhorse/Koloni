import { Check } from '@phosphor-icons/react'
import type { CSSProperties } from 'react'
import { ROLE_TOOLS, type RoleTool, TOOL_GROUPS } from './roleTools'
import { type Here, unseen, withTools } from './sides'

/** A role's tools one by one, by group: a tile for each, pressed while the role has it. */
export function ToolTiles({
  tools,
  here,
  onTools,
}: {
  tools: string[]
  here: Here
  onTools: (tools: string[], words: string) => void
}) {
  const { groups = TOOL_GROUPS, off = [] } = here
  const hidden = unseen(tools, here)
  const tile = (tool: RoleTool) => {
    const on = tools.includes(tool.name)
    // The server keeps a role with at least one tool: the last one stays on.
    const keep = on && tools.length === 1
    return (
      <button
        key={tool.name}
        type="button"
        className={`tool-tile${on ? ' tool-tile-on' : ''}`}
        aria-pressed={on}
        aria-label={tool.label}
        aria-describedby={`tool-${tool.name}-line`}
        disabled={keep}
        title={keep ? 'A role needs at least one tool: turn another on first' : `${tool.name}: ${tool.hint}`}
        onClick={() => onTools(withTools(tools, [tool], !on), `${tool.label}: ${on ? 'off' : 'on'}`)}
      >
        <span className="tool-tile-name">
          {tool.label}
          <span className="tool-tile-check" aria-hidden="true">
            {on && <Check size={10} weight="bold" />}
          </span>
        </span>
        <span id={`tool-${tool.name}-line`} className="tool-tile-line">
          {tool.line}
          {off.includes(tool.name) && <span className="tool-tile-asks">off on the Tools page</span>}
        </span>
      </button>
    )
  }
  return (
    <>
      {groups.map(group => {
        const all = ROLE_TOOLS.filter(tool => tool.group === group)
        return (
          <div
            key={group}
            className="tool-block"
            style={{ '--c': `var(--tool-${group.toLowerCase()})` } as CSSProperties}
          >
            <h4>
              <span className="tool-mark" aria-hidden="true">
                {group[0]}
              </span>
              {group}
              <span className="muted">
                {all.filter(tool => tools.includes(tool.name)).length} of {all.length}
              </span>
            </h4>
            <div className="tool-tiles">{all.map(tile)}</div>
          </div>
        )
      })}
      {hidden.length > 0 && (
        <p className="muted provider-note">
          It also has {hidden.length} with no switch here: <span className="mono">{hidden.join(', ')}</span>
        </p>
      )}
    </>
  )
}
