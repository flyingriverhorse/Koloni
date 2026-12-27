import { CaretDown, GitBranch, X } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import type { Project } from '../api/types'
import { LIVE, DID, standsOn } from '../views/changeGroups'
import { fileName } from '../views/views'
import { useApp } from '../state/store'
import { Act } from './Act'
import { BranchPicker } from './BranchPicker'
import { lookWhy } from './commands'
import { CommitBox } from './CommitBox'
import { FileRow, TickAll } from './Files'
import type { Read, Repo } from './repo'
import { makeWay, requests, showPage, useGit, useScm, type Area } from './scm'
import { useGitStart } from './start'
import { type ChangedFile, filesOf, from, many, standing } from './words'

const LINKS: [Area, string][] = [
  ['history', 'History'],
  ['branches', 'Branches'],
  ['back', 'Take back'],
]

/**
 * The small window beside the canvas: the branch, where it stands in one sentence, the message, one big button for
 * whatever is next, and the files with a tick each. Everything else is on the full page, one press away. Where the
 * folder is in no git yet it lists what KOLONİ itself has on record, and offers to start one.
 */
export function SmallWindow({
  projectId,
  read,
  repo,
  asking,
  reload,
}: {
  projectId: string
  read: Read
  repo: Repo | null
  asking: ReactNode
  reload: () => void
}) {
  const project = useApp(s => s.projects.find(one => one.id === projectId))
  const none = !!read && 'git' in read && read.git === null
  return (
    <aside className="scm" aria-label="Source control">
      <header className="scm-head">
        <h2>{none ? 'Changes' : 'Source control'}</h2>
        {repo && (
          <Act className="btn btn-small" from="full" onClick={() => showPage('changes')}>
            Full page
          </Act>
        )}
        <button
          type="button"
          className="icon-btn"
          aria-label="Close Source control"
          title="Close"
          onClick={() => {
            useScm.getState().setOpen(false)
            document.querySelector<HTMLElement>('.scm-button')?.focus()
          }}
        >
          <X size={16} />
        </button>
      </header>
      <div className="scm-body">
        <NotRead read={read} reload={reload} />
        {none && project && <NoGit key={project.id} project={project} reload={reload} />}
        {repo && <Usual repo={repo} asking={asking} />}
      </div>
      {repo && (
        <nav className="scm-foot" aria-label="More of Source control">
          {LINKS.map(([area, name]) => (
            <button key={area} type="button" data-from={area} onClick={() => showPage(area)}>
              {name}
            </button>
          ))}
        </nav>
      )}
    </aside>
  )
}

/** The first read is not in yet, or git could not be read - then, to try again. */
export function NotRead({ read, reload }: { read: Read; reload: () => void }) {
  if (!read) return <p className="scm-state">Reading git…</p>
  if (!('failed' in read)) return null
  return (
    <div className="scm-empty" role="alert">
      <b>Git could not be read</b>
      <p>{read.failed}</p>
      <Act className="btn" onClick={reload}>
        Try again
      </Act>
    </div>
  )
}

function Usual({ repo, asking }: { repo: Repo; asking: ReactNode }) {
  const { git } = repo
  const files = filesOf(git)
  return (
    <>
      <BranchButton repo={repo} />
      <p className="scm-state">
        {standing(git)}
        {!lookWhy(git) && (
          <Act
            className="scm-link"
            working={repo.actions.working}
            title={`git fetch: reads what is new on ${from(git)}; none of your files move`}
            onClick={() => repo.actions.sync('fetch')}
          >
            Look again
          </Act>
        )}
      </p>
      <Busy repo={repo} />
      <Conflict repo={repo} settle />
      <CommitBox repo={repo} />
      <Said repo={repo} asking={asking} />
      {files.length > 0 ? (
        <section aria-label="Changed files">
          <div className="scm-list-head">
            <h3>{many(files.length, 'changed file')}</h3>
            <TickAll repo={repo} />
          </div>
          <ul className="scm-files">
            {files.map(one => (
              <FileRow key={one.path} one={one} repo={repo} onOpen={() => openFile(one)} />
            ))}
          </ul>
        </section>
      ) : (
        <NothingChanged born={git.born} />
      )}
    </>
  )
}

/** A file's tab, beside the canvas. (A secret's lines are shown nowhere: the full page says so.) */
function openFile({ path, secret }: ChangedFile) {
  if (secret) showPage('changes', path)
  else makeWay(() => useApp.getState().openFiles(path))
}

export function NothingChanged({ born }: { born: boolean }) {
  return (
    <div className="scm-empty">
      <b>Nothing changed</b>
      <p>{born ? 'The folder is as the last commit has it.' : 'There is no commit yet, and no file for one.'}</p>
    </div>
  )
}

