import { type ReactNode, useState } from 'react'
import { titleOf } from '../agents/agentStatus'
import { DecisionCard, type SpawnDecision } from '../agents/SpawnApproval'
import type { Merge, MergeFile } from '../api/types'
import { Committed } from './Committed'
import { isKept } from './copies'
import { DiffView } from './DiffView'
import { type BranchSaid, useApp } from '../state/store'
import { worthALook } from './worthALook'

// B-189: `copies.IGNORED`, the note of a new file git ignores.
const IGNORED_BY_GIT = 'not offered: ignored by git - it is not kept'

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
 * The project's check command, run in the agent's copy on what the card would take, before the card asks (slice 3b:
 * by the rule each test line runs by - no button starts it): how it went, as far as that is known, and where it runs.
 */
function Check({ merge, onBranch = false }: { merge: Merge; onBranch?: boolean }) {
  const check = merge.check
  if (!check)
    return (
      <div className="muted cmd-approval-note">
        No tests of its own to run before it is added - every test runs when the Orchestrator calls run_checks.
      </div>
    )
  // (0.1.7: tests it wrote that no part's command can run alone - why, and nothing to run)
  if (!check.command)
    return (
      <div className="merge-files" role="group" aria-label="Test">
        <div className="kicker">Test</div>
        <div className="muted cmd-approval-note">
          {check.note} - every test runs when the Orchestrator calls run_checks.
        </div>
      </div>
    )
  const ran = check.state === 'passed' || check.state === 'failed'

  /** Where it runs, or why a kept copy's is not run. */
  const where = isKept(merge) ? (
    <div className="muted cmd-approval-note">
      The test is not run on a kept copy: its dependency folders are no longer linked.
    </div>
  ) : (
    <div className="muted cmd-approval-note">
      {onBranch
        ? "It runs in the branch's worktree, on what is committed there; what it writes is not merged. "
        : "It runs in the copy, on what Take in would take. What it writes to the copy's own files is put back afterwards; "}
      the dependency folders linked into {onBranch ? 'the worktree' : 'the copy'} (node_modules, .venv, venv) are the
      project's own, and what it writes there stays.
    </div>
  )

  return (
    <div className="merge-files" role="group" aria-label="Test">
      <div className="kicker">Test</div>
      <pre className="cmd-approval-command mono">{check.command}</pre>
      {howItWent(check, ran)}
      {ran && check.stale && (
        <div className="muted cmd-approval-note">
          This result is of an earlier state: the files have changed since the test ran.
          {!isKept(merge) && ' Take in runs it again first.'}
        </div>
      )}
      {check.output && (
        <details className="merge-file">
          <summary>The end of what it wrote</summary>
          <pre className="cmd-approval-command mono">{check.output}</pre>
        </details>
      )}
      {check.state === 'running' && (
        <div className="muted cmd-approval-note">Take in and Discard wait until the test is over.</div>
      )}
      {where}
    </div>
  )
}

/** Where a kept copy is and that Discard deletes it, or what the working copy holds: in sight, as a branch's is (said apart). */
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
function branchOf(merge: Merge, kept: boolean, way: 'merge' | 'pull_request') {
  const branch = kept && !merge.taken?.waits ? null : (merge.branch ?? null)
  const inTheWay = branch ? branch.conflicts.length + branch.dirty.length + (branch.note ? 1 : 0) : 0
  const pr = !!branch && (branch.way === 'pull_request' || (!!branch.ask_way && way === 'pull_request'))
  return { branch, inTheWay, pr }
}

/** The card's heading: what Take in, Merge or Open pull request would do, and of how many files. */
function kickerOf(
  name: string,
  kept: boolean,
  branch: Branch | null,
  pr: boolean,
  { open, applied }: ReturnType<typeof filesOf>,
) {
  // The copy was kept on disk: no agent is at work and no file is held. Why it was kept is not
  // on record - its turn broke off, or it holds files that were not taken - so the heading says
  // only what the files say: whether some of it is in the project.
  const before =
    applied.length > 0
      ? `Some of ${name}'s changes are in the project, the rest is kept in its copy`
      : `${name}'s changes did not reach the project`
  return branch
    ? `${pr ? 'Open a pull request for' : 'Merge'} ${branch.name} into ${branch.into ?? "the project's branch"}? · ${files(open)}`
    : !kept
      ? `Take in ${name}'s work? · ${files(open)}`
      : open > 0
        ? `${before} — take in what it had changed? · ${files(open)}`
        : `${before} — nothing ${applied.length > 0 ? 'more ' : ''}of it can be taken in from here`
}

