import { Check, Lock } from '@phosphor-icons/react'
import { fileName } from '../views/views'
import { Act } from './Act'
import { staged, type Repo } from './repo'
import type { ChangedFile } from './words'

/** What of a file's tick is done by a press: all of it in the next commit, or out of it again. */
export const toggle = (one: ChangedFile, { actions }: Repo) =>
  one.tick === 'true' ? actions.unstage(staged([one])) : actions.stage([one.path])

/** The folder a file is in; '' at the top. */
const folderOf = (path: string) => (path.includes('/') ? path.slice(0, path.lastIndexOf('/')) : '')

/**
 * One changed file, in both places: a tick - in the next commit, or some of it -, its name, which opens its lines on
 * the full page, its folder and what is to be known of it, and in a word what happened to it. One in conflict has no
 * tick: it is settled first.
 */
export function FileRow({
  one,
  repo,
  chosen = false,
  onOpen,
}: {
  one: ChangedFile
  repo: Repo
  chosen?: boolean
  onOpen: () => void
}) {
  const small = [
    folderOf(one.path),
    one.was && `was ${one.was}`,
    one.secret && 'a secret: never shown',
    one.tick === 'mixed' && 'changed again since it was ticked',
  ].filter(Boolean)
  return (
    <li className={`scm-file${chosen ? ' scm-chosen' : ''}`}>
      {one.tone === 'conflict' ? (
        <span />
      ) : (
        <button
          type="button"
          role="checkbox"
          className="scm-tick"
          aria-checked={one.tick}
          aria-label={`${one.path} in the next commit`}
          aria-disabled={repo.actions.working || undefined}
          onClick={() => !repo.actions.working && toggle(one, repo)}
        >
          {one.tick === 'true' && <Check size={13} weight="bold" />}
        </button>
      )}
      <button
        type="button"
        className="scm-name"
        data-from={`file:${one.path}`}
        aria-label={one.path}
        aria-current={chosen || undefined}
        title={one.path}
        onClick={onOpen}
      >
        <b>
          {one.secret && <Lock size={13} aria-hidden />}
          {fileName(one.path)}
        </b>
        {small.length > 0 && <small>{small.join(', ')}</small>}
      </button>
      <span className={`scm-word scm-word-${one.tone}`}>{one.word}</span>
    </li>
  )
}

/** Tick all - secrets left out, said -, or once nothing is left to tick, Untick all. `some`: of the files shown alone (`shownOf`). */
export function TickAll({ repo, some = false }: { repo: Repo; some?: boolean }) {
  const { git, changes, actions } = repo
  const ticks = changes.toStage.length > 0
  if (!ticks && git.staged.length === 0) return null
  return (
    <Act
      title={
        ticks
          ? 'They go in the next commit; secrets are left out'
          : 'They come out of the next commit; your files stay as they are'
      }
      working={actions.working}
      onClick={ticks ? changes.stageAll : changes.unstageAll}
    >
      {ticks ? 'Tick' : 'Untick'} {some ? 'the shown' : 'all'}
    </Act>
  )
}
