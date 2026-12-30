import { AGENT_STATUS } from '../agents/agentStatus'
import { FoundMark } from '../agents/FoundMark'
import type { FoundLook } from '../agents/foundWords'
import { StatusLabel } from '../shell/StatusLabel'
import { DASH } from './layout'

/** The lines of the canvas, drawn as CanvasView draws them: dash, colour, width, and what each says. */
const LINES: [dash: string | undefined, colour: string, width: number, what: string][] = [
  ['5', 'var(--accent)', 2, 'At work: its dashes move'],
  [
    undefined,
    'var(--border-strong)',
    1.5,
    'The work: from your message to the Orchestrator, and from an agent to the answer its report woke',
  ],
  [DASH.spawn, 'var(--border-strong)', 1.5, 'Handed to a sub-agent'],
  [undefined, 'var(--border-strong)', 1.8, 'Between two steps: what the lower one waits for is done'],
  [DASH.step, 'var(--border-strong)', 1.8, 'Between two steps: what the lower one waits for is not done yet'],
  [
    DASH.plan,
    'var(--border-strong)',
    1.5,
    'From your message to its plan, and from an approved plan to the Orchestrator that carries it out',
  ],
  [
    DASH.talk,
    'var(--member-line)',
    1.5,
    'A member’s line to its discussion: round the members beside it and in, with an arrow',
  ],
  [
    undefined,
    'var(--accent)',
    2,
    'To a card: from the Orchestrator to Everyone’s card; from an agent to what it made (dotted: from an agent to what it shared, noted and remembered)',
  ],
  [DASH.handed, 'var(--accent)', 1.5, 'From a file you attached to the agent it was handed to (its dashes never move)'],
  [DASH.waits, 'var(--border-strong)', 1, 'Waits for a file another agent holds'],
  [
    DASH.findings,
    'var(--accent)',
    1.5,
    'Findings handed on: from the agent - or the step - that found them to the one that mends them, and how far that is. It moves while they are being mended, and is gone once that agent, or a new one of its role, has looked again. On a map of steps it stays then, thin and grey: “2 findings, then 1” went back in two rounds',
  ],
  [
    DASH.talkLine,
    'var(--tool-team)',
    2,
    'Talk between two agents: on the line that already joins them, or else on a line of its own - “💬 2 messages”. A line of its own has its pair’s colour (talk on a line already there keeps that line’s), and a click shows what was said',
  ],
]

/** What the mark beside findings says, here and in the chat. */
const FOUND: [look: FoundLook, what: string][] = [
  ['open', 'Must change, and nobody is on it, or has said a word about it'],
  ['mending', 'Being mended now'],
  ['done', 'All of it is mended. Or nothing was found'],
  ['left', 'Settled, and some of it left on purpose: “3 findings: 1 mended, 2 left on purpose”'],
  ['quiet', 'Only suggestions are open, or a later look goes on with it'],
]

/** What the canvas's colours, lines and signs mean, at a glance (the "?" among its buttons). */
export function Legend() {
  return (
    <>
      <div className="kicker">An agent’s state</div>
      <ul className="legend-list legend-states">
        {/* Each word once: a sub-agent asked for and a lead that asks both wait for you. */}
        {[...new Map(Object.values(AGENT_STATUS))].map(([label, colour]) => (
          <li key={label}>
            <StatusLabel color={colour}>{label}</StatusLabel>
          </li>
        ))}
      </ul>
      <div className="kicker">Around a node</div>
      <ul className="legend-list">
        <li>
          <span className="legend-ring legend-ring-running" aria-hidden /> At work
        </li>
        <li>
          <span className="legend-ring legend-ring-approval" aria-hidden /> Waits for you
        </li>
      </ul>
      <div className="kicker">What an agent found</div>
      <ul className="legend-list">
        {FOUND.map(([look, what]) => (
          <li key={look}>
            <FoundMark look={look} /> {what}
          </li>
        ))}
      </ul>
      <div className="kicker">Lines</div>
      <ul className="legend-list">
        {LINES.map(([dash, colour, width, what]) => (
          <li key={what}>
            <svg width="36" height="8" aria-hidden>
              <line x1="0" y1="4" x2="36" y2="4" stroke={colour} strokeWidth={width} strokeDasharray={dash} />
            </svg>
            {what}
          </li>
        ))}
      </ul>
      <div className="kicker">Signs on an agent</div>
      <ul className="legend-list">
        <li>
          <span className="tag tag-warn">N× same error</span> The same failure or result from its own tool calls,
          counted
        </li>
      </ul>
    </>
  )
}
