import type { Project } from '../../api/types'

export const times = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`

/** The Project page (This folder before 0.1.11): what of the project the folder’s .koloni/ keeps. */
export function folderSaid(koloni: Project['koloni'] | undefined) {
  if (!koloni) return 'This folder’s .koloni/ is not read by this server.'
  return koloni.rules_kept
    ? 'Every agent here is given the rules in .koloni/rules.md, kept in this folder, in git.'
    : 'No setting of this project is kept in this folder.'
}
