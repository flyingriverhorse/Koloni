import { type ReactNode, useEffect, useRef, useState } from 'react'
import { titleOf } from '../agents/agentStatus'
import { DecisionCard, type CardDecision } from '../agents/DecisionCard'
import { api, errorText } from '../api/client'
import type { Merge, MergeFile } from '../api/types'
import { Committed } from './Committed'
import { decidedBy, isKept } from './copies'
import { DiffView } from './DiffView'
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
const files = (count: number) => `${count} file${count === 1 ? '' : 's'}`
/** A few of the paths, and how many more. */
const few = (paths: string[]) => paths.slice(0, 3).join(', ') + (paths.length > 3 ? ` +${paths.length - 3} more` : '')

/** What the card shows of each file it asks about, by path: Take in takes nothing where one moved since. */
export type Shown = Record<string, NonNullable<MergeFile['shown']>>

function FileRow({ file }: { file: MergeFile }) {
  return (
    <>
      {/* Asked about again: why it is not in the project yet. */}
      {file.note && (
        <div className="muted cmd-approval-note merge-note">
          <span className="mono">{file.path}</span> — {file.note}
        </div>
      )}
      <details className="merge-file">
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
          <p className="muted cmd-approval-note">Not text, or too large to show: there is no diff.</p>
        )}
      </details>
    </>
  )
}

const CHECK_STATE: Record<NonNullable<Merge['check']>['state'], [text: string, tag: string]> = {
  not_run: ['not run', 'tag'],
  running: ['running…', 'tag tag-warn'],
  // Only a check that ended with exit code 0 passed.
  passed: ['passed', 'tag tag-ok'],
  failed: ['failed', 'tag tag-del'],
}

/** How a check went: its state, its exit code once it ran, and its note. */
function howItWent(check: NonNullable<Merge['check']>, ran: boolean) {
  const [text, tag] = CHECK_STATE[check.state]
  return (
    <div className="cmd-approval-where">
      {/* (B-355: one not run, and why, is a warning - a red suite went in unrun) */}
      <span className={check.state === 'not_run' && check.note ? 'tag tag-warn' : tag}>{text}</span>
      {ran && check.exit_code != null && <span className="mono muted">exit code {check.exit_code}</span>}
      {check.note && <span className={check.state === 'not_run' ? undefined : 'muted'}>{check.note}</span>}
    </div>
  )
}

/**
 * The check a card of 0.1.13 stored - the agent's own tests, run by KOLONİ before Take in: shown as it was, read-only.
 * No check runs before a take-in since 0.2.0; a card without one shows nothing here.
 */
function Check({ check }: { check: NonNullable<Merge['check']> }) {
  const ran = check.state === 'passed' || check.state === 'failed'
  return (
    <div className="merge-files" role="group" aria-label="Test">
      <div className="kicker">Test</div>
      {check.command && <pre className="cmd-approval-command mono">{check.command}</pre>}
      {howItWent(check, ran)}
      {ran && check.stale && (
        <div className="muted cmd-approval-note">
          This result is of an earlier state: the files have changed since the test ran.
        </div>
      )}
      {check.output && (
        <details className="merge-file">
          <summary>The end of what it wrote</summary>
          <pre className="cmd-approval-command mono">{check.output}</pre>
        </details>
      )}
    </div>
  )
}

/** Where a kept copy is and that Discard deletes it, or what the working copy holds: in sight. (A branch's: behind its ⓘ.) */
function copyNote(merge: Merge, name: string, kept: boolean, branch: boolean) {
  if (branch) return null
  return (
    <div className="muted cmd-approval-note">
      {kept ? (
        <>
          Its working copy is kept in <span className="mono cmd-approval-path">{merge.kept_in}</span>. Discard deletes
          that folder.
        </>
      ) : (
        `${name} made these in a working copy of its own. Until you decide it holds these files: another agent that wants one waits.`
      )}
    </div>
  )
}

type Branch = NonNullable<Merge['branch']>

