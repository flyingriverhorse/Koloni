/**
 * Find a setting, and Ctrl+K's settings: one list - the settings, the parts of a section that are none, and what people
 * look for here and is on another page - asked for in plain words (26 Dec 2026).
 */
import { fold } from '../fold'
import type { PagePlace } from '../ProjectPage'
import type { View } from '../Rail'
import { type AppPlace, type AppSection, nameOf } from '../sectionNames'
import { useApp } from '../../state/store'
import { SETTINGS } from './list'
import { type Around, type Now, nowOf } from './now'
import type { Setting, Value, Values } from './setting'
import { valuesOf } from './values'

/** What is no setting of Settings, and where it is. */
export interface Elsewhere {
  name: string
  /** The page it is on, as the page is called. */
  on: string
  /** Where there, in a sentence. */
  says: string
  /** Other plain words it is asked for by. */
  find: string
  to: AppPlace | PagePlace | { page: View } | 'theme'
}

const part = (section: AppSection, name: string, find: string, folded = false): Elsewhere => ({
  name,
  on: nameOf(section),
  says: `In ${nameOf(section)}.`,
  find,
  to: folded ? `more-${section}` : section,
})
const COMMANDS = part('agents', 'Slash commands', 'own command shortcut /', true)

const PARTS: Elsewhere[] = [
  {
    ...part('data', 'Where your files are kept', 'file folder place stored saved data disk space size big'),
    says: 'KOLONİ’s own data is in its runtime folder on this computer; your projects stay in their own folders.',
  },
  part('data', 'Delete old backups', 'backup remove clean disk space'),
  part('data', 'Export everything', 'backup zip save copy secrets keys move computer'),
  part('data', 'Restore from a file', 'backup import zip'),
  part('data', 'The link to KOLONİ', 'key browser copy new address phone'),
  part('data', 'Work kept for your word', 'copies discard all delete disk space'),
  part('data', 'Always blocked', 'places never open secret folders files', true),
  COMMANDS,
  part('voice', 'What it needs', 'download voice speech model reads aloud writes down'),
]

const PAGES: Elsewhere[] = [
  {
    name: 'A model’s tier',
    on: 'Models',
    says: 'Open a provider: its Models tab has a tier for each model.',
    find: 'tiers fast balanced strongest cheap',
    to: { page: 'models' },
  },
  {
    name: 'How hard it thinks',
    on: 'Agents',
    says: 'Open a role: its Overview tab says how hard it thinks. For one chat it is in the model menu under the message box.',
    find: 'effort thinking reasoning level role',
    to: { page: 'agents' },
  },
  {
    name: 'A role’s model, tools and instructions',
    on: 'Agents',
    says: 'Open a role: its model is under Overview, the rest has tabs of its own.',
    find: 'agent prompt permissions tool skills orchestrator coder reviewer',
    to: { page: 'agents' },
  },
  {
    name: 'Providers and API keys',
    on: 'Models',
    says: 'Open a provider, or add one: its key or its sign-in is under Connection.',
    find: 'add account login log sign connect subscription claude codex copilot agy gemini openai anthropic local model',
    to: { page: 'models' },
  },
  {
    name: 'A provider’s limits',
    on: 'Models',
    says: 'Open a provider: Limits has its money for a day and a month, past which it asks first. Its agents at once are under Connection.',
    find: 'daily limit quota spend',
    to: { page: 'models' },
  },
  {
    name: 'Temperature',
    on: 'Models',
    says: 'Only for a model server on this computer: open its provider, then Server. KOLONİ has no such setting for other models.',
    find: 'top-p sampling random creative gpu layers',
    to: { page: 'models' },
  },
  {
    name: 'Tool servers (MCP)',
    on: 'Tools',
    says: 'Add one there, and say which of its tools may run.',
    find: 'plugin connector browser',
    to: { page: 'tools' },
  },
  {
    name: 'Prices',
    on: 'Usage',
    says: 'What a model’s tokens cost, and in which currency.',
    find: 'price cost currency dollar euro',
    to: { page: 'usage' },
  },
  {
    name: 'What was used and spent',
    on: 'Usage',
    says: 'Tokens and money, by day, chat and model.',
    find: 'spend usage tokens cost history',
    to: { page: 'usage' },
  },
  {
    name: 'What KOLONİ remembers',
    on: 'Memory',
    says: 'Your preferences and what agents learned: read it, correct it or remove it.',
    find: 'memory remember forget preferences rules learned',
    to: { page: 'memory' },
  },
  {
    name: 'Theme',
    on: 'Left menu',
    says: 'Light or dark: the Theme button, at the foot of the left menu.',
    find: 'dark light night mode colour color appearance look',
    to: 'theme',
  },
]

