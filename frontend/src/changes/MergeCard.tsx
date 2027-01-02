import { Fragment, type ReactNode, useEffect, useRef, useState } from 'react'
import { titleOf } from '../agents/agentStatus'
import { DecisionCard, type CardDecision } from '../agents/DecisionCard'
import { api } from '../api/client'
import type { Merge, MergeFile } from '../api/types'
import { askedOf, askOf, cameIn, ignoredBy, whose } from './cameIn'
import { Committed } from './Committed'
import { decidedBy, isIn, isKept } from './copies'
import { DiffView } from './DiffView'
import { NeedsYes } from './NeedsYes'
import { ResultLine } from './ResultLine'
import { Hint } from '../shell/Hint'
import type { ConvState } from '../state/applyEvent'
import { type BranchSaid, useApp } from '../state/store'
import { worthALook } from './worthALook'

// B-189: `copies.IGNORED`, the note of a new file git ignores.
const IGNORED_BY_GIT = 'not offered: ignored by git - it is not kept'
// `merge.NO_DIFF`: a kept file with no diff to show (too large, not UTF-8, binary) where the project holds another file
// - which side changed it is not known.
const NO_DIFF = 'there is no diff to show of it, and the project holds another file there'

const KIND: Record<MergeFile['kind'], string> = { new: 'new', changed: 'edit', deleted: 'deleted' }
/** A few of the paths, and how many more. */
const few = (paths: string[]) => paths.slice(0, 3).join(', ') + (paths.length > 3 ? ` +${paths.length - 3} more` : '')

/** What the card shows of each file it asks about, by path: Put it in takes nothing where one moved since. */
export type Shown = Record<string, NonNullable<MergeFile['shown']>>

/** Asked about again: why it is not in the project yet. */
const FileNote = ({ file }: { file: MergeFile }) =>
  file.note && (
    <div className="muted cmd-approval-note merge-note">
      <span className="mono">{file.path}</span> — {file.note}
    </div>
  )

function FileRow({ file, agentId, open = false }: { file: MergeFile; agentId: string; open?: boolean }) {
  return (
    <details className="merge-file" open={open}>
      <summary>
        <span className="mono merge-file-path">{file.path}</span>
        <span className="tag">{KIND[file.kind]}</span>
        {file.additions != null && file.deletions != null && (
          <span className="mono">
            <span style={{ color: 'var(--ok)' }}>+{file.additions}</span>{' '}
            <span style={{ color: 'var(--del)' }}>−{file.deletions}</span>
          </span>
        )}
      </summary>
      {file.diff != null ? (
        <div className="merge-file-diff">
          <DiffView diff={file.diff} />
        </div>
      ) : (
        <p className="muted cmd-approval-note">
          Not text, or too large to show here.{' '}
          {file.kind !== 'deleted' && (
            <button
              type="button"
              className="btn btn-small"
              aria-label={`Open ${file.path}`}
              onClick={() => useApp.getState().openFiles(`copy:${agentId}/${file.path}`)}
            >
              Open it
            </button>
          )}
        </p>
      )}
    </details>
  )
}

/** Where a kept copy is and that Throw it away deletes it: in sight. (A branch's: under Details.) */
const copyNote = (merge: Merge) => (
  <div className="muted cmd-approval-note">
    Its working copy is kept in <span className="mono cmd-approval-path">{merge.kept_in}</span>. Throw it away deletes
    that folder.
  </div>
)

type Branch = NonNullable<Merge['branch']>

/** The card's files by how each stands, and how many are open: what Put it in takes. */
function filesOf(files: MergeFile[]) {
  const ready = files.filter(f => f.state === 'ready')
  // A file your project changed since too (or, of a copy that does not say what it started from, one that differs; or
  // one a card older than 0.2.0 put together line by line): never written by Put it in - copied by hand, if wanted.
  const byHand = files.filter(f => f.state === 'conflict' || f.state === 'merged')
  const applied = files.filter(f => f.state === 'applied')
  const refused = files.filter(f => f.state === 'refused')
  // Of such a copy too: files that differ and that nothing says the agent changed - your own later work, as likely.
  // B-189: a new file git ignores in the project (generated output) is not offered either, and says so in its note.
  const ignored = files.filter(f => f.state === 'left_out' && f.note === IGNORED_BY_GIT)
  const leftOut = files.filter(f => f.state === 'left_out').length - ignored.length
  return { ready, byHand, applied, refused, ignored, leftOut, open: ready.length }
}