/** The card's files by how each stands, and how many are open: what Take in takes. */
function filesOf(files: MergeFile[]) {
  const ready = files.filter(f => f.state === 'ready')
  // A file your project changed since too (or, of a copy that does not say what it started from, one that differs; or
  // one a card older than 0.2.0 put together line by line): never written by Take in - copied by hand, if wanted.
  const byHand = files.filter(f => f.state === 'conflict' || f.state === 'merged')
  const applied = files.filter(f => f.state === 'applied')
  const refused = files.filter(f => f.state === 'refused')
  // Of such a copy too: files that differ and that nothing says the agent changed - your own later work, as likely.
  // B-189: a new file git ignores in the project (generated output) is not offered either, and says so in its note.
  const ignored = files.filter(f => f.state === 'left_out' && f.note === IGNORED_BY_GIT)
  const leftOut = files.filter(f => f.state === 'left_out').length - ignored.length
  return { ready, byHand, applied, refused, ignored, leftOut, open: ready.length }
}

/** K-dal-takim: a line's work on a git branch of its own, merged whole - not while anything clashes or is in the way.
 * k-al-dal: a finished branch waits on a kept card too, and is merged from there. */
function branchOf(merge: Merge, kept: boolean) {
  const branch = kept && !merge.taken?.waits ? null : (merge.branch ?? null)
  const inTheWay = branch ? branch.conflicts.length + branch.dirty.length + (branch.note ? 1 : 0) : 0
  return { branch, inTheWay }
}

/** The card's heading: what Take in or Merge would do, and of how many files. */
function kickerOf(
  name: string,
  kept: boolean,
  branch: Branch | null,
  { open, applied, byHand }: ReturnType<typeof filesOf>,
) {
  // The copy was kept on disk: no agent is at work and no file is held. Why it was kept is not
  // on record - its turn broke off, or it holds files that were not taken - so the heading says
  // only what the files say: whether some of it is in the project.
  const before =
    applied.length > 0
      ? `Some of ${name}'s changes are in the project, the rest is kept in its copy`
      : `${name}'s changes did not reach the project`
  // (G55: a branch's files are what it changes - whether they merge is git's to say, at Merge)
  return branch
    ? `Merge ${branch.name} into ${branch.into ?? "the project's branch"}? · ${files(open + byHand.length)}`
    : !kept
      ? `Take in ${name}'s work? · ${files(open)}`
      : open > 0
        ? `${before} — take in what it had changed? · ${files(open)}`
        : `${before} — nothing ${applied.length > 0 ? 'more ' : ''}of it can be taken in from here`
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
      ? 'Merge looks again first, and never writes over your changes: commit, stash or unstage them.'
      : 'Merge looks again first: nothing is merged while this stands.',
    note && ON_YOURS.test(note) && `${name}${note.match(ON_YOURS)![1]}.`,
    on_top === '' && `Put in uncommitted: ${ON_TOP}`,
    on_top && `Nor can it be put in uncommitted: ${on_top}.`,
  ]
    .filter(Boolean)
    .join(' ')

/** Of a way of the user's /best: that another of its round is in, and whose; null: none is, or this
 * card was made after it: its agent was sent on, so it is wanted too.
 * shortcut: a round is known by its number and who opened it; of two in one answer, one way taken in is said on both.
 * Put the round's own id on record if that is met. */
function chosenOver(conv: ConvState | null, { agent_id, created_at, taken }: Merge) {
  const agent = (of: string) => conv?.agents.find(a => a.id === of)
  const opener = agent(agent_id)?.parent_agent_id
  const other = conv?.merges.find(
    one =>
      one.agent_id !== agent_id &&
      one.status === 'applied' &&
      !(one.decided_at && one.decided_at < created_at) &&
      one.taken?.tried?.round === taken?.tried?.round &&
      agent(one.agent_id)?.parent_agent_id === opener,
  )
  if (!taken?.tried || !opener || !other) return null
  const how = other.commit?.state === 'pull_request' ? 'sent as a pull request' : 'taken in'
  const whose = agent(other.agent_id)!
  return `Another way was ${how}: ${titleOf(whose.name || whose.role_name)}'s. This one was not chosen, so you can discard it.`
}