/** What a branch's merge waits for: conflicts (and who puts them together), your changes in the way, and git's note. */
function notMergedYet(branch: Branch, pr: boolean, name: string) {
  return (
    <div className="muted cmd-approval-note merge-note" role="note" aria-label="Not merged yet">
      {branch.conflicts.length > 0 && (
        <div>
          Changed on both sides, and git does not put them together:{' '}
          <span className="mono">{branch.conflicts.join(', ')}</span>
        </div>
      )}
      {branch.dirty.length > 0 && (
        <div>
          Your uncommitted changes are in the way (commit, stash or unstage them first):{' '}
          <span className="mono">{branch.dirty.join(', ')}</span>
        </div>
      )}
      {branch.taken_in && <div>{branch.taken_in}</div>}
      {branch.note && <div>{branch.note}</div>}
      {!pr && branch.conflicts.length + branch.dirty.length > 0 && (
        <div>Merge looks again first: nothing is merged while any of this stands.</div>
      )}
      {!pr && branch.conflicts.length > 0 && (
        <div>
          Ask the Orchestrator to send {name} on: KOLONİ brings {branch.into ?? 'your branch'} into its branch and{' '}
          {name} puts the files together; its next card merges.
        </div>
      )}
    </div>
  )
}

/** The files Take in leaves: each differs from your project's file as it is now - copy by hand what you want. */
function byHandFiles(byHand: MergeFile[], keptIn: string | null | undefined) {
  // (A copy that does not say what it started from: which side changed a file cannot be told.)
  const why = byHand.every(f => f.two_way) ? 'Differs from your project' : 'Changed in your project since'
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

/** Where a branch's card asks: how finished work reaches your branch, merged here or as a pull request. */
function wayField(
  branch: Branch,
  mergeId: string,
  way: 'merge' | 'pull_request',
  setWay: (way: 'merge' | 'pull_request') => void,
) {
  return (
    <fieldset className="merge-way" aria-label="How finished work reaches your branch">
      <legend className="kicker">How finished work reaches {branch.into ?? 'your branch'}</legend>
      <label>
        <input type="radio" name={`way-${mergeId}`} checked={way === 'merge'} onChange={() => setWay('merge')} /> Merge
        here
      </label>{' '}
      <label title={branch.pr_off ?? undefined}>
        <input
          type="radio"
          name={`way-${mergeId}`}
          checked={way === 'pull_request'}
          disabled={!!branch.pr_off}
          onChange={() => setWay('pull_request')}
        />{' '}
        Open a pull request on GitHub
        {branch.pr_off && <span className="muted"> — not now: {branch.pr_off}</span>}
      </label>
      <div className="muted cmd-approval-note">
        Kept for this project; the Project page can change it. A pull request lets KOLONİ push this project's finished
        branches to GitHub - it never merges one.
      </div>
    </fieldset>
  )
}

/** Where a branch's work was made, and what Merge or Open pull request does with it. */
function branchNote(branch: Branch, pr: boolean, name: string) {
  return (
    <div className="muted cmd-approval-note">
      {name} made these on branch <span className="mono">{branch.name}</span>, in a worktree of its own, where KOLONİ
      committed them.{' '}
      {pr ? (
        <>
          Open pull request pushes what the branch holds now to GitHub as one commit by KOLONİ - not the agents' own
          steps - and opens a pull request into <span className="mono">{branch.into ?? 'your branch'}</span>; nothing is
          merged here, and KOLONİ never merges it. Discard deletes the branch.
        </>
      ) : (
        <>
          Merge brings what the branch holds now into <span className="mono">{branch.into ?? 'your branch'}</span> as
          one commit by KOLONİ - not the agents' own steps - then deletes the branch, unless you keep it; Discard
          deletes it.
        </>
      )}
    </div>
  )
}

interface Props {
  merge: Merge
  /** The agent whose changes these are. */
  name: string
  /** It did not finish its work: what it had changed so far is what is asked about. */
  unfinished?: boolean
  /** A recipe's kept copy: how its teams that ended early ended, and what Take in takes in with it (G1.3, B-84). */
  also?: string
  /** Take in (with what the card shows) or Discard. */
  /** `said`: of a branch's card, keep the branch, and which way it goes (K-dal-takim D2) - only where there is one. */
  onDecide: (decision: SpawnDecision, shown?: Shown, said?: BranchSaid) => Promise<void>
}

/** The card's own button: none on a copy with nothing left to take, Merge or Open pull request on a branch, else Take in. */
const approveOf = (kept: boolean, open: number, branch: Branch | null, pr: boolean) =>
  (kept || !branch) && open === 0 ? undefined : branch ? (pr ? 'Open pull request' : 'Merge') : 'Take in'

/**
 * One card for everything an agent changed: on a branch, Merge or Open pull request; in a kept copy, the files, each
 * with its diff against the project as it is now - Take in takes those your project did not change since, and the
 * rest are said, to copy by hand. Discard throws the branch or the copy away. Once it is in, the card says the commit
 * or the pull request it went in as.
 */
/** 0.1.14: the work the Orchestrator took in with take_in - and the words it quoted as the user's, as it gave them:
 * never checked as theirs (KOLONİ masked them; shown as text, never markup). Work whose own tests did not vouch for
 * it: the fact in its own words, and the reason it gave. Each model text in an element of its own, its label outside
 * it: a quote mark inside one cannot make it read as the other. */
function TakenBy({ taken, step }: { taken: NonNullable<Merge['taken']>; step: ReactNode }) {
  const { said, tests, although, moved } = taken
  const red = tests && redWords(tests, moved)
  return (
    <>
      <div className="muted cmd-approval-note merge-note" role="note" aria-label="Taken in">
        Taken in by the Orchestrator{red && ` although ${red}`}
        {red && (
          <>
            {' · it said: '}
            <q className="taken-reason">{although}</q>
          </>
        )}
        {said && (
          <>
            {' · it quoted: '}
            <q className="taken-quote">{said}</q>
          </>
        )}
        {!said && !red && ' · on its own judgement'}
      </div>
      {step}
    </>
  )
}

/** What a take-in on a reason went in although (`Merge.taken.tests`), each fact in its own words. */
function redWords(tests: string, moved: string | null | undefined): string {
  if (tests === 'failed') return 'its tests failed'
  if (tests === 'stale') return 'its tests ran on an older state'
  if (tests === 'moved') return `its branch had moved since its card: + ${moved ?? 'no file'} · not run on this tip`
  if (tests === 'root') return "it changes a root file from a part's copy"
  return 'its tests did not run'
}

export function MergeCard({ merge, name: given, unfinished = false, also = '', onDecide }: Props) {
  // K-dal-takim D2: "Keep this branch after merging", and - where the card asks - which way finished work goes.
  const [keep, setKeep] = useState(false)
  const [way, setWay] = useState<'merge' | 'pull_request'>('merge')
  // K-dallar: the branch its copy was made on, where the project is now on another (switched outside KOLONİ, or
  // by an agent): what it takes in goes onto that other branch.
  const madeOn = useApp(s => s.conv?.agents.find(a => a.id === merge.agent_id)?.copy?.branch ?? null)
  const now = useApp(s => s.gitBranch)
  // N11: its agent as the screen calls it, whatever name it is given - the Lead is the Orchestrator.
  const teams = useApp(s => s.teams)
  const name = titleOf(given, teams)
  const kept = isKept(merge)
  if (merge.status !== 'pending' && !kept) {
    const step = merge.commit ? <Committed merge={merge} name={name} /> : null
    return merge.taken?.by === 'orchestrator' ? <TakenBy taken={merge.taken} step={step} /> : step
  }
  const got = filesOf(merge.files)
  const { ready, byHand, open } = got
  const shown = Object.fromEntries([...ready, ...byHand].flatMap(f => (f.shown ? [[f.path, f.shown]] : [])))
  const look = worthALook(merge.files)
  const { branch, inTheWay, pr } = branchOf(merge, kept, way)

  /** Over the files: that it did not finish, the branch it was made on, what else Take in takes, what a merge waits for, what is worth a look. */
  const heads = () => (
    <>
      {unfinished && (
        <div className="muted cmd-approval-note">{name} did not finish its work: this is what it had changed.</div>
      )}
      {madeOn && now && madeOn !== now && (
        <div className="muted cmd-approval-note" role="note">
          made on <span className="mono">{madeOn}</span>, the project is now on <span className="mono">{now}</span>
        </div>
      )}
      {also && <div className="muted cmd-approval-note">{also}</div>}
      {branch?.started && (
        <div className="muted cmd-approval-note merge-note" role="note" aria-label="Where it started">
          {branch.started}
        </div>
      )}
      {branch?.not_taken && (
        <div className="muted cmd-approval-note merge-note" role="note" aria-label="Not in its branch">
          {branch.not_taken}
        </div>
      )}
      {branch && inTheWay > 0 && notMergedYet(branch, pr, name)}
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

  /** The files to take in, and those to copy by hand. */
  const groups = () => (
    <>
      {ready.length > 0 && (
        <div className="merge-files" role="group" aria-label="Files to take in">
          {ready.map(file => (
            <FileRow key={file.path} file={file} />
          ))}
        </div>
      )}
      {byHand.length > 0 && byHandFiles(byHand, merge.kept_in)}
    </>
  )

  /** A branch's way (where the card asks), Keep this branch, and where its work was made. */
  const branchParts = (branch: Branch) => (
    <>
      {branch.ask_way && wayField(branch, merge.id, way, setWay)}
      <label className="muted cmd-approval-note">
        <input type="checkbox" checked={keep} onChange={event => setKeep(event.target.checked)} /> Keep this branch
        after {pr ? 'the pull request' : 'merging'}
      </label>
      {branchNote(branch, pr, name)}
    </>
  )

  return (
    <DecisionCard
      kicker={kickerOf(name, kept, branch, pr, got)}
      // (A branch's Merge and Open pull request are their own acts: what reaches git, not a copy taken in.)
      approve={approveOf(kept, open, branch, pr)}
      off={merge.check?.state === 'running'}
      reject="Discard"
      onDecide={decision =>
        decision !== 'approve'
          ? onDecide(decision)
          : branch && (keep || branch.ask_way)
            ? onDecide(decision, shown, { keep_branch: keep, ...(branch.ask_way && { way }) })
            : onDecide(decision, shown)
      }
    >
      {heads()}
      {groups()}
      {notOffered(got)}
      {open > 0 && <Check merge={merge} onBranch={!!branch} />}
      {branch && branchParts(branch)}
      {copyNote(merge, name, kept, !!branch)}
    </DecisionCard>
  )
}