const PROJECT: Elsewhere[] = [
  {
    name: 'Commands and secrets',
    on: 'Project',
    says: 'On this project’s own page: where its commands run, and the secret variables they may see.',
    find: 'environment variable env token shell',
    to: 'run-on',
  },
  {
    name: 'New chats start with',
    on: 'Project',
    says: 'On this project’s own page: the other folders its new chats start with.',
    find: 'folders',
    to: 'new-chats',
  },
  {
    name: 'Runs without asking',
    on: 'Project',
    says: 'On this project’s own page: the sites, commands and requests that ask no more.',
    find: 'allow allowed always approve permission',
    to: 'rules',
  },
  {
    name: 'Tests and git',
    on: 'Project',
    says: 'On this project’s own page: its test commands, its measure command and its git repository.',
    find: 'test command measure commit repository',
    to: 'project',
  },
  {
    name: 'Delete project',
    on: 'Project',
    says: 'At the foot of this project’s own page.',
    find: 'remove',
    to: 'project',
  },
  COMMANDS,
]

/** What a question has and says nothing of what is looked for. */
const FILLER = new Set(
  `a about all an and any are as at be by can could do does everything for from get give go had has have how i if in into is it its
  koloni like m make many may me more most much my not of off on or our re s set setting settings should some switch t
  than that the their them then there these they this those to too turn use using want was we what when where which who why
  will with would you your change`.split(/\s+/),
)

const wordsOf = (text: string) =>
  fold(text)
    .split(/[^\p{L}\p{N}]+/u)
    .filter(Boolean)

/** A word without its ending, where what is left is still a word: spending - spend, stopped - stop, voices - voic. */
function stem(word: string) {
  const cut = word.replace(/(ies|ings?|(?<!e)ed|(?<!s)e?s)$/, '')
  if (cut !== word) return cut.length > 2 && /[aeiouy]/.test(cut) ? cut.replace(/([^aeiouls])\1$/, '$1') : word
  return word.length > 4 ? word.replace(/e$/, '') : word
}

/** The words of a question that count; all of them, where none does ("how many"). */
function asked(question: string) {
  const all = wordsOf(question)
  const telling = all.filter(word => !FILLER.has(word))
  return [...new Set((telling.length ? telling : all).map(stem))]
}

const has = (text: string) => {
  const words = wordsOf(text)
  return (stemmed: string) => words.some(word => word.startsWith(stemmed))
}

export type Thing = { setting: Setting; elsewhere?: undefined } | { elsewhere: Elsewhere; setting?: undefined }

export interface Read {
  values: Values
  now: Now
  around: Around
}

/** What it is called or asked for by, and what else it says. */
function textsOf({ setting, elsewhere }: Thing, { values, now, around }: Read): [called: string, says: string] {
  if (elsewhere) return [`${elsewhere.name} ${elsewhere.find}`, `${elsewhere.on} ${elsewhere.says}`]
  // (One not read yet says what it does at its default.)
  const value: Value = values[setting.key] ?? setting.usual
  const choices = setting.control === 'pick' ? setting.options!(now).map(([, word]) => word) : []
  return [
    `${setting.name} ${setting.find ?? ''}`,
    [setting.says?.(value, values, now, around), ...choices, setting.group, nameOf(setting.section)].join(' '),
  ]
}

/**
 * What is asked for: `best` has the most of the question's words, `rest` fewer. In both, first what has them in its name
 * or in the words it is asked for by. `among`: only of these settings, and nothing elsewhere.
 */
export function search(question: string, read: Read, { project, among }: { project: boolean; among?: Setting[] }) {
  const words = asked(question)
  const things: Thing[] = [
    ...(among ?? SETTINGS.filter(one => !one.hidden?.(read.now))).map(setting => ({ setting })),
    ...(among ? [] : [...PARTS.filter(one => one !== COMMANDS), ...(project ? PROJECT : []), ...PAGES]).map(
      elsewhere => ({ elsewhere }),
    ),
  ]
  const found = things
    .map(thing => {
      const [called, says] = textsOf(thing, read).map(has)
      const named = words.filter(called)
      return { thing, named: named.length, hits: words.filter(word => named.includes(word) || says(word)).length }
    })
    .filter(one => one.hits > 0)
    .sort((a, b) => b.hits - a.hits || b.named - a.named)
  const best = found.filter(one => one.hits === found[0].hits)
  return { best: best.map(one => one.thing), rest: found.slice(best.length).map(one => one.thing) }
}

/** Goes there; the theme's button is on every page: the focus goes to it. */
export function goTo(to: Elsewhere['to'], onPage: (page: View) => void, onPlace = useApp.getState().askSettings) {
  if (to === 'theme')
    document.querySelector<HTMLElement>('.rail [aria-label^="Theme"]')?.focus({ focusVisible: true } as FocusOptions)
  else if (typeof to === 'object') onPage(to.page)
  else onPlace(to)
}

/** Ctrl+K's: what the words find best, each by where it is and its name. */
export function foundPlaces(question: string, around: Around, project: boolean, onPage: (page: View) => void) {
  const now = nowOf()
  return search(question, { values: valuesOf(now), now, around }, { project }).best.map(({ setting, elsewhere }) => ({
    kind: 'Setting',
    name: setting ? `${nameOf(setting.section)} › ${setting.name}` : `${elsewhere.on} › ${elsewhere.name}`,
    go: () => goTo(setting ? `set-${setting.key}` : elsewhere.to, onPage),
  }))
}
