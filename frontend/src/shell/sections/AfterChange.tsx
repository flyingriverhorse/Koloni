import { useState } from 'react'
import type { AppSettings, Project } from '../../api/types'
import { GUIDE } from '../guide'
import { afterChangeSaid } from './afterChangeWords'
import { FoundTests } from './FoundTests'
import { fromOf, Row, useField } from './part'
import { USUAL } from './usual'

/** Kanıtlı bitiş: what run_checks checks, in every project (0.1.11; nothing runs by itself after an answer since 0.2.0). */
export const AFTER_CHANGE: [value: AppSettings['after_change'], label: string][] = [
  ['check', 'Test and review'],
  ['tests', 'Tests only'],
  ['nothing', 'Nothing'],
]
/** Behind ⓘ: what an answer then says, and where the guide says the rest. */
export const AFTER_CHANGE_WHY =
  'Nothing runs by itself after an answer: when the Orchestrator calls run_checks, KOLONİ tests the work as it now stands and only measures - and, under Test and review, the Orchestrator is told to have a big or security-touching change read by a Reviewer it opens. Under the answer it says what was checked and what was not.'
/** 0162: 89m's switch turned off is Nothing - said, never silently. */
export const FROM_OFF =
  'You had turned off “Finish only when the tests pass”, so this is Nothing: KOLONİ runs no tests after a change.'

/** Settings › When the work is done (This project's before 0.1.11): After a change - its part of the
 *  section's Save, and its rows. `project`: the open chat's, whose test commands its words name; none, a chat with no
 *  folder. */
export function useAfterChange(settings: AppSettings, project: Project | null) {
  const saved = settings.after_change
  const [after, setAfter] = useField(saved)
  const patch = after !== saved ? { after_change: after } : {}
  const view = (
    <Row
      label="After a change"
      htmlFor="after-change"
      why={AFTER_CHANGE_WHY}
      doc={GUIDE.checked}
      from={fromOf(after, saved, USUAL.after_change)}
      warn={
        <span id="after-change-note" className="choice-note">
          {afterChangeSaid({ ...project }, after)}
          {settings.after_change_from_off && after === 'nothing' && (
            <span data-testid="after-change-from-off"> {FROM_OFF}</span>
          )}
        </span>
      }
    >
      <select
        id="after-change"
        className="input"
        value={after}
        aria-describedby="after-change-note"
        onChange={e => setAfter(e.target.value as AppSettings['after_change'])}
      >
        {AFTER_CHANGE.map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
    </Row>
  )
  return {
    patch,
    view,
    now: { after_change: after },
  }
}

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
