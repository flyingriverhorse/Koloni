import type { Project } from '../../api/types'
import { useGitStart } from '../../git/start'
import { ProjectMap } from '../ProjectMap'
import { part } from './part'

/**
 * The Project page › Tests and git (0.1.11; This folder and When the work is done before): the project map and its test
 * commands (saved row by row). (The test command the Orchestrator named, and its Forget, are gone
 * with Checked.) (How a team's finished branch
 * reaches yours is gone in 0.2.0: the Orchestrator merges, a branch card's Open pull request opens one.)
 */
export function testsAndGit(project: Project) {
  return part(
    {},
    true,
    <>
      <GitStart project={project} />
      <ProjectMap project={project} />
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
            its own name, with no hook. Secrets, links and dependency folders are left untracked, and said; .koloni/
            goes into .gitignore. Until then its agents work in the project itself, with no branch of their own.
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
