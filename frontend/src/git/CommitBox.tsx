import { ArrowUp, CaretDown, PencilSimple } from '@phosphor-icons/react'
import { useId, useRef, useState, type FormEvent, type KeyboardEvent, type RefObject } from 'react'
import { api, errorText } from '../api/client'
import { Act, SendAct } from './Act'
import { amendWhy, commitWhy, mainFor, press, tickedWords } from './commit'
import type { Repo } from './repo'
import { NO_MESSAGE, requests, useGit } from './scm'
import { MenuButton } from './ScmMenu'
import { isCommit, pushBeside, type Main } from './words'

/**
 * The message and the one big button, whatever is next: Commit, Pull, Pull yours on top, Publish, Follow or Push - with
 * what it will do, or why it is off, in a sentence under it. The same words in both places. In the small window Push
 * stands beside it while commits wait, and "Write it for me" under it; on the full page (`full`) those are in the strip
 * and the card's head, and Options is here. Ctrl+Enter (⌘+Enter) in the message commits. Where git does not know who
 * commits, that is asked first.
 */
export function CommitBox({ repo, full = false }: { repo: Repo; full?: boolean }) {
  const { git, draft } = repo
  const main = mainFor(git, draft)
  if (isCommit(main) && !git.identity) return <Identity repo={repo} />
  return <Box repo={repo} main={main} full={full} />
}

/** Whether the big button can be pressed, and what that does: without a message, the message is asked for first. */
function usePress(repo: Repo, main: Main) {
  const { git, actions, draft } = repo
  const [missing, setMissing] = useState(false)
  const field = useRef<HTMLTextAreaElement>(null)
  const why = main.why ?? (isCommit(main) ? commitWhy(git, draft, main.act === 'amend') : undefined)
  // (a message is asked for as the button is pressed, not before: the box is right over it)
  const off = why === NO_MESSAGE ? undefined : why
  const go = () => {
    if (off || actions.working) return
    setMissing(why === NO_MESSAGE)
    if (why === NO_MESSAGE) field.current?.focus()
    else press(main, actions, draft)
  }
  return { off, go, field, missing, setMissing }
}

function Box({ repo, main, full }: { repo: Repo; main: Main; full: boolean }) {
  const { git, draft } = repo
  const { off, go, field, missing, setMissing } = usePress(repo, main)
  const note = useId()
  const commits = isCommit(main)
  const some = git.staged.length + git.changed.length + git.untracked.length > 0
  const said = [off ?? main.say, commits && tickedWords(draft.words)].filter(Boolean).join(' ')
  return (
    <div className="scm-commit">
      {!full && <ChangesLast repo={repo} />}
      {(some || (commits && !off)) && (
        <Message
          field={field}
          missing={missing}
          words={draft.words.message}
          onWords={message => {
            setMissing(false)
            // (emptied, a merge's own words do not come back into it)
            draft.put({ message: message || (git.merge_message ? '' : null) })
          }}
          onCommit={() => commits && go()}
        />
      )}
      <div className="scm-go">
        <SendAct
          className="btn scm-main"
          words={main.label}
          sends={!commits}
          why={off}
          working={repo.actions.working}
          title={main.form}
          described={said ? note : undefined}
          onClick={go}
        />
        {full ? <Options repo={repo} /> : <PushBeside repo={repo} main={main} />}
      </div>
      {said && (
        <p id={note} className="scm-why">
          {said}
        </p>
      )}
      {!full && some && <WriteForMe repo={repo} />}
    </div>
  )
}

/** In the small window, which has no Options: where the last commit is to be changed, that it is, and the way back to a new one. */
function ChangesLast({ repo: { projectId, git, draft } }: { repo: Repo }) {
  const last = useGit(projectId)?.current
  // (the page's other read of git: its words only where it has the same commit)
  const subject = last?.sha && git.head?.startsWith(last.sha) && last.subject
  if (!draft.words.amend) return null
  return (
    <div className="scm-told">
      <p>This changes the last commit{subject && `, “${subject}”`}.</p>
      <div className="scm-buttons">
        <Act onClick={() => draft.changeLast(null)}>Make a new commit instead</Act>
      </div>
    </div>
  )
}

