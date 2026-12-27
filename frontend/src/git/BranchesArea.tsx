import { Cloud, Eye, GitBranch, Plus, Robot } from '@phosphor-icons/react'
import { useEffect, type ReactNode } from 'react'
import type { GitStatus } from '../api/types'
import { when } from '../canvas/turns'
import { gitRows, type Row } from '../shell/gitMap'
import { useApp } from '../state/store'
import { Act } from './Act'
import { pickBranch } from './commands'
import type { Repo } from './repo'
import { makeWay, useGit, useScm, useSwitch } from './scm'
import { from, many, standing } from './words'

type Branch = GitStatus['branches'][number]

/** The most branches the server lists, the latest committed to first (app/git/status.py's MOST_LISTED). */
const LISTED = 50

/** Whether a branch is one KOLONİ made for an agent's copy, by its name. */
const ofAgent = (branch: Branch) => !branch.remote && branch.name.startsWith('koloni/')

/**
 * Branches: yours, the agents' copies, those of the remote as last read, and what an agent said that git does not show -
 * and the chosen branch's card: how far it is from yours, switch to it, look at its files. Nothing here changes but the
 * branch switched to. From the page's one read of git, read again as this opens.
 */
export function BranchesArea({ repo, projectId }: { repo: Repo; projectId: string }) {
  const top = useGit(projectId)
  const conv = useApp(s => (s.conv?.conversation.project_id === projectId ? s.conv : null))
  const wanted = useScm(s => s.branch)
  useEffect(() => useScm.getState().readAgain(), [])
  if (!top) return <div className="scm-card scm-note">Reading the branches…</div>
  const work = gitRows(top, conv)
  const [copies, all, said] = (['copies', 'branches', 'said'] as const).map(part =>
    work.filter(row => row.section === part),
  )
  const others = all.filter(row => row.branch)
  const chosen = others.find(row => row.branch?.ref === wanted)
  const rowsOf = (which: (branch: Branch) => boolean) =>
    others
      .filter(row => row.branch && which(row.branch))
      .map(row => <BranchRow key={row.key} row={row} chosen={row === chosen} trunk={top.branch} />)
  const [mine, agents, remote] = [
    rowsOf(one => !one.remote && !ofAgent(one)),
    rowsOf(ofAgent),
    rowsOf(one => one.remote),
  ]
  const current = top.current ?? null
  return (
    <div className="scm-two scm-wide-left">
      <div className="scm-col">
        <Card
          title="Your branches"
          head={
            <Act
              className="btn btn-small scm-main"
              why={top.switch_blocked && `${top.switch_blocked}.`}
              title="It starts where you stand, and you go onto it"
              onClick={() => pickBranch(true)}
            >
              <Plus size={14} aria-hidden />
              New branch
            </Act>
          }
        >
          <button
            type="button"
            className="scm-branch-row"
            aria-current={!chosen || undefined}
            onClick={() => useScm.setState({ branch: null })}
          >
            <GitBranch size={15} aria-hidden />
            <span>
              <b>{top.branch || 'No branch'}</b>
              {current && <small>{lastOf(current)}</small>}
            </span>
            <span />
            <span className="scm-ref scm-ref-local scm-ref-here">you are here</span>
          </button>
          {mine}
          {all
            .filter(row => !row.branch)
            .map(row => (
              <PlainRow key={row.key} row={row} />
            ))}
          {top.branches.length >= LISTED && (
            <p className="scm-note">Only the {LISTED} branches committed to last are listed.</p>
          )}
        </Card>
        {copies.length + agents.length > 0 && (
          <Card title="Agents’ copies" note="An agent that works in a copy has a branch of its own.">
            {copies.map(row => (
              <PlainRow key={row.key} row={row} />
            ))}
            {agents}
          </Card>
        )}
        {remote.length > 0 && (
          <Card title={`On ${from(repo.git)}`} note="As it was read last. Look again, above, reads what is new.">
            {remote}
          </Card>
        )}
        {said.length > 0 && (
          <Card title="Said, not seen in git" note="An agent said it did this; git does not show it.">
            {said.map(row => (
              <PlainRow key={row.key} row={row} />
            ))}
          </Card>
        )}
      </div>
      {chosen?.branch ? (
        <OtherBranch row={chosen} branch={chosen.branch} top={top} projectId={projectId} />
      ) : (
        <YourBranch repo={repo} />
      )}
    </div>
  )
}

function Card({
  title,
  note,
  head,
  children,
}: {
  title: string
  note?: string
  head?: ReactNode
  children: ReactNode
}) {
  return (
    <section className="scm-card" aria-label={title}>
      <div className="scm-card-head">
        <h2>{title}</h2>
        {head}
      </div>
      {note && <p className="scm-note">{note}</p>}
      {children}
    </section>
  )
}

/** "Fix the login, 11:05": what a branch's last commit says, and when. */
const lastOf = (one: { subject: string | null; last_at: string | null }) =>
  [one.subject, one.last_at && when(one.last_at)].filter(Boolean).join(', ')