/** K-dal-takim: a line's finished work on a git branch of its own, merged whole - not while anything clashes or is in
 * the way. None of a branch kept over a crash: its files are taken in from its copy. */
function branchOf(merge: Merge) {
  const branch = merge.taken?.waits ? (merge.branch ?? null) : null
  const inTheWay = branch ? branch.conflicts.length + branch.dirty.length + (branch.note ? 1 : 0) : 0
  // (Not where all it made is ignored. Else git decides, a refusal says why.)
  return { branch, inTheWay, takes: !!branch && !branch.only_ignored }
}

/** The card's heading: what is asked, of which files. */
function kickerOf(merge: Merge, name: string, { applied }: ReturnType<typeof filesOf>) {
  const ask = askOf(merge, name)
  if (ask) return ask
  // Nothing of it can be put in. The copy was kept on disk: no agent is at work and no file is held. Why it was kept is not
  // on record - its turn broke off, or it holds files that were not taken - so the heading says
  // only what the files say: whether some of it is in the project.
  const before =
    applied.length > 0
      ? `Some of ${name}'s changes are in the project, the rest is kept in its copy`
      : `${name}'s changes did not reach the project`
  return `${before} — nothing ${applied.length > 0 ? 'more ' : ''}of it can be put in from here`
}

/** Its agent did not finish: why, and that this is not the whole of it. */
const CUT_SHORT: Record<NonNullable<Branch['cut_short']>, (name: string) => string> = {
  by_user: name => `Not finished: you stopped ${name} while it worked.`,
  cut_off: name => `Not finished: KOLONİ closed while ${name} was at work, so it may be half done.`,
  unfinished: name => `Not finished: ${name} stopped before it was done.`,
}
/** ...that line; `unfinished`: of a card that does not say why. */
function shortSaid({ branch }: Merge, name: string, unfinished: boolean) {
  if (branch?.cut_short) return CUT_SHORT[branch.cut_short](name)
  return unfinished && `${name} did not finish its work: this is what it had changed.`
}

/** What git ignores of its agent's work: it never goes into the folder, and goes with the card. */
function Ignored({ merge, name }: { merge: Merge; name: string }) {
  const { what, many } = ignoredBy(merge)
  if (!what) return null
  if (merge.branch?.only_ignored)
    return (
      <div className="muted cmd-approval-note">
        So there is nothing to put into your folder. {many ? 'They are' : 'It is'} in{' '}
        <span className="mono cmd-approval-path">{merge.kept_in}</span> until you press Throw it away: copy what you
        want to keep from there first.
      </div>
    )
  return (
    <div className="muted cmd-approval-note">
      {name} also made <span className="mono">{what}</span> -{' '}
      {many ? 'they do not go into your folder, and are' : 'it does not go into your folder, and is'} deleted when you
      press Put it in or Throw it away.
    </div>
  )
}

const ON_TOP =
  'its changes go into your folder with no commit. Files you had changed then hold what the agent made of your version; Undo gives yours back.'
// `BRANCH_ON_YOURS`, in a note that may say more: what the card's own two lines say already.
const ON_YOURS = /(?:^| )the agent( changed .*): nothing is merged or sent over them until you commit yours$/

/** The rest of what a merge waits for, behind the ⓘ of the card's two lines. */
const waitsFor = ({ conflicts, dirty, on_top, note, into }: Branch, name: string) =>
  [
    conflicts.length > 0 &&
      `KOLONİ brings ${into ?? 'your branch'} into its branch and ${name} puts the files together.`,
    dirty.length > 0
      ? 'Put it in looks again first, and never writes over your changes: commit, stash or unstage them.'
      : 'Put it in looks again first: nothing goes in while this stands.',
    note && ON_YOURS.test(note) && `${name}${note.match(ON_YOURS)![1]}.`,
    on_top === '' && `Put in uncommitted: ${ON_TOP}`,
    on_top && `Nor can it be put in uncommitted: ${on_top}.`,
  ]
    .filter(Boolean)
    .join(' ')

