import { ArrowUp, ArrowsClockwise, Cloud } from '@phosphor-icons/react'
import { useEffect, useRef, type KeyboardEvent, type ReactNode } from 'react'
import { Act } from './Act'
import { BranchesArea } from './BranchesArea'
import { ChangesArea } from './ChangesArea'
import { CommandsDialog } from './CommandsDialog'
import { lookWhy } from './commands'
import { mainFor, press } from './commit'
import { HistoryArea } from './HistoryArea'
import type { Read, Repo } from './repo'
import { useGit, type Area } from './scm'
import { BranchButton, Busy, NotRead, Said } from './SmallWindow'
import { TakeBackArea } from './TakeBackArea'
import { filesOf, home, isCommit, many, nextStep, pushBeside, stations, type Station } from './words'

const AREAS: Area[] = ['changes', 'history', 'branches', 'back']
const NAMES: Record<Area, string> = { changes: 'Changes', history: 'History', branches: 'Branches', back: 'Take back' }

/**
 * The full page, over the canvas: the strip that says where your work stands, and four parts under it - Changes,
 * History, Branches, Take back -, with every command, searchable, behind one button.
 */
export function FullPage({
  projectId,
  read,
  repo,
  reload,
  asking,
  area,
  onArea,
  onBack,
}: {
  projectId: string
  read: Read
  repo: Repo | null
  reload: () => void
  asking: ReactNode
  area: Area
  onArea: (area: Area) => void
  onBack: () => void
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  // The focus into the page as it opens, not left on the button that is gone with the small window.
  useEffect(() => heading.current?.focus(), [])
  const none = !!read && 'git' in read && read.git === null
  return (
    <section className="scm-page" aria-label="Source control">
      <header className="scm-top">
        <h1 ref={heading} tabIndex={-1}>
          Source control
        </h1>
        {repo && (
          <>
            <BranchButton repo={repo} asks />
            <Tabs repo={repo} area={area} onArea={onArea} />
            <CommandsDialog repo={repo} />
          </>
        )}
        <button type="button" className="btn" onClick={onBack}>
          Back to the chat
        </button>
      </header>
      <NotRead read={read} reload={reload} />
      {none && (
        <div className="scm-empty">
          <b>No git to show</b>
          <p>This folder is not the top folder of a git repository, or git did not answer.</p>
        </div>
      )}
      {repo && (
        <>
          <Busy repo={repo} />
          <Strip repo={repo} onArea={onArea} />
          <Said repo={repo} asking={asking} />
          <div role="tabpanel" id="scm-panel" aria-labelledby={`scm-tab-${area}`}>
            {area === 'changes' && <ChangesArea repo={repo} />}
            {area === 'history' && <HistoryArea repo={repo} />}
            {area === 'branches' && <BranchesArea repo={repo} projectId={projectId} />}
            {area === 'back' && <TakeBackArea repo={repo} />}
          </div>
        </>
      )}
    </section>
  )
}

/** The page's parts, each with how many wait in it where that is known; the arrows move between them. */
function Tabs({ repo, area, onArea }: { repo: Repo; area: Area; onArea: (area: Area) => void }) {
  const { git, projectId, stashes } = repo
  const top = useGit(projectId)
  const counts: Record<Area, number | undefined> = {
    changes: filesOf(git).length,
    history: undefined,
    branches: top ? top.branches.filter(one => !one.remote).length + Number(!!top.branch) : undefined,
    back: git.discards.length + stashes.length,
  }
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const step = { ArrowRight: 1, ArrowLeft: AREAS.length - 1 }[event.key]
    if (!step) return
    event.preventDefault()
    const next = AREAS[(AREAS.indexOf(area) + step) % AREAS.length]
    onArea(next)
    event.currentTarget.querySelector<HTMLElement>(`#scm-tab-${next}`)?.focus()
  }
  return (
    <div role="tablist" aria-label="Source control" className="scm-tabs" onKeyDown={onKeyDown}>
      {AREAS.map(one => (
        <button
          key={one}
          id={`scm-tab-${one}`}
          type="button"
          role="tab"
          aria-selected={one === area}
          aria-controls="scm-panel"
          tabIndex={one === area ? 0 : -1}
          onClick={() => onArea(one)}
        >
          {NAMES[one]}
          {!!counts[one] && <small>{counts[one]}</small>}
        </button>
      ))}
    </div>
  )
}

const TO: Record<Station['key'], Area> = { folder: 'changes', next: 'changes', committed: 'history', sent: 'history' }

/**
 * Where your work stands, on its way: in your folder, in the next commit, committed and not sent, on the remote - and
 * the next step in one sentence, with its button where it is not a commit. Push is here while commits wait to be sent.
 */
function Strip({ repo, onArea }: { repo: Repo; onArea: (area: Area) => void }) {
  const { git, actions, draft } = repo
  const main = mainFor(git, draft)
  const sends = !isCommit(main)
  const beside = pushBeside(git, main)
  return (
    <section className="scm-way" aria-label="Where your work stands">
      {stations(git).map(one => (
        <button
          key={one.key}
          type="button"
          className={`scm-station${one.n ? ' scm-has' : ''}${one.full ? ' scm-full' : ''}`}
          onClick={() => onArea(TO[one.key])}
        >
          <Cell n={one.n} />
          <span>
            <b>{one.title}</b>
            <small>
              {/* (the cell's number is a picture's: said here, where the words need it) */}
              {!!one.n && one.key !== 'folder' && <span className="visually-hidden">{one.n} </span>}
              {one.said}
            </small>
          </span>
        </button>
      ))}
      <div className="scm-next">
        <p>{nextStep(git, main, draft.words.message)}</p>
        {sends && (
          <Act
            className="btn btn-small scm-main"
            why={main.why}
            working={actions.working}
            title={main.form}
            onClick={() => press(main, actions, draft)}
          >
            {main.label}
          </Act>
        )}
        {beside && (
          <Act
            why={beside.why}
            working={actions.working}
            title="git push: what is committed already; your ticks stay"
            onClick={() => actions.sync('push')}
          >
            <ArrowUp size={14} aria-hidden />
            Push {many(beside.n, 'commit')}
          </Act>
        )}
        {!lookWhy(git) && (
          <Act
            className="btn btn-small scm-look"
            working={actions.working}
            title="git fetch: reads what is new there; none of your files move"
            onClick={() => actions.sync('fetch')}
          >
            <ArrowsClockwise size={14} aria-hidden />
            Look at {home(git)} again
          </Act>
        )}
      </div>
    </section>
  )
}

/** A station's cell of the comb: how many wait there, or a cloud where that is not known or not a number. */
function Cell({ n }: { n: number | null }) {
  return (
    <span className="scm-cell" aria-hidden>
      <svg viewBox="0 0 74 84">
        <path d="M37 2L72 22V62L37 82L2 62V22Z" />
      </svg>
      {n === null ? <Cloud size={22} /> : <span>{n}</span>}
    </span>
  )
}
