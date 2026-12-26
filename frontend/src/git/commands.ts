import type { GitState, GitStatus } from '../api/types'
import { fold } from '../shell/fold'
import { useApp } from '../state/store'
import { amendWhy, commitWhy, dropStash, mainFor, onTopWhy, pullWhy, sentWhy } from './commit'
import type { Repo } from './repo'
import { askOrchestrator, makeWay, requests, showPage, useScm } from './scm'
import { busyWhy, from, home, isCommit } from './words'

/** One thing that can be done here: its name, what it does in a plain sentence, git's own form of it, and why it is off. */
export interface Command {
  group: string
  name: string
  say: string
  form?: string
  why?: string
  act: () => void
}

type Row = Omit<Command, 'group'>

const NO_REMOTE = 'This repository has no remote.'

/** Why there is nothing to look at again: no remote, or a branch that follows another one here. */
export function lookWhy(git: GitState): string | undefined {
  if (!git.remotes) return NO_REMOTE
  return git.upstream_here ? `It follows ${git.upstream}, a branch on this computer.` : undefined
}

/** Fetch, Pull, Push as you would type them, with your credentials and hooks - each with its own questions. */
function remoteRows({ git, actions }: Repo): Row[] {
  const there = home(git)
  return [
    {
      name: `Look at ${there} again`,
      say: 'Reads what is new there. None of your files move.',
      form: 'git fetch',
      why: lookWhy(git),
      act: () => actions.sync('fetch'),
    },
    {
      name: 'Pull',
      say: `Brings what is new on ${from(git)} into your folder, as a plain step forward.`,
      form: 'git pull --ff-only',
      why: pullWhy(git),
      act: () => actions.sync('pull'),
    },
    {
      name: 'Pull, then put yours on top',
      say: 'For when both sides have new commits. If they do not fit, everything goes back as it was.',
      form: 'git pull --rebase',
      why: onTopWhy(git),
      act: () => actions.sync('pull', { rebase: true }),
    },
    {
      name: 'Push',
      say: `Sends your commits to ${there}. Nothing is forced; a branch that is not there yet, and main, are asked about first.`,
      form: 'git push',
      why: git.branch ? (git.remotes ? undefined : NO_REMOTE) : 'You are on no branch.',
      act: () => actions.sync('push'),
    },
    ...(git.branch && !git.upstream && git.there
      ? [
          {
            name: `Follow ${git.there}`,
            say: 'Pull and Push go by it then. Nothing is sent.',
            form: `git branch --set-upstream-to=${git.there}`,
            act: () => actions.sync('track'),
          },
        ]
      : []),
  ]
}

/** Why who commits is not asked now: git knows it already, and says whom - or no commit is next. */
function whoWhy({ git, draft }: Repo): string | undefined {
  if (git.identity) return `Git commits here as ${git.identity.name} <${git.identity.email}>.`
  return isCommit(mainFor(git, draft)) ? undefined : 'It is asked once a commit is next.'
}

function commitRows(repo: Repo): Row[] {
  const { git, actions, draft } = repo
  const why = commitWhy(git, draft)
  return [
    {
      name: mainFor(git, draft).act === 'finish' ? 'Finish the merge' : 'Commit',
      say: 'Saves what is ticked in the history, with your message.',
      form: 'git commit',
      why,
      act: () => draft.commit(),
    },
    {
      name: 'Commit and push',
      say: `Saves it, then sends it to ${home(git)}.`,
      form: 'git commit, git push',
      why,
      act: () => draft.commit({ push: true }),
    },
    {
      name: 'Change the last commit',
      say: 'Its message, and what is ticked goes into it. Only while it is on no remote.',
      form: 'git commit --amend',
      why: amendWhy(git),
      act: () => {
        draft.changeLast(true)
        showPage('changes')
        focusSoon('.scm-message textarea')
      },
    },
    {
      name: 'Undo the last commit',
      say: 'Its changes stay in your folder, ticked. Only while it is on no remote.',
      form: 'git reset --soft HEAD~1',
      why: sentWhy(git) ?? busyWhy(git),
      act: actions.undoCommit,
    },
    {
      name: 'Say who commits here',
      say: 'Your name and e-mail, for this repository alone.',
      form: 'git config --local',
      why: whoWhy(repo),
      act: () => {
        showPage('changes')
        focusSoon('.scm-identity input')
      },
    },
  ]
}

function changesRows({ git, changes }: Repo): Row[] {
  return [
    {
      name: 'Tick all',
      say: 'Every changed file goes in the next commit, but secrets.',
      form: 'git add',
      why: changes.toStage.length ? undefined : 'Nothing is left to tick but secrets.',
      act: changes.stageAll,
    },
    {
      name: 'Untick all',
      say: 'The next commit holds nothing. Your files stay as they are.',
      form: 'git restore --staged',
      why: git.staged.length ? undefined : 'Nothing is ticked.',
      act: changes.unstageAll,
    },
    {
      name: 'Throw all away',
      say: 'What is not ticked goes back to how it was. KOLONİ keeps what it can, to bring back.',
      form: 'git restore',
      why: changes.rest.length ? busyWhy(git) : 'Nothing to throw away: every change is ticked.',
      act: changes.discardAll,
    },
    {
      name: 'Bring back thrown away files',
      say: 'Shows what KOLONİ still has.',
      why: git.discards.length ? undefined : 'Nothing thrown away is kept.',
      act: () => showPage('back'),
    },
  ]
}