/** Of a way of the user's /best: that another of its round, or of a later one, is in, and whose; null: none is, or this
 * card was made after it: its agent was sent on, so it is wanted too. (Undone, it is in no longer.)
 * shortcut: a round is known by its number and who opened it; of two in one answer, one way taken in is said on both.
 * Put the round's own id on record if that is met. */
function chosenOver(conv: ConvState | null, { agent_id, created_at, taken }: Merge) {
  const agent = (of: string) => conv?.agents.find(a => a.id === of)
  const opener = agent(agent_id)?.parent_agent_id
  const mine = taken?.tried?.round ?? 0
  /** (Rounds count up: with a first one begun in between, the later one is of another job.) */
  const later = (way: string, round = 0) =>
    round > mine &&
    !!agent(way) &&
    !conv!.agents.some(a => a.try_round === 1 && a.created_at > created_at && a.created_at < agent(way)!.created_at)
  const other = conv?.merges.find(
    one =>
      one.agent_id !== agent_id &&
      isIn(one) &&
      !(one.decided_at && one.decided_at < created_at) &&
      ((one.taken?.tried?.round === mine && agent(one.agent_id)?.parent_agent_id === opener) ||
        later(one.agent_id, one.taken?.tried?.round)),
  )
  if (!taken?.tried || !opener || !other) return null
  const how = other.commit?.state === 'pull_request' ? 'sent as a pull request' : 'taken in'
  const name = (of: string) => titleOf(agent(of)!.name || agent(of)!.role_name)
  // (One of an earlier round can have this very name.)
  const whose = name(other.agent_id) === name(agent_id) ? '' : `: ${name(other.agent_id)}'s`
  return `Another way was ${how}${whose}. This one was not chosen, so you can throw it away.`
}

/** What a branch's work waits for - conflicts, your changes in the way, git's note - and what to do about it: a line
 * each, the rest behind ⓘ. While it is on the screen it is looked at again, there and as the window gets the focus
 * back: nothing tells KOLONİ of a commit made by hand (K60). `passed`: another way was chosen, this is in only if wanted. */
function NotMergedYet({ id, branch, name, passed }: { id: string; branch: Branch; name: string; passed: boolean }) {
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    let inView = false
    const look = () => {
      if (inView) api.post(`/merges/${id}/look`).catch(() => {}) // (what changed comes as the card's event)
    }
    const seen = new IntersectionObserver(entries => {
      inView = entries.some(entry => entry.isIntersecting)
      look()
    })
    seen.observe(box.current!)
    window.addEventListener('focus', look)
    return () => {
      seen.disconnect()
      window.removeEventListener('focus', look)
    }
  }, [id])
  const { conflicts, dirty } = branch
  const into = branch.into ?? 'your branch'
  const note = branch.note?.replace(ON_YOURS, '')
  const more = <Hint>{waitsFor(branch, name)}</Hint>
  return (
    <div ref={box} className="muted cmd-approval-note merge-note" role="note" aria-label="It cannot go in yet">
      {conflicts.length > 0 && (
        <>
          <div>
            {into} and {name} both changed <span className="mono">{conflicts.join(', ')}</span>, and git cannot put the
            two together.
          </div>
          <div>
            {passed ? 'If you want it too, ask' : 'Ask'} the Orchestrator to have {name} settle it: its next card goes
            in. {dirty.length === 0 && more}
          </div>
        </>
      )}
      {dirty.length > 0 && (
        <>
          <div>
            Your folder has changes that are not committed: <span className="mono">{dirty.join(', ')}</span>
          </div>
          <div>
            Commit them, then press Put it in{branch.on_top === '' && ', or press Put in uncommitted'}. {more}
          </div>
        </>
      )}
      {branch.taken_in && <div>{branch.taken_in}</div>}
      {note && <div>{note}</div>}
    </div>
  )
}

