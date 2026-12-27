import { useState } from 'react'
import type { Project } from '../../api/types'
import { useGitStart } from '../../git/start'
import { GUIDE } from '../guide'
import { ProjectMap } from '../ProjectMap'
import { part, Row } from './part'

/**
 * The Project page › Tests and git (0.1.11; This folder and When the work is done before): the project map and its test
 * commands (saved row by row) and the measure command. (The test command the Orchestrator named, and its Forget, are gone
 * with Checked.) (How a team's finished branch
 * reaches yours is gone in 0.2.0: the Orchestrator merges, a branch card's Open pull request opens one.)
 */
export function useTestsAndGit(project: Project) {
  const measure = useMeasure(project)
  return part(
    measure.patch,
    true,
    <>
      <GitStart project={project} />
      <ProjectMap project={project} />
      {measure.row}
    </>,
  )
}

/**
 * 0.2.0: what KOLONİ said when it made the folder a git repository with its first commit - or why it did not - and,
 * where the folder is in no repository (added before 0.2.0), the button that does it.
 */
function GitStart({ project }: { project: Project }) {
  const { said, offered, whyNot, busy, error, make } = useGitStart(project)
  if (!said && !offered && !whyNot) return null
  return (
    <section aria-label="Git repository" className="field">
      {said && <p className="choice-note">{said}</p>}
      {whyNot && !said && <p className="choice-note">No first commit is made here: {whyNot}.</p>}
      {offered && (
        <>
          <button type="button" className="btn btn-small" disabled={busy} onClick={() => make()}>
            Make this a git repository
          </button>
          <span className="choice-note">
            This folder is not a git repository yet: KOLONİ runs git init and commits its files as the first commit, by
            its own name, with no hook. Secrets, links, dependency folders and .koloni/ are left untracked, and said.
            Until then its agents work in the project itself, with no branch of their own.
          </span>
        </>
      )}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </section>
  )
}

/** K-evrim's measure command: the last line of its output scores a sub-agent's work, 0-100; empty, none. */
function useMeasure(project: Project) {
  const kept = project.measure_command ?? ''
  const [text, setText] = useState(kept)
  const changed = text.trim() !== kept
  return {
    patch: changed ? { measure_command: text.trim() } : {},
    row: (
      <Row
        label="Measure command"
        htmlFor="measure-command"
        whyId="measure-command-more"
        doc={GUIDE.projectTests}
        from={changed ? 'dirty' : kept ? 'here' : 'usual'}
        why="The last line of its output is a number from 0 to 100: the score of a sub-agent’s work, measured in its working copy. Empty: nothing is measured."
      >
        <input
          id="measure-command"
          className="input mono"
          value={text}
          maxLength={500}
          placeholder="python measure.py"
          aria-describedby="measure-command-more"
          onChange={e => setText(e.target.value)}
        />
      </Row>
    ),
  }
}
