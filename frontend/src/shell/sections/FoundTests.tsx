import { useState } from 'react'
import type { Project } from '../../api/types'
import { Row } from './part'

/** The Project page's Named by the Orchestrator (0.1.11; When the work is done › More before): forget the test command
 *  the Orchestrator named - sent only while there is one to forget; once forgotten, nothing is left to send, and the page is saved. */
export function useForget(project: Project) {
  const found = project.tests_found ?? {}
  const [forget, setForget] = useState(false)
  return {
    patch: forget && Object.keys(found).length > 0 ? { forget_tests_found: true as const } : {},
    row: <FoundTests found={found} forget={forget} setForget={setForget} />,
  }
}

/** Whose a kept command is: the Orchestrator's, or one KOLONİ kept itself before 0.1.11 (from the project's files, an
 *  agent's run, its look). */
export const whose = (from: unknown) =>
  from === 'orchestrator' ? 'named by the Orchestrator' : 'kept by KOLONİ before 0.1.11'

/**
 * Slice 3b: the test command(s) the Orchestrator named, by folder, or its word that a part (or the project) has no tests
 * (an empty command), and those KOLONİ kept itself before 0.1.11 - run_checks runs them as the project's; a command
 * of yours (a part's on the project map, the whole project's too) always wins. Forget: the Orchestrator is asked again.
 */
export function FoundTests({
  found,
  forget,
  setForget,
}: {
  found: Record<string, { command?: string; from?: string; at?: string; refused?: boolean }>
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
            <code>{folder === '.' ? './' : `${folder}/`}</code> -{' '}
            {found[folder].command ? whose(found[folder].from) : 'the Orchestrator says so'}
            {found[folder].refused && ', turned down by you (Not this)'}
            {found[folder].at && `, ${found[folder].at.slice(0, 10)}`}.
          </span>
        ))}
        <label className="choice">
          <input type="checkbox" checked={forget} onChange={e => setForget(e.target.checked)} />
          <span>
            Forget it
            <span className="choice-note">
              The Orchestrator named it, or said there are no tests - or KOLONİ kept it before 0.1.11; one you turned
              down is forgotten too. Yours wins: set a part’s test command on the project map - the whole project’s too.
              Forgotten, the Orchestrator is asked again at the next change.
            </span>
          </span>
        </label>
      </span>
    </Row>
  )
}
