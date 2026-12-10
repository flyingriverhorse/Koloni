import { useId } from 'react'
import { MiddleCut } from '../shell/MiddleCut'
import { type DidLine, parseDid, type TestRun } from './didLine'

const many = (n: number, what: string) => `${n} ${what}${n === 1 ? '' : 's'}`

/**
 * The last test run in a few words: a ✓ or ✗ in the success or danger colour, the words saying it too. "✓ tests
 * passed" only of a run KOLONİ read as the whole suite; one that picked particular tests says so, and a test command
 * it could not read "a test command passed", muted - neither with a tick.
 */
function TestPart({ test }: { test: TestRun }) {
  if (test.verdict === 'picked') return <li>picked tests passed</li>
  if (test.verdict === 'plain') return <li className="muted">a test command passed</li>
  if (test.verdict === 'passed')
    return (
      <li className="did-ok">
        <span aria-hidden="true">✓ </span>tests passed
      </li>
    )
  if (test.verdict === 'failed')
    return (
      <li className="did-bad">
        <span aria-hidden="true">✗ </span>tests failed · {test.how}
      </li>
    )
  return <li>tests: {test.how === 'its exit was masked' ? 'no verdict, its exit was masked' : test.how}</li>
}

/**
 * What it wrote, under a small label, each name on a line of its own in mono, cut in the middle where it does not fit:
 * a name is never drawn as a result ("✓ tests passed" as a file's name is a name).
 */
function Written({ wrote }: { wrote: NonNullable<DidLine['wrote']> }) {
  if (!wrote.names.length) return null
  return (
    <li className="did-detail">
      <span className="muted">files it wrote</span>
      {wrote.names.map((name, i) => (
        <MiddleCut key={i} text={name} className="mono" />
      ))}
      {wrote.more > 0 && <span className="muted">+{wrote.more} more</span>}
    </li>
  )
}

/** The short parts of the line, in its order: the counts and how the last test run ended. */
function Counts({ did }: { did: DidLine }) {
  return (
    <>
      {did.read !== null && <li>read {many(did.read, 'file')}</li>}
      {did.wrote && (
        <li>
          wrote {did.wrote.count}
          {did.wrote.kept !== undefined && `, ${did.wrote.kept || 'none'} kept`}
        </li>
      )}
      {did.ran && (
        <li>
          ran {many(did.ran.count, 'command')}
          {did.ran.failed > 0 && <span className="did-bad">, {did.ran.failed} failed</span>}
        </li>
      )}
      {did.test && <TestPart test={did.test} />}
      {did.web !== null && <li>{did.web} web</li>}
    </>
  )
}

/**
 * KOLONİ's record of what a sub-agent did, under its report (ledger.py `did`): a quiet label, its counts on one
 * wrapping row, and under them the files it wrote and the test command it ran, unquoted. One list for a screen reader.
 * A line that does not read whole as `did`'s wording stands as it is.
 */
export function DidBlock({ line }: { line: string }) {
  const label = useId()
  const did = parseDid(line)
  if (!did) return <div className="muted">{line}</div>
  const command = did.test?.command
  return (
    <div className="did">
      <div id={label} className="did-label">
        What it did{did.under && `, ${did.under}`} · from KOLONİ’s record
      </div>
      <ul className="did-parts" aria-labelledby={label}>
        <Counts did={did} />
        {did.wrote && <Written wrote={did.wrote} />}
        {command && (
          <li className="did-detail">
            <code className="mono did-command">{command}</code>
            {did.test?.note && <span>{did.test.note}</span>}
          </li>
        )}
      </ul>
    </div>
  )
}