/** "5 behind, 2 ahead" of the branch you are on; '' where git did not count. */
function apart({ ahead, behind }: Branch, trunk: string): string {
  if (ahead === null || behind === null) return ''
  return [behind && `${behind} behind`, ahead && `${ahead} ahead`].filter(Boolean).join(', ') || `same as ${trunk}`
}

function BranchRow({ row, chosen, trunk }: { row: Row; chosen: boolean; trunk: string }) {
  const branch = row.branch as Branch
  const Icon = branch.remote ? Cloud : ofAgent(branch) ? Robot : GitBranch
  return (
    <button
      type="button"
      className="scm-branch-row"
      aria-current={chosen || undefined}
      onClick={() => useScm.setState({ branch: branch.ref })}
    >
      <Icon size={15} aria-hidden />
      <span>
        <b>{branch.name}</b>
        <small>{lastOf(branch)}</small>
      </span>
      <span className="scm-apart">{apart(branch, trunk || 'yours')}</span>
      <span className={`scm-stands scm-stands-${row.tone}`}>
        {row.state || (branch.worktree ? 'in its own folder' : '')}
      </span>
    </button>
  )
}

/** One piece of work that is no branch to choose: an agent's copy with its one button, or what was said. */
function PlainRow({ row }: { row: Row }) {
  const { act } = row
  return (
    <div className="scm-plain-row">
      <span>
        <b>{row.what}</b>
        {row.small && <small>{row.small}</small>}
      </span>
      <span className={`scm-stands scm-stands-${row.tone}`}>{row.state}</span>
      {act && (
        <Act
          label={`${act.label} ${row.what}`}
          onClick={() =>
            makeWay(() => {
              // See changes: the copy's own lines in the Workspace; Take in… and Look: the agent's window, where its card is.
              if (act.copy) useApp.getState().openFiles(`copy:${act.agentId}`)
              else useApp.getState().select(`agent:${act.agentId}`)
            })
          }
        >
          {act.label}
        </Act>
      )}
    </div>
  )
}

/** The branch you are on: where it stands, and what puts it on the remote or has it follow one there. */
function YourBranch({ repo: { git, actions } }: { repo: Repo }) {
  const onNone = !git.upstream || git.upstream_here
  const on = git.branch !== null && git.born && onNone
  return (
    <section className="scm-card" aria-label="The chosen branch">
      <h2>{git.branch ?? 'No branch'}</h2>
      <p className="scm-note">
        {git.branch ? 'You are on it. ' : ''}
        {standing(git)}
        {!onNone && ` It follows ${git.upstream}.`}
      </p>
      {on && git.remotes && (
        <div className="scm-buttons">
          {git.there ? (
            <Act
              className="btn btn-small scm-main"
              working={actions.working}
              title={`git branch --set-upstream-to=${git.there}: nothing is sent`}
              onClick={() => actions.sync('track')}
            >
              Follow {git.there}
            </Act>
          ) : (
            <Act
              className="btn btn-small scm-main"
              working={actions.working}
              title="git push: the branch goes there for the first time - asked first"
              onClick={() => actions.sync('push')}
            >
              Publish this branch
            </Act>
          )}
        </div>
      )}
      {on && !git.remotes && (
        <p className="scm-note">This repository has no remote: there is nowhere to publish it to.</p>
      )}
    </section>
  )
}

/** What it has that yours has not, and the other way round; '' where git did not count. */
function held({ ahead, behind }: Branch, trunk: string): string {
  if (ahead === null || behind === null) return ''
  const has = ahead ? `It has ${many(ahead, 'commit')} that ${trunk} does not` : `Everything in it is in ${trunk}`
  return behind ? `${has}; ${trunk} has ${behind} that it does not.` : `${has}.`
}

/** Another branch: how far it is from yours, and what can be done with it - or why not now. */
function OtherBranch({ row, branch, top, projectId }: { row: Row; branch: Branch; top: GitStatus; projectId: string }) {
  const { switching, refused, switchTo } = useSwitch(projectId)
  const why = branch.worktree
    ? `It is open in its own folder, ${branch.worktree}: git switches to it only there.`
    : top.switch_blocked && `${top.switch_blocked}.`
  return (
    <section className="scm-card" aria-label="The chosen branch">
      <h2>{branch.name}</h2>
      <p className="scm-note">{held(branch, top.branch || 'the commit you are on')}</p>
      {row.small && <p className="scm-note">{row.small}</p>}
      <div className="scm-buttons">
        {!branch.remote && (
          <Act
            className="btn btn-small scm-main"
            why={why}
            working={switching}
            title={`Your folder goes to how ${branch.name} has it`}
            onClick={() => switchTo(branch.name)}
          >
            Switch to it
          </Act>
        )}
        <Act
          title="In the Workspace on the canvas, read only: nothing is switched"
          onClick={() => makeWay(() => useApp.getState().lookAt(branch.ref))}
        >
          <Eye size={14} aria-hidden />
          Look at its files
        </Act>
      </div>
      {!branch.remote && why && <p className="scm-note">To switch: {why}</p>}
      {refused && (
        <p role="alert" className="alert">
          {refused}
        </p>
      )}
    </section>
  )
}