/** The branch, which opens the branch picker: switch to another, or make one. Until its list is read, the name alone. */
export function BranchButton({ repo, asks = false }: { repo: Repo; asks?: boolean }) {
  const top = useGit(repo.projectId)
  const asked = useScm(s => s.pickAsked)
  const says = (
    <>
      <GitBranch size={15} aria-hidden />
      <span>{repo.git.branch ?? 'no branch'}</span>
    </>
  )
  if (!top) return <span className="btn scm-branch">{says}</span>
  return (
    <BranchPicker
      projectId={repo.projectId}
      git={top}
      className="btn scm-branch"
      title="Switch to another branch, or make one"
      asked={asks ? asked : null}
    >
      {says}
      <CaretDown size={13} aria-hidden />
    </BranchPicker>
  )
}

/** While an agent works in the folder: what waits meanwhile. */
export function Busy({ repo: { git } }: { repo: Repo }) {
  if (!git.busy) return null
  return <p className="scm-told">{git.busy}. You can look, tick and commit; what would move your files waits.</p>
}

/**
 * Files both sides changed: what KOLONİ can do for them today - show which, and ask the Orchestrator; or settle them
 * in an editor, and say so on the full page (`settle`: the way there).
 */
export function Conflict({ repo: { git, actions }, settle = false }: { repo: Repo; settle?: boolean }) {
  const n = git.conflicted.length
  if (n === 0) return null
  const ask = requests(git).find(one => one.label === 'Resolve the conflict')
  return (
    <div className="scm-told scm-told-warn">
      <p>
        <b>{many(n, 'file')} to settle.</b> Both sides changed the same lines
        {git.under_way ? ` (${git.under_way} is under way)` : ''}.
      </p>
      <div className="scm-buttons">
        {settle && (
          <Act from="settle" onClick={() => showPage('changes', git.conflicted[0].path)}>
            Settle {n === 1 ? 'it' : 'them'}
          </Act>
        )}
        {ask && (
          <Act
            title={`Writes into the chat's message box, for you to send: “${ask.text}”`}
            onClick={() => actions.askChat(ask.text)}
          >
            Ask the Orchestrator to settle {n === 1 ? 'it' : 'them'}
          </Act>
        )}
      </div>
    </div>
  )
}

/** What git said of what was pressed last, why it was not done, and the question KOLONİ has first. */
export function Said({ repo: { actions }, asking }: { repo: Repo; asking: ReactNode }) {
  return (
    <>
      {actions.note && (
        <p role="status" className="scm-told scm-said">
          {actions.note}
        </p>
      )}
      {actions.said && (
        <div role="alert" className="alert scm-said">
          {actions.said}
        </div>
      )}
      {asking}
    </>
  )
}

/** No git here: what the open chat's agents changed, as KOLONİ's own record has it, and the button that starts git. */
function NoGit({ project, reload }: { project: Project; reload: () => void }) {
  const { offered, whyNot, busy, error, make } = useGitStart(project)
  const changes = useApp(s => (s.conv?.conversation.project_id === project.id ? s.conv.fileChanges : null))
  const record = [...standsOn(changes ?? []).values()].filter(one => LIVE.includes(one.status))
  if (offered === null) return <p className="scm-state">Reading git…</p>
  return (
    <>
      <div className="scm-empty">
        {offered || whyNot ? (
          <>
            <b>Not in git yet</b>
            <p>
              {offered
                ? 'KOLONİ makes the repository and commits what is here. Nothing is sent anywhere.'
                : `KOLONİ makes no first commit here: ${whyNot}.`}
            </p>
          </>
        ) : (
          <>
            <b>No git to show</b>
            <p>This folder is not the top folder of a git repository, or git did not answer.</p>
          </>
        )}
        {offered ? (
          <Act className="btn scm-main" working={busy} onClick={() => void make(reload)}>
            Make this a git repository
          </Act>
        ) : (
          <Act className="btn" onClick={reload}>
            Try again
          </Act>
        )}
        {error && (
          <div role="alert" className="alert">
            {error}
          </div>
        )}
      </div>
      {record.length > 0 && (
        <section aria-label="Changed in this chat">
          <div className="scm-list-head">
            <h3>{many(record.length, 'file')} changed in this chat</h3>
          </div>
          <ul className="scm-files scm-record">
            {record.map(one => (
              <li key={one.id} className="scm-file">
                <button
                  type="button"
                  className="scm-name"
                  aria-label={one.path}
                  title={one.path}
                  onClick={() => makeWay(() => useApp.getState().openChange(one.id))}
                >
                  <b>{fileName(one.path)}</b>
                </button>
                <span className={`scm-word scm-word-${TONE[one.kind]}`}>{DID[one.kind]}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}

const TONE = { create: 'new', modify: 'changed', delete: 'deleted' } as const
