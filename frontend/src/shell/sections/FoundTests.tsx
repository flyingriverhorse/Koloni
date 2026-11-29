import { Row } from './part'

/**
 * Slice 3b: the test command(s) the Orchestrator named, by folder, or its word that the project has no tests (an empty
 * command) - the end check runs them as the project's; a command of yours (a part's on the project map, the whole
 * project's too) always wins. Forget: the Orchestrator is asked again.
 */
export function FoundTests({
  found,
  forget,
  setForget,
}: {
  found: Record<string, { command?: string; from?: string; at?: string }>
  forget: boolean
  setForget: (on: boolean) => void
}) {
  const folders = Object.keys(found)
  if (!folders.length) return null
  return (
    <Row label="Named by the Orchestrator">
      <span data-testid="tests-found">
        {folders.map(folder => (
          <span key={folder} className="choice-note">
            {found[folder].command ? <code>{found[folder].command}</code> : 'No tests'} in{' '}
            <code>{folder === '.' ? './' : `${folder}/`}</code>
            {found[folder].at && `, ${found[folder].at.slice(0, 10)}`}.
          </span>
        ))}
        <label className="choice">
          <input type="checkbox" checked={forget} onChange={e => setForget(e.target.checked)} />
          <span>
            Forget it
            <span className="choice-note">
              The Orchestrator named it, or said the project has no tests. Yours wins: set a part’s test command on the
              project map - the whole project’s too. Forgotten, the Orchestrator is asked again at the next change.
            </span>
          </span>
        </label>
      </span>
    </Row>
  )
}