/** The files Put it in leaves: each differs from your project's file as it is now - copy by hand what you want. */
function byHandFiles(byHand: MergeFile[], { kept_in: keptIn, agent_id: agentId }: Merge) {
  // (A copy that does not say what it started from, or a file with no diff to show: which side changed it cannot be told
  // - "changed in your project" only where that is so of every file.)
  const why = byHand.every(f => !f.two_way && f.note !== NO_DIFF)
    ? 'Changed in your project since'
    : 'Differs from your project'
  return (
    <div className="merge-files" role="group" aria-label="Copy by hand">
      <div className="kicker">Copy by hand</div>
      {byHand.map(file => (
        <Fragment key={file.path}>
          <FileNote file={file} />
          <FileRow file={file} agentId={agentId} />
        </Fragment>
      ))}
      <div className="muted cmd-approval-note">
        {why} - Put it in leaves {byHand.length === 1 ? 'it' : 'these'}: copy what you want by hand from{' '}
        {keptIn ? <span className="mono cmd-approval-path">{keptIn}</span> : 'its copy'}, before you throw it away.
      </div>
    </div>
  )
}

/** The files not offered - left out, ignored by git, already in the project, or refused - each said in a line. */
function notOffered({ leftOut, ignored, applied, refused }: ReturnType<typeof filesOf>) {
  return (
    <>
      {leftOut > 0 && (
        <div className="muted cmd-approval-note">
          {leftOut === 1
            ? '1 other file differs from the project and is'
            : `${leftOut} other files differ from the project and are`}{' '}
          not offered: what this copy started from is not known.
        </div>
      )}
      {ignored.length > 0 && (
        <div className="muted cmd-approval-note">
          Not offered, ignored by git (not kept): <span className="mono">{ignored.map(f => f.path).join(', ')}</span>
        </div>
      )}
      {applied.length > 0 && (
        <div className="muted cmd-approval-note">
          Already in the project: <span className="mono">{applied.map(f => f.path).join(', ')}</span>
        </div>
      )}
      {refused.map(file => (
        <div key={file.path} className="muted cmd-approval-note">
          Not taken: <span className="mono">{file.path}</span>
          {file.note && ` — ${file.note}`}
        </div>
      ))}
    </>
  )
}

/** What Open pull request does: the button's title, and behind the card's ⓘ. */
const prSaid = (branch: Branch) =>
  `Open pull request pushes what the branch holds now to GitHub as one commit by KOLONİ - not the agents' own steps - and opens a pull request into ${branch.into ?? 'your branch'}; nothing is merged here, and KOLONİ never merges it.`

/** Whether Throw it away loses work: a file not in the project yet, or a copy whose files could not be read. */
const nowhereElse = ({ files }: Merge) => files.length === 0 || files.some(file => file.state !== 'applied')

interface Props {
  merge: Merge
  /** The agent whose changes these are. */
  name: string
  /** It did not finish its work: what it had changed so far is what is asked about. */
  unfinished?: boolean
  /** Put it in (with what the card shows) or Throw it away. */
  /** `said`: of a branch's card, keep the branch, and Open pull request's `way` (0.2.0: the click's, nothing saved). */
  onDecide: (decision: CardDecision, shown?: Shown, said?: BranchSaid) => Promise<void>
}

/**
 * One card for everything an agent changed: Put it in, Throw it away, and Look at it for the files, each with its diff
 * against the project as it is now. On a branch, Open pull request too; of a kept copy, Put it in takes the files your
 * project did not change since, and the rest are said, to copy by hand. Once it is in, `ResultLine`.
 */
/** 0.2.0: the work the Orchestrator took in with take_in - and the words it quoted as the user's, as it gave them:
 * never checked as theirs (KOLONİ masked them; shown as text, never markup), in an element of its own, its label
 * outside it. 0.2.1: or sent as a pull request, or discarded - then where the work is now. */