/** What a branch's merge waits for - conflicts, your changes in the way, git's note - and what to do about it: a line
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
    <div ref={box} className="muted cmd-approval-note merge-note" role="note" aria-label="Not merged yet">
      {conflicts.length > 0 && (
        <>
          <div>
            {into} and {name} both changed <span className="mono">{conflicts.join(', ')}</span>, and git cannot put the
            two together.
          </div>
          <div>
            {passed ? 'If you want it too, ask' : 'Ask'} the Orchestrator to send {name} on: its next card merges.{' '}
            {dirty.length === 0 && more}
          </div>
        </>
      )}
      {dirty.length > 0 && (
        <>
          <div>
            Your folder has changes that are not committed: <span className="mono">{dirty.join(', ')}</span>
          </div>
          <div>
            Commit them, then Merge{branch.on_top === '' && ', or press Put in uncommitted'}. {more}
          </div>
        </>
      )}
      {branch.taken_in && <div>{branch.taken_in}</div>}
      {note && <div>{note}</div>}
    </div>
  )
}

/** The files Take in leaves: each differs from your project's file as it is now - copy by hand what you want. */
function byHandFiles(byHand: MergeFile[], keptIn: string | null | undefined) {
  // (A copy that does not say what it started from, or a file with no diff to show: which side changed it cannot be told
  // - "changed in your project" only where that is so of every file.)
  const why = byHand.every(f => !f.two_way && f.note !== NO_DIFF)
    ? 'Changed in your project since'
    : 'Differs from your project'
  return (
    <div className="merge-files" role="group" aria-label="Copy by hand">
      <div className="kicker">Copy by hand</div>
      {byHand.map(file => (
        <FileRow key={file.path} file={file} />
      ))}
      <div className="muted cmd-approval-note">
        {why} - Take in leaves {byHand.length === 1 ? 'it' : 'these'}: copy what you want by hand from{' '}
        {keptIn ? <span className="mono cmd-approval-path">{keptIn}</span> : 'its copy'}, before you Discard.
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

/** Whether Discard loses work: a file not in the project yet, or a copy whose files could not be read. */
const nowhereElse = ({ files }: Merge) => files.length === 0 || files.some(file => file.state !== 'applied')

interface Props {
  merge: Merge
  /** The agent whose changes these are. */
  name: string
  /** It did not finish its work: what it had changed so far is what is asked about. */
  unfinished?: boolean
  /** Take in (with what the card shows) or Discard. */
  /** `said`: of a branch's card, keep the branch, and Open pull request's `way` (0.2.0: the click's, nothing saved). */
  onDecide: (decision: CardDecision, shown?: Shown, said?: BranchSaid) => Promise<void>
}

/** The card's own button: Merge on a branch, always (git decides, a refusal says why); none on a copy with nothing
 * left to take; else Take in. */
const approveOf = (open: number, branch: Branch | null) => (branch ? 'Merge' : open === 0 ? undefined : 'Take in')

/**
 * One card for everything an agent changed: on a branch, Merge or Open pull request; in a kept copy, the files, each
 * with its diff against the project as it is now - Take in takes those your project did not change since, and the
 * rest are said, to copy by hand. Discard throws the branch or the copy away. Once it is in, the card says the commit
 * or the pull request it went in as.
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

/** Takes work put in uncommitted back out - refused, with the file named, where one is no longer as it was put in. */
function UndoPutIn({ id, name }: { id: string; name: string }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const undo = async () => {
    setBusy(true)
    setError(null)
    try {
      await api.post(`/merges/${id}/undo`) // (what comes of it arrives as events)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <div className="change-actions">
        <button
          type="button"
          className="btn btn-small"
          title={`Every file as it was before ${name}'s changes went in; the work waits on this card again.`}
          disabled={busy}
          onClick={undo}
        >
          Undo
        </button>
      </div>
      {error && (
        <div role="alert" className="alert merge-note">
          {error}
        </div>
      )}
    </>
  )
}

/** What stays of a decided card: its commit step, and by whom it was taken in. */
function decided(merge: Merge, name: string) {
  const step = merge.commit ? (
    <>
      <Committed merge={merge} name={name} />
      {merge.commit.state === 'put_in' && <UndoPutIn id={merge.id} name={name} />}
    </>
  ) : null
  return merge.taken?.by === 'orchestrator' ? <TakenBy merge={merge} taken={merge.taken} step={step} /> : step
}

export function MergeCard({ merge, name: given, unfinished = false, onDecide }: Props) {
  // K-dal-takim D2: "Keep this branch after merging".
  const [keep, setKeep] = useState(false)
  // K-dallar: the branch its copy was made on, where the project is now on another (switched outside KOLONİ, or
  // by an agent): what it takes in goes onto that other branch.
  const madeOn = useApp(s => s.conv?.agents.find(a => a.id === merge.agent_id)?.copy?.branch ?? null)
  const now = useApp(s => s.gitBranch)
  const passed = useApp(s => chosenOver(s.conv, merge))
  // N11: its agent as the screen calls it, whatever name it is given - the Lead is the Orchestrator.
  const name = titleOf(given)
  const kept = isKept(merge)
  if (merge.status !== 'pending' && !kept) return decided(merge, name)
  const got = filesOf(merge.files)
  const { ready, byHand, open } = got
  const shown = Object.fromEntries([...ready, ...byHand].flatMap(f => (f.shown ? [[f.path, f.shown]] : [])))
  const look = worthALook(merge.files)
  const { branch, inTheWay } = branchOf(merge, kept)

  /** Over the files: that it did not finish, the branch it was made on, what else Take in takes, what a merge waits for, what is worth a look. */
  const heads = () => (
    <>
      {passed && (
        <div className="muted cmd-approval-note merge-note" role="note" aria-label="Not chosen">
          {passed}
        </div>
      )}
      {unfinished && (
        <div className="muted cmd-approval-note">{name} did not finish its work: this is what it had changed.</div>
      )}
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

  /** The files to take in, and those to copy by hand - of a kept copy alone: a branch's are all what Merge brings. */
  const toTake = branch ? [...ready, ...byHand] : ready
  const groups = () => (
    <>
      {toTake.length > 0 && (
        <div className="merge-files" role="group" aria-label="Files to take in">
          {toTake.map(file => (
            <FileRow key={file.path} file={file} />
          ))}
        </div>
      )}
      {!branch && byHand.length > 0 && byHandFiles(byHand, merge.kept_in)}
    </>
  )

  /** Keep this branch; behind ⓘ, where its work was made and what the buttons do with it. */
  const branchParts = (branch: Branch) => (
    <div className="muted cmd-approval-note">
      <label>
        <input type="checkbox" checked={keep} onChange={event => setKeep(event.target.checked)} /> Keep this branch
        after {branch.pr_offered ? 'merging or the pull request' : 'merging'}
      </label>{' '}
      <Hint>
        {name} made these on branch <span className="mono">{branch.name}</span>, in a worktree of its own, where KOLONİ
        committed them. Merge brings what the branch holds now into{' '}
        <span className="mono">{branch.into ?? 'your branch'}</span> as one commit by KOLONİ - not the agents&apos; own
        steps - then deletes the branch, unless you keep it; Discard deletes it.
        {branch.pr_offered && ` ${prSaid(branch)}`}
      </Hint>
    </div>
  )

  // 0.2.0: on a branch whose origin is on GitHub, Open pull request beside Merge - the click's own word, never saved.
  const approve = approveOf(open, branch)
  // K48: uncommitted changes are in a merge's way, and every file it changed is as its agent began from.
  const others = [
    branch?.on_top === '' && {
      label: 'Put in uncommitted',
      title: ON_TOP,
      onDecide: () => onDecide('approve', shown, { way: 'uncommitted' as const }),
    },
    branch?.pr_offered && {
      label: 'Open pull request',
      title: prSaid(branch),
      onDecide: () => onDecide('approve', shown, { keep_branch: keep, way: 'pull_request' as const }),
    },
  ].filter(one => !!one)

  return (
    <DecisionCard
      kicker={kickerOf(name, kept, branch, got)}
      // (A branch's Merge and Open pull request are their own acts: what reaches git, not a copy taken in.)
      approve={approve}
      others={approve ? others : []}
      waits={branch ? JSON.stringify([branch.conflicts, branch.dirty, branch.note]) : undefined}
      reject="Discard"
      leansNo={!!passed}
      sure={nowhereElse(merge) ? `Discard ${name}'s work? It is nowhere else, and cannot be brought back.` : undefined}
      onDecide={decision =>
        decision !== 'approve'
          ? onDecide(decision)
          : branch && keep
            ? onDecide(decision, shown, { keep_branch: keep })
            : onDecide(decision, shown)
      }
    >
      {heads()}
      {groups()}
      {notOffered(got)}
      {open > 0 && merge.check && <Check check={merge.check} />}
      {branch && branchParts(branch)}
      {copyNote(merge, name, kept, !!branch)}
    </DecisionCard>
  )
}