/** The message; pressed without one, that is said under it. */
function Message({
  field,
  missing,
  words,
  onWords,
  onCommit,
}: {
  field: RefObject<HTMLTextAreaElement | null>
  missing: boolean
  words: string
  onWords: (words: string) => void
  onCommit: () => void
}) {
  const id = useId()
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== 'Enter' || !(event.ctrlKey || event.metaKey)) return
    event.preventDefault()
    onCommit()
  }
  return (
    <div className="scm-message">
      <textarea
        ref={field}
        className="input"
        aria-label="Commit message"
        aria-keyshortcuts="Control+Enter Meta+Enter"
        aria-describedby={missing ? id : undefined}
        placeholder="What changed, and why"
        rows={3}
        maxLength={20000}
        value={words}
        onChange={event => onWords(event.target.value)}
        onKeyDown={onKeyDown}
      />
      {missing && (
        <p id={id} role="alert" className="scm-why">
          {NO_MESSAGE}
        </p>
      )}
    </div>
  )
}

/** Push, beside the big button while commits wait and it is not the big one itself. */
function PushBeside({ repo: { git, actions }, main }: { repo: Repo; main: Main }) {
  const beside = pushBeside(git, main)
  if (!beside) return null
  return (
    <SendAct
      className="btn"
      words={`Push ${beside.n}`}
      icon={<ArrowUp size={15} aria-hidden />}
      why={beside.why}
      working={actions.working}
      title="git push: what is committed already; your ticks stay"
      onClick={() => actions.push()}
    />
  )
}

/** "Write it for me": the Orchestrator's request, into the chat's message box for you to send; off with nothing ticked. */
export function WriteForMe({ repo }: { repo: Repo }) {
  const write = requests(repo.git).find(one => one.label === 'Write the commit message')
  return (
    <Act
      className="btn btn-small scm-write"
      why={write ? undefined : 'Tick something first.'}
      title={write && `Writes into the chat's message box, for you to send: “${write.text}”`}
      onClick={() => write && repo.actions.askChat(write.text)}
    >
      <PencilSimple size={14} aria-hidden />
      Write it for me
    </Act>
  )
}

/** The rarer ways to commit: pushed at once, the last commit changed instead, signed off, without the hooks. */
function Options({ repo }: { repo: Repo }) {
  const { git, actions, draft } = repo
  const { amend, signoff, noHooks } = draft.words
  return (
    <MenuButton
      label="Options"
      title="Commit and push, change the last commit, sign off, skip the hooks"
      className="btn"
      working={actions.working}
      groups={[
        { entries: [{ name: 'Commit and push', why: commitWhy(git, draft), act: () => draft.commit({ push: true }) }] },
        {
          entries: [
            {
              name: 'Change the last commit instead',
              checked: amend,
              why: amendWhy(git),
              rule: 'Your message takes the place of its own.',
              act: () => draft.changeLast(amend ? null : git.head),
            },
            { name: 'Sign off (Signed-off-by)', checked: signoff, act: () => draft.put({ signoff: !signoff }) },
            {
              name: 'Skip the repository’s commit hooks',
              checked: noHooks,
              act: () => draft.put({ noHooks: !noHooks }),
            },
          ],
        },
      ]}
    >
      Options
      <CaretDown size={13} aria-hidden />
    </MenuButton>
  )
}

/** Git does not know who commits here: a name and an e-mail, for this repository alone. */
function Identity({ repo }: { repo: Repo }) {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [error, setError] = useState<string | null>(null)
  const save = (event: FormEvent) => {
    event.preventDefault()
    setError(null)
    api
      .put(`/projects/${repo.projectId}/git/identity`, { name, email })
      .then(repo.reload, failed => setError(errorText(failed)))
  }
  return (
    <form className="scm-identity" aria-label="Who commits" onSubmit={save}>
      <p>Git does not know who commits here. This is saved for this repository alone.</p>
      <label>
        Your name
        <input className="input" maxLength={200} value={name} onChange={event => setName(event.target.value)} />
      </label>
      <label>
        Your e-mail
        <input className="input" maxLength={200} value={email} onChange={event => setEmail(event.target.value)} />
      </label>
      <button type="submit" className="btn scm-main" disabled={!name.trim() || !email.trim()}>
        Save
      </button>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </form>
  )
}
