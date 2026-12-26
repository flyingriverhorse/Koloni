import type { MemoryRecord } from '../api/types'

type Way = NonNullable<MemoryRecord['ways']>[number]

/** One way: its place and score where it was measured, else why not; what it changed and its branch. */
function One({ way }: { way: Way }) {
  const { place, score, tied, why, change, branch } = way
  return (
    <li>
      <span className="way-place">{place === null ? '–' : `${place}.`}</span>
      <span>
        {way.name}: {score === null ? `no score, ${why}` : <b>score {score}</b>}
        {tied && ', the same as another'}
        <span className="sentence-facts">{[change, branch && `branch ${branch}`].filter(Boolean).join(' · ')}</span>
      </span>
    </li>
  )
}

/**
 * The ways candidates tried a job, under the sentence the Orchestrator kept of them: KOLONİ's own record, none of it the
 * model's words. A way with no score has no place, and none is called the best.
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
      <p className="sentence-facts">
        {ways.some(way => way.score !== null)
          ? 'A score is what the project’s measure command printed on that branch.'
          : 'None has a score, so KOLONİ puts none before another.'}
        {ways.some(way => way.tied) && ' Of equal scores the smaller change stands first.'}
      </p>
    </div>
  )
}
