import { PencilSimple } from '@phosphor-icons/react'
import { useId, type KeyboardEvent, type ReactNode } from 'react'
import type { GitState } from '../api/types'
import { commitWays, type Draft } from './commit'
import { MenuButton } from './ScmMenu'
import { askOrchestrator, mainOf, requests, whyNot } from './scm'
import type { Actions } from './SourceControl'

/**
 * The message - Ctrl+Enter (⌘+Enter) in it commits as the main button would - with ✎ at its right where something is
 * staged (the Orchestrator's "Write the commit message", into the chat's message box); under it the one main button.
 */
export function CommitBox({ git, actions, draft }: { git: GitState; actions: Actions; draft: Draft }) {
  const why = whyNot(git, draft.message)
  const ready = !actions.working && why === undefined
  const onKey = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key !== 'Enter' || !(event.ctrlKey || event.metaKey)) return
    event.preventDefault()
    // (ready: something staged, a message, someone to commit as - where the main button is Commit, and on)
    if (ready) draft.commit()
  }
  const write = requests(git).find(one => one.label === 'Write the commit message')
  const ways = commitWays(git, actions, draft)
  return (
    <div className="scm-commit">
      <div className="scm-message">
        <textarea
          className="input"
          aria-label="Commit message"
          aria-keyshortcuts="Control+Enter Meta+Enter"
          placeholder={`Message (Ctrl+Enter to commit${git.branch ? ` on "${git.branch}"` : ''})`}
          rows={2}
          maxLength={20000}
          value={draft.message}
          onChange={event => draft.setMessage(event.target.value)}
          onKeyDown={onKey}
        />
        {write && (
          <button
            type="button"
            className="icon-btn scm-pen"
            aria-label="Let the Orchestrator write it from the staged diff"
            title={`Writes into the chat's message box, for you to send: “${write.text}”`}
            onClick={() => askOrchestrator(write.text)}
          >
            <PencilSimple size={14} />
          </button>
        )}
      </div>
      <MainButton git={git} actions={actions} why={why} signoff={draft.signoff} onCommit={() => draft.commit()}>
        <MenuButton
          label="More ways to commit"
          title="Commit and push · amend the last commit · sign off · skip the hooks"
          className="btn scm-fill-btn scm-ways"
          working={actions.working}
          groups={[{ entries: [ways.push, ways.amend] }, { entries: [ways.signoff, ways.hooks] }]}
        >
          <span aria-hidden>▾</span>
        </MenuButton>
      </MainButton>
    </div>
  )
}

/**
 * The one main button, filled: Commit N staged (and "signed off" while that is ticked); with nothing staged, Sync
 * Changes where the branch is ahead or behind, Publish branch where it is on no remote; else Commit, off - why, under
 * it. ▾ beside it (`children`): more ways to commit, whichever it is.
 */
function MainButton({
  git,
  actions,
  why,
  signoff,
  onCommit,
  children,
}: {
  git: GitState
  actions: Actions
  why: string | undefined
  signoff: boolean
  onCommit: () => void
  children: ReactNode
}) {
  const reason = useId()
  const main = mainOf(git)
  const off = main === 'commit' && why !== undefined
  return (
    <>
      <div className="scm-go">
        {main === 'commit' && (
          <button
            type="button"
            className="btn scm-fill-btn"
            disabled={actions.working || off}
            aria-describedby={off ? reason : undefined}
            onClick={onCommit}
          >
            <span aria-hidden>✓ </span>Commit {git.staged.length} staged{signoff && ' · signed off'}
          </button>
        )}
        {main === 'sync' && <SyncChanges git={git} actions={actions} />}
        {main === 'publish' && (
          <button
            type="button"
            className="btn scm-fill-btn"
            disabled={actions.working}
            title="git push: the branch goes to the remote for the first time - asked first"
            onClick={() => actions.sync('push')}
          >
            Publish branch
          </button>
        )}
        {children}
      </div>
      {off && (
        <small id={reason} className="muted scm-note">
          {why}
        </small>
      )}
    </>
  )
}

/**
 * Sync Changes: the existing pull where the branch is behind (a plain step forward), then the existing push where it
 * is ahead - each with its own questions. A pull refused pushes nothing; it waits while an agent works in the project.
 */
function SyncChanges({ git, actions }: { git: GitState; actions: Actions }) {
  const [ahead, behind] = [git.ahead ?? 0, git.behind ?? 0]
  const busy = behind > 0 ? git.busy : null
  // (what git said of the pull stays in sight over what it says of the push)
  const push = ahead > 0 ? (said?: string) => actions.sync('push', {}, undefined, said) : undefined
  return (
    <button
      type="button"
      className="btn scm-fill-btn"
      disabled={actions.working || !!busy}
      title={busy ?? 'git pull --ff-only where it is behind, then git push where it is ahead'}
      onClick={() => (behind > 0 ? actions.sync('pull', {}, push) : push?.())}
    >
      Sync Changes ↑{ahead} ↓{behind}
    </button>
  )
}
