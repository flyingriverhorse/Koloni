import type { MergeFile } from '../api/types'

/** One reason a change card's files are worth a look, with the files it is of. Reasons only: no score. */
export interface Look {
  why: string
  paths: string[]
}

// Only what Take in or Merge takes - a ready file: the rest say on the card why not (copy by hand, applied, refused, left out).
const OPEN = new Set<MergeFile['state']>(['ready'])
/** A folder git may run programs from at a commit, where the project keeps its hooks in it - or a hook tool's config,
 * which names the commands it runs (`NOT_WRITTEN_UNATTENDED`). */
const HOOKS =
  /(^|\/)(\.(husky|githooks)\/|\.pre-commit-config\.yaml$|\.?lefthook(-local)?\.ya?ml$|\.lintstagedrc(\.[a-z]+)?$|lint-staged\.config\.[a-z]+$|\.?simple-git-hooks\.[a-z]+$)/i
/** What later agents read as the user's words, or what runs once pushed: an instruction file, a file under `.github/` (the
 * Orchestrator's take_in may put it in on its own judgement since 0.2.0 - the card still says so). */
const STEERS = /(^|\/)((agents|claude|gemini)\.md$|\.github\/)/i
const LARGE = 300

type Is = (file: MergeFile) => boolean

const REASONS: [string, Is][] = [
  // (A commit of the work - a kept card's Take in is committed by you, with git - runs them.)
  ['git hook: runs when you commit', file => HOOKS.test(file.path)],
  ['steers agents', file => STEERS.test(file.path)],
  ['deleted', file => file.kind === 'deleted'],
  [
    `over ${LARGE} lines`,
    file => file.additions != null && file.deletions != null && file.additions + file.deletions > LARGE,
  ],
  // Only a file that is not text, or is over 1 MiB, has no diff.
  ['no diff (not text, or over 1 MiB)', file => file.diff == null],
]

/** Why a card's files are worth a look before Take in or Merge, in a fixed order; [] where nothing is. */
export function worthALook(files: MergeFile[]): Look[] {
  const open = files.filter(file => OPEN.has(file.state))
  return REASONS.flatMap(([why, is]) => {
    const paths = open.filter(is).map(file => file.path)
    return paths.length > 0 ? [{ why, paths }] : []
  })
}