/** Set aside, as the Take back part's own buttons do; the newest one brought back or deleted - asked first. */
function stashRows({ git, actions, stashes, ask }: Repo): Row[] {
  const busy = busyWhy(git)
  const nothing = 'Nothing changed to set aside.'
  const [newest] = stashes
  return [
    {
      name: 'Set my changes aside',
      say: 'The folder goes back to the last commit. New files stay.',
      form: 'git stash push',
      why: busy ?? (git.staged.length + git.changed.length ? undefined : nothing),
      act: () => actions.stash(false),
    },
    {
      name: 'Set my changes aside, new files too',
      say: 'The folder goes back to the last commit. KOLONİ’s own .koloni stays.',
      form: 'git stash push --include-untracked',
      why: busy ?? (git.staged.length + git.changed.length + git.untracked.length ? undefined : nothing),
      act: () => actions.stash(true),
    },
    ...(newest
      ? [
          {
            name: 'Bring back the newest, keep it here',
            say: `“${newest.message}”`,
            form: 'git stash apply',
            why: busy,
            act: () => actions.stashApply(newest.sha, false),
          },
          {
            name: 'Bring back the newest',
            say: `“${newest.message}”`,
            form: 'git stash pop',
            why: busy,
            act: () => actions.stashApply(newest.sha, true),
          },
          {
            name: 'Delete the newest set aside',
            say: `“${newest.message}”`,
            form: 'git stash drop',
            act: () => dropStash(newest, actions, ask),
          },
        ]
      : []),
  ]
}

/** New branch and Switch branch: the page's branch picker; and the project's files on the canvas. */
function branchRows(repo: Repo, top: GitStatus | null): Row[] {
  const why = top ? (top.switch_blocked ? `${top.switch_blocked}.` : undefined) : 'Git is still being read.'
  return [
    {
      name: 'New branch',
      say: 'It starts where you stand, and you go onto it.',
      form: 'git switch -c',
      why,
      act: () => pickBranch(true),
    },
    {
      name: 'Switch branch',
      say: 'Your folder goes to how another branch has it.',
      form: 'git switch',
      why,
      act: () => pickBranch(false),
    },
    {
      name: 'Look at another branch',
      say: `Its files, read only. ${repo.git.branch ? `You stay on ${repo.git.branch}.` : 'Nothing is switched.'}`,
      act: () => showPage('branches'),
    },
  ]
}

/** What the Orchestrator can be asked here: into the chat's message box, sent only when you send it. */
const askRows = ({ git }: Repo): Row[] =>
  requests(git).map(one => ({
    name: one.label,
    say: `Written into the chat’s message box, for you to send: “${one.text}”`,
    act: () => askOrchestrator(one.text),
  }))

const placeRows = ({ git, reload, projectId }: Repo): Row[] => {
  const root = useApp.getState().projects.find(one => one.id === projectId)?.root_path
  return [
    {
      name: 'Read git again',
      say: `The state of ${root ?? 'the folder'}, as it is now.`,
      form: 'git status',
      act: reload,
    },
    {
      name: 'Look at the history',
      say: `The last commits${git.branch ? ` of ${git.branch}` : ''}.`,
      form: 'git log',
      act: () => showPage('history'),
    },
    {
      name: 'Open the Workspace',
      say: 'The project’s files, on the canvas.',
      act: () => makeWay(() => useApp.getState().openFiles()),
    },
  ]
}

/** Everything that works here now, in groups - each row calls what its button calls, with the same questions. */
export function commandsOf(repo: Repo, top: GitStatus | null): Command[] {
  const groups: [string, Row[]][] = [
    [repo.git.remote ?? 'Pull and push', remoteRows(repo)],
    ['Commit', commitRows(repo)],
    ['Changes', changesRows(repo)],
    ['Set aside', stashRows(repo)],
    ['Branches', branchRows(repo, top)],
    ['Ask the Orchestrator', askRows(repo)],
    ['This repository', placeRows(repo)],
  ]
  return groups.flatMap(([group, rows]) => rows.map(row => ({ ...row, group })))
}

/** Those that hold every word typed: the one so named first, then those with it in their name, in their sentence or git's form. */
export function found(commands: Command[], words: string): Command[] {
  const typed = fold(words.trim())
  const wanted = typed.split(/\s+/)
  const holds = (text: string) => wanted.every(word => fold(text).includes(word))
  const rank = (one: Command) => (fold(one.name) === typed ? 0 : holds(one.name) ? 1 : 2)
  return commands.filter(one => holds([one.name, one.say, one.form ?? ''].join(' '))).sort((a, b) => rank(a) - rank(b))
}

/** The page's branch picker opened - on New branch, with `naming`. */
export const pickBranch = (naming: boolean) =>
  useScm.setState(s => ({ pickAsked: { n: (s.pickAsked?.n ?? 0) + 1, naming } }))

/** The focus on what the page draws next (its part changed, or the dialog gone). */
export const focusSoon = (query: string) =>
  requestAnimationFrame(() => document.querySelector<HTMLElement>(query)?.focus())
