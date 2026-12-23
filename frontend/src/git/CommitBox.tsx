import { PencilSimple } from '@phosphor-icons/react'
import { useId, type KeyboardEvent, type ReactNode } from 'react'
import type { GitState } from '../api/types'
import { commitWays, tickedWords, type Draft } from './commit'
import { MenuButton } from './ScmMenu'
import { OFF_WHY, askOrchestrator, mainOf, requests, whyNot } from './scm'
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
      <MainButton git={git} actions={actions} why={why} ticked={tickedWords(draft)} onCommit={() => draft.commit()}>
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
 * The one main button, filled: Commit N staged (and what is ticked: "· signed off · no hooks"); with nothing staged,
 * Sync Changes where the branch is ahead or behind, Publish branch where it is on no remote and there is one - or Track
 * origin/x where it is there and only not tracked -; else Commit, off - why, under it: where the histories have parted, that. ▾ beside it (`children`): more ways to commit,
 * whichever it is.
 */
function MainButton({
  git,
  actions,
  why,
  ticked,
  onCommit,
  children,
}: {
  git: GitState
  actions: Actions
  why: string | undefined
  ticked: string
  onCommit: () => void
  children: ReactNode
}) {
  const reason = useId()
  const main = mainOf(git)
  const said = main === 'sync' || main === 'publish' ? undefined : main === 'commit' ? why : OFF_WHY[main]
  return (
    <>
      <div className="scm-go">
        {main !== 'sync' && main !== 'publish' && (
          <button
            type="button"
            className="btn scm-fill-btn"
            disabled={actions.working || said !== undefined}
            aria-describedby={said !== undefined ? reason : undefined}
            onClick={onCommit}
          >
            <span aria-hidden>✓ </span>Commit {git.staged.length} staged{ticked && ` · ${ticked}`}
          </button>
        )}
        {main === 'sync' && <SyncChanges git={git} actions={actions} />}
        {main === 'publish' && <PublishBranch git={git} actions={actions} />}
        {children}
      </div>
      {said !== undefined && (
        <small id={reason} className="muted scm-note">
          {said}
        </small>
      )}
    </>
  )
}

/** Publish branch - or, where the remote has a branch of its name already, Track origin/x: nothing is sent. */
function PublishBranch({ git, actions }: { git: GitState; actions: Actions }) {
  return (
    <button
      type="button"
      className="btn scm-fill-btn"
      disabled={actions.working}
      title={
        git.there
          ? `git branch --set-upstream-to=${git.there}: nothing is sent; Pull and Push go by it then`
          : 'git push: the branch goes to the remote for the first time - asked first'
      }
      onClick={() => actions.sync(git.there ? 'track' : 'push')}
    >
      {git.there ? `Track ${git.there}` : 'Publish branch'}
    </button>
  )
}

/**
 * Sync Changes: one thing - where the branch is behind, the existing pull (a plain step forward; it waits while an
 * agent works in the project); where it is ahead, the existing push - each with its own questions. (Where it is both,
 * the histories have parted: no Sync - ⋯'s Pull (rebase) first.)
 */
function SyncChanges({ git, actions }: { git: GitState; actions: Actions }) {
  const behind = !!git.behind
  const busy = behind ? git.busy : null
  return (
    <button
      type="button"
      className="btn scm-fill-btn"
      disabled={actions.working || !!busy}
      title={busy ?? (behind ? 'git pull --ff-only: a plain step forward' : 'git push, with its questions')}
      onClick={() => actions.sync(behind ? 'pull' : 'push')}
    >
      Sync Changes {behind ? `↓${git.behind}` : `↑${git.ahead}`}
    </button>
  )
}
