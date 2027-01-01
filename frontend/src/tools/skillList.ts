import { titleOf } from '../agents/agentStatus'
import type { Skill, SkillRecordRow } from '../api/types'
import { count } from './paste'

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

/** Who read a skill in the last 30 days, by its rows of the record: each role and in how many jobs, the most first. */
export function readersOf(rows: SkillRecordRow[]): [role: string, jobs: number][] {
  const jobs = new Map<string, number>()
  for (const { role_name, agents } of rows) jobs.set(role_name, (jobs.get(role_name) ?? 0) + agents)
  return [...jobs]
    .map(([name, many]): [string, number] => [titleOf(name), many])
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
}

/** The last 30 days in a line: who read it, and in how many jobs. */
export function lately(rows: SkillRecordRow[]) {
  const readers = readersOf(rows)
  if (readers.length === 0) return 'Not read lately.'
  const jobs = readers.reduce((all, [, many]) => all + many, 0)
  return `Read in ${count(jobs, 'job')} in the last 30 days: ${readers.map(([role, many]) => `${role} ${many}`).join(', ')}.`
}

/** A skill that is ready to add: where it is, and what it does for you. */
export interface ReadySkill {
  name: string
  want: string
  /** The GitHub folder its own folder is in. */
  from: string
}

// shortcut: read as the branch is that day (and shown whole before it is added); to offer one commit only, write
// '@<its 40 characters>' here - KOLONİ reads such an address already (skill_github.py ADDRESS).
const AT = ''
export const addressOf = (ready: ReadySkill) => `https://github.com/${ready.from}/${ready.name}${AT}`

const ANTHROPIC = 'anthropics/claude-plugins-official/tree/main/plugins/frontend-design/skills' // Apache 2.0
const PONYTAIL = 'DietrichGebert/ponytail/tree/main/skills' // MIT
const SUPERPOWERS = 'obra/superpowers/tree/main/skills' // MIT
const OURS = 'flyingriverhorse/Koloni/tree/main/skills' // superpowers' (MIT), changed to go by KOLONİ's cards and agents

/** One that plans or decides only as changed for KOLONİ: the Orchestrator reads it too, and the card stays yours. */
export const READY_SKILLS: ReadySkill[] = [
  { name: 'frontend-design', want: 'Gives a page a look of its own, not one like every other', from: ANTHROPIC },
  { name: 'ponytail', want: 'Makes the smallest change that does the whole job', from: PONYTAIL },
  { name: 'ponytail-review', want: 'Finds what a change got wrong, and what it could do without', from: PONYTAIL },
  { name: 'brainstorming', want: 'Asks how it goes today before it designs anything', from: OURS },
  { name: 'writing-plans', want: 'Writes plans that several agents can work from side by side', from: OURS },
  { name: 'test-driven-development', want: 'Writes the test first, then the code', from: SUPERPOWERS },
  { name: 'requesting-code-review', want: 'Has its work looked at before calling it done', from: SUPERPOWERS },
  { name: 'receiving-code-review', want: 'Checks whether a remark is right before acting on it', from: SUPERPOWERS },
  { name: 'systematic-debugging', want: 'Finds why something broke before anything is changed', from: SUPERPOWERS },
  { name: 'verification-before-completion', want: 'Runs the check before it says “it works”', from: SUPERPOWERS },
]

/** Whether two names are one skill's (extensions/skills.py `named`: whatever the case). */
export const sameName = (one: string, other: string) => one.toLowerCase() === other.toLowerCase()
export const keptNamed = (skills: Skill[], name: string) => skills.find(skill => sameName(skill.name, name))