function TakenBy({ merge, taken, step }: { merge: Merge; taken: NonNullable<Merge['taken']>; step: ReactNode }) {
  const { said, left } = taken
  const branch = merge.status === 'discarded' ? merge.branch?.name : undefined
  return (
    <>
      <div className="muted cmd-approval-note merge-note" role="note" aria-label="Taken in">
        {decidedBy(merge)}
        {branch && (
          <>
            {' · its work was left on branch '}
            <span className="mono">{branch}</span>
          </>
        )}
        {left && (
          <>
            {' · its folder stays in '}
            <span className="mono cmd-approval-path">{left}</span>
          </>
        )}
        {said ? (
          <>
            {' · it quoted: '}
            <q className="taken-quote">{said}</q>
          </>
        ) : (
          ' · on its own judgement'
        )}
      </div>
      {step}
    </>
  )
}

/** What stays of a decided card: what came of it, by whom it was decided, and its commit or pull request. */
function decided(merge: Merge, name: string) {
  const step = merge.commit ? <Committed merge={merge} name={name} /> : null
  const said = merge.taken?.by === 'orchestrator' ? <TakenBy merge={merge} taken={merge.taken} step={step} /> : step
  return cameIn(merge) ? (
    <ResultLine merge={merge} name={name}>
      {said}
    </ResultLine>
  ) : (
    said
  )
}

/** A branch's other ways in, beside Put it in. */
const otherWays = (branch: Branch | null, take: (way: 'uncommitted' | 'pull_request') => Promise<void>) =>
  [
    // K48: uncommitted changes are in a merge's way, and every file it changed is as its agent began from.
    branch?.on_top === '' && {
      label: 'Put in uncommitted',
      title: ON_TOP,
      onDecide: () => take('uncommitted'),
    },
    branch?.pr_offered && {
      label: 'Open pull request',
      title: prSaid(branch),
      onDecide: () => take('pull_request'),
    },
  ].filter(one => !!one)

/** Under Details: the branch its work was made on, what the buttons do with it, and Keep this branch. */
function BranchDetails(props: { merge: Merge; name: string; keep: boolean; onKeep: (keep: boolean) => void }) {
  const { merge, name, keep, onKeep } = props
  const branch = merge.branch!
  return (
    <>
      <div>
        {name} made these on branch <span className="mono">{branch.name}</span>, in a worktree of its own, where KOLONİ
        committed them. Put it in merges what the branch holds now into{' '}
        <span className="mono">{branch.into ?? 'your branch'}</span> as one commit by KOLONİ - not the agents&apos; own
        steps - then deletes the branch, unless you keep it; Throw it away deletes it.
        {branch.pr_offered && ` ${prSaid(branch)}`}
      </div>
      {!!branch.made_ignored?.length && (
        <div>
          To keep what git ignores, copy it first from its worktree:{' '}
          <span className="mono cmd-approval-path">{merge.kept_in}</span>
        </div>
      )}
      <label>
        <input type="checkbox" checked={keep} onChange={event => onKeep(event.target.checked)} /> Keep this branch after{' '}
        {branch.pr_offered ? 'merging or the pull request' : 'merging'}
      </label>
    </>
  )
}

