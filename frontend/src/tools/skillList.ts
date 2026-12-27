import { titleOf } from '../agents/agentStatus'
import type { Role, Skill, SkillRecordRow } from '../api/types'

/** A skill's name as its jar says it: words, not a folder's name. (Its name as it is stands in its panel.) */
export const readable = (name: string) => {
  const words = name.replace(/[-_]+/g, ' ').trim()
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** Its honey, one of theme/tokens.css's eight, by its name: it only tells two jars apart. */
export const honeyOf = (name: string) =>
  `var(--honey-${(Array.from(name).reduce((sum, char) => sum + char.charCodeAt(0), 0) % 8) + 1})`

/** Where it came from, short: a repository by its name; a folder, or "uploaded (…)", as it is on record. */
export const fromOf = (source: string) => {
  const repo = /^https:\/\/github\.com\/([^/]+\/[^/@]+)/.exec(source)
  return repo ? `from ${repo[1]} on GitHub` : source.startsWith('uploaded') ? source : `from ${source}`
}

/** Two names, or one and how many more. */
export const namesOf = (roles: Role[]) =>
  roles.length > 2
    ? `${titleOf(roles[0].name)} and ${roles.length - 1} more`
    : roles.map(role => titleOf(role.name)).join(', ')

/** The last 30 days in a line, from its rows of the record: given, read, or whole in the brief. */
export function lately(rows: SkillRecordRow[]) {
  const sum = (key: 'agents' | 'used' | 'in_brief') => rows.reduce((all, row) => all + row[key], 0)
  const [jobs, read, brief] = [sum('agents'), sum('used'), sum('in_brief')]
  if (jobs === 0) return 'No agent had it in the last 30 days.'
  const whole = brief ? ` Given in full in the brief in ${brief}.` : ''
  return `Read in ${read} of ${jobs} ${jobs === 1 ? 'job' : 'jobs'} in the last 30 days.${whole}`
}

/** A skill that is ready to add: where it is, what it does for you, and the role it is good for. */
export interface ReadySkill {
  name: string
  want: string
  /** The role's name, as KOLONİ has it built in. */
  role: string
}

// shortcut: read as the branch is that day (and shown whole before it is added); to offer one commit only, write
// '@<its 40 characters>' here - KOLONİ reads such an address already (skill_github.py ADDRESS).
const AT = ''
export const addressOf = (ready: ReadySkill) =>
  `https://github.com/obra/superpowers/tree/main/skills/${ready.name}${AT}`

/** From obra/superpowers (MIT). None that plans or decides: given to the Orchestrator, it would do so in your place. */
export const READY_SKILLS: ReadySkill[] = [
  { name: 'test-driven-development', want: 'Writes the test first, then the code', role: 'Coder' },
  { name: 'requesting-code-review', want: 'Has its work looked at before calling it done', role: 'Coder' },
  { name: 'receiving-code-review', want: 'Checks whether a remark is right before acting on it', role: 'Coder' },
  { name: 'systematic-debugging', want: 'Finds why something broke before anything is changed', role: 'Debugger' },
  { name: 'verification-before-completion', want: 'Runs the check before it says “it works”', role: 'Tester' },
]

/** Whether two names are one skill's (extensions/skills.py `named`: whatever the case). */
export const sameName = (one: string, other: string) => one.toLowerCase() === other.toLowerCase()
export const keptNamed = (skills: Skill[], name: string) => skills.find(skill => sameName(skill.name, name))
