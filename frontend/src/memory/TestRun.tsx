import type { MemoryRecord } from '../api/types'
import { testEnded } from './memoryText'

const SHORT = 60 // characters that stand on one line

/** The last test run before a sentence was learned and how it ended: one line, the whole of a long command on a press. */
export function TestRun({ proof }: { proof: NonNullable<MemoryRecord['proof']> }) {
  const command = proof.test?.trim() ?? ''
  if (command.length <= SHORT && !command.includes('\n'))
    return (
      <span>
        <code>{command}</code>, {testEnded(proof)}
      </span>
    )
  return (
    <details className="test-run">
      <summary title="Show the whole command">
        <code>{command}</code>
        <span>, {testEnded(proof)}</span>
      </summary>
      <pre className="mono">{command}</pre>
    </details>
  )
}