export function MergeCard({ merge, name: given, unfinished = false, onDecide }: Props) {
  // K-dal-takim D2: "Keep this branch after merging".
  const [keep, setKeep] = useState(false)
  // Look at it: the files, each with its diff.
  const [looking, setLooking] = useState(false)
  // K-dallar: the branch its copy was made on, where the project is now on another (switched outside KOLONİ, or
  // by an agent): what it takes in goes onto that other branch.
  const madeOn = useApp(s => s.conv?.agents.find(a => a.id === merge.agent_id)?.copy?.branch ?? null)
  const now = useApp(s => s.gitBranch)
  const passed = useApp(s => chosenOver(s.conv, merge))
  // N11: its agent as the screen calls it, whatever name it is given - the Lead is the Orchestrator.
  const name = titleOf(given)
  if (!isKept(merge)) return decided(merge, name)
  const got = filesOf(merge.files)
  const { ready, byHand, open } = got
  const shown = Object.fromEntries([...ready, ...byHand].flatMap(f => (f.shown ? [[f.path, f.shown]] : [])))
  const look = worthALook(merge.files)
  const { branch, inTheWay, takes } = branchOf(merge)
  const short = shortSaid(merge, name, unfinished)

  /** Over the files: that it did not finish, the branch it was made on, what else Put it in takes, what a merge waits for, what is worth a look. */
  const heads = () => (
    <>
      {passed && (
        <div className="muted cmd-approval-note merge-note" role="note" aria-label="Not chosen">
          {passed}
        </div>
      )}
      {short && <div className="muted cmd-approval-note">{short}</div>}
      <Ignored merge={merge} name={name} />
      {madeOn && now && madeOn !== now && (
        <div className="muted cmd-approval-note" role="note">
          made on <span className="mono">{madeOn}</span>, the project is now on <span className="mono">{now}</span>
        </div>
      )}
      {branch?.started && (
        <div className="muted cmd-approval-note merge-note" role="note" aria-label="Where it started">
          {branch.started}
        </div>
      )}
      {branch?.taken_out && (
        <div className="muted cmd-approval-note merge-note" role="note" aria-label="Taken back out">
          Not in your project: {branch.taken_out}.
        </div>
      )}
      {branch?.not_taken && (
        <div className="muted cmd-approval-note merge-note" role="note" aria-label="Not in its branch">
          {branch.not_taken}
        </div>
      )}
      {branch && inTheWay > 0 && <NotMergedYet id={merge.id} branch={branch} name={name} passed={!!passed} />}
      {look.length > 0 && (
        <div className="muted cmd-approval-note merge-note" role="note" aria-label="Worth a look">
          <span className="tag tag-warn">Worth a look</span>{' '}
          {look.map(({ why, paths }, i) => (
            <span key={why}>
              {i > 0 && ' · '}
              {why}: <span className="mono">{few(paths)}</span>
            </span>
          ))}
        </div>
      )}
    </>
  )

  const asked = askedOf(merge)
  const groups = () => (
    <>
      {approve && inTheWay === 0 && !passed && <NeedsYes merge={merge} />}
      {asked.map(file => (
        <FileNote key={file.path} file={file} />
      ))}
      {looking && (
        <div className="merge-files" role="group" aria-label="Its files">
          {asked.map(file => (
            <FileRow key={file.path} file={file} agentId={merge.agent_id} open={asked.length === 1} />
          ))}
        </div>
      )}
      {!branch && byHand.length > 0 && byHandFiles(byHand, merge)}
    </>
  )

  // (None of a copy with nothing left to take.)
  const approve = takes || open > 0 ? 'Put it in' : undefined
  const others = otherWays(branch, way =>
    onDecide('approve', shown, way === 'uncommitted' ? { way } : { keep_branch: keep, way }),
  )

  return (
    <DecisionCard
      kicker={kickerOf(merge, name, got)}
      look={
        asked.length > 0 ? { open: looking, first: !!short && !passed, toggle: () => setLooking(!looking) } : undefined
      }
      approve={approve}
      others={approve ? others : []}
      waits={branch ? JSON.stringify([branch.conflicts, branch.dirty, branch.note]) : undefined}
      reject="Throw it away"
      leansNo={!!passed}
      sure={
        nowhereElse(merge) ? `Throw ${name}'s work away? It is nowhere else, and cannot be brought back.` : undefined
      }
      onDecide={decision =>
        decision !== 'approve'
          ? onDecide(decision)
          : branch && keep
            ? onDecide(decision, shown, { keep_branch: keep })
            : onDecide(decision, shown)
      }
      more={takes && <BranchDetails merge={merge} name={name} keep={keep} onKeep={setKeep} />}
    >
      {asked.length > 0 && <div className="muted cmd-approval-note">{whose(asked, name)}</div>}
      {heads()}
      {groups()}
      {notOffered(got)}
      {!branch && copyNote(merge)}
    </DecisionCard>
  )
}
