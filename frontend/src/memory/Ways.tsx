import type { MemoryRecord } from '../api/types'

type Way = NonNullable<MemoryRecord['ways']>[number]

/** One way: what was measured of it, or why nothing is known of it; what it changed and its branch. */
function One({ way }: { way: Way }) {
  const { name, values = [], why, change, branch } = way
  return (
    <li>
      {[name, why ?? values.join('; ')].filter(Boolean).join(': ')}
      <span className="sentence-facts">{[change, branch && `branch ${branch}`].filter(Boolean).join(' · ')}</span>
    </li>
  )
}

/**
 * The ways a job was tried, under the sentence the Orchestrator kept of them: KOLONİ's own record, none of it the
 * model's words. As they were opened: none is called the best.
 */
export function Ways({ ways = [] }: { ways?: Way[] }) {
  if (ways.length === 0) return null
  const rounds = [...new Set(ways.map(way => way.round))]
  return (
    <div className="ways">
      <h4>The ways tried, from KOLONİ’s own record</h4>
      {rounds.map(round => (
        <div key={round}>
          {rounds.length > 1 && <p className="sentence-facts">Round {round}</p>}
          <ul aria-label={rounds.length > 1 ? `Ways of round ${round}` : 'Ways tried'}>
            {ways.map((way, at) => way.round === round && <One key={at} way={way} />)}
          </ul>
        </div>
      ))}
    </div>
  )
}
