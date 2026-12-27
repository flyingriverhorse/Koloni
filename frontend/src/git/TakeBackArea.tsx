import { when } from '../canvas/turns'
import { Act } from './Act'
import { dropStash, sentWhy } from './commit'
import { UndoCommit } from './HistoryArea'
import type { Repo } from './repo'
import { useGit } from './scm'
import { busyWhy } from './words'

const WAS: Record<string, string> = { changed: 'its changes', deleted: 'its deletion', untracked: 'a new file' }

/** Take back: the last commit undone, thrown away files brought back, and changes set aside for later. */
export function TakeBackArea({ repo }: { repo: Repo }) {
  return (
    <div className="scm-back">
      <LastCommit repo={repo} />
      <ThrownAway repo={repo} />
      <SetAside repo={repo} />
    </div>
  )
}

function LastCommit({ repo }: { repo: Repo }) {
  const { git, projectId } = repo
  const last = useGit(projectId)?.current
  const why = sentWhy(git)
  return (
    <section className="scm-card" aria-label="The last commit">
      <h2>The last commit</h2>
      <p className="scm-note">Undone, its changes stay in your folder, ticked. Only while it is on no remote.</p>
      <ul className="scm-rows">
        <li>
          <span>
            <b>{git.born ? (last?.subject ?? 'The last commit') : 'No commit yet'}</b>
            <small>{[last?.last_at && when(last.last_at), git.born && why].filter(Boolean).join(', ')}</small>
          </span>
          {git.born && <UndoCommit repo={repo} />}
        </li>
      </ul>
    </section>
  )
}

function ThrownAway({ repo: { git, actions } }: { repo: Repo }) {
  return (
    <section className="scm-card" aria-label="Thrown away">
      <h2>Thrown away</h2>
      {/* (app/api/git.py's own limits: DISCARDS_KEPT, DISCARDS_BYTES, and SHOWN of them told here) */}
      <p className="scm-note">KOLONİ keeps the newest 200, 64 MB together, and shows the newest 20.</p>
      {git.discards.length === 0 && <p className="scm-note">Nothing was thrown away.</p>}
      <ul className="scm-rows">
        {git.discards.map(one => (
          <li key={one.id}>
            <span>
              <b>{one.path}</b>
              <small>
                {WAS[one.kind] ?? one.kind}, {when(one.created_at)}
              </small>
            </span>
            <Act
              label={`Bring back ${one.path}`}
              why={busyWhy(git)}
              working={actions.working}
              onClick={() => actions.bringBack(one.id)}
            >
              Bring back
            </Act>
          </li>
        ))}
      </ul>
    </section>
  )
}

function SetAside({ repo }: { repo: Repo }) {
  const { git, actions, stashes, ask } = repo
  const tracked = git.staged.length + git.changed.length
  const nothing = 'Nothing changed to set aside.'
  return (
    <section className="scm-card" aria-label="Set aside">
      <h2>Set aside</h2>
      <p className="scm-note">
        Your changes put away for later, and the folder as the last commit has it. Git calls this a stash. It never
        leaves this computer.
      </p>
      <div className="scm-buttons">
        <Act
          why={busyWhy(git) ?? (tracked ? undefined : nothing)}
          working={actions.working}
          title="git stash push: new files stay"
          onClick={() => actions.stash(false)}
        >
          Set my changes aside
        </Act>
        <Act
          why={busyWhy(git) ?? (tracked + git.untracked.length ? undefined : nothing)}
          working={actions.working}
          title="git stash push --include-untracked"
          onClick={() => actions.stash(true)}
        >
          With new files too
        </Act>
      </div>
      <ul className="scm-rows">
        {stashes.map(one => (
          <li key={one.sha}>
            <span>
              <b>{one.message}</b>
              {one.at !== null && <small>{when(new Date(one.at * 1000).toISOString())}</small>}
            </span>
            <span className="scm-buttons">
              <Act
                label={`Bring back “${one.message}”`}
                title="git stash pop: it goes from this list once it is back"
                why={busyWhy(git)}
                working={actions.working}
                // (a double click's second half may land on the row that moved up into this one's place)
                onClick={event => event.detail < 2 && actions.stashApply(one.sha, true)}
              >
                Bring back
              </Act>
              <Act
                label={`Bring back “${one.message}”, and keep it here`}
                title="git stash apply"
                why={busyWhy(git)}
                working={actions.working}
                onClick={event => event.detail < 2 && actions.stashApply(one.sha, false)}
              >
                Bring back, keep it here
              </Act>
              <Act
                label={`Delete “${one.message}”`}
                title="git stash drop - asked first"
                working={actions.working}
                onClick={() => dropStash(one, actions, ask)}
              >
                Delete
              </Act>
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}
