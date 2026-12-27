import type { AppSection } from '../sectionNames'
import type { Around, Now } from './now'
import type { Values } from './setting'
import { totalOf } from './stored'
import type { Storage } from '../../api/types'
import { several } from '../../usage/budgetText'
import { ready } from '../../voice/voice'

/** Each section's one sentence. */
export const SENTENCES: Record<AppSection, string> = {
  agents: 'What a new chat starts with, and how every agent writes.',
  asking: 'What runs without you, and what happens while you are away.',
  limits: 'What a month may cost, and how big a team may get.',
  memory: 'Where a web search goes, and how much of a folder is read.',
  voice:
    'You talk and it is written down; answers are read to you. Both happen on this computer, in Turkish and English. These choices are this browser’s.',
  data: 'Take it with you, bring it back, and see what it takes here.',
}

interface Read {
  values: Values
  now: Now
  around: Around
  storage: Storage | null
}

const agents = ({ values }: Read) =>
  `${values.new_chat_mode === 'full_access' ? 'Full access' : 'Full auto'}${
    values.answer_in === undefined ? '' : `, in ${values.answer_in || 'your language'}`
  }`

function asking({ values }: Read) {
  if (values.when_away === 'waits') return 'Questions wait'
  return values.away_minutes ? `Goes on after ${values.away_minutes} min` : 'Goes on at once'
}

function limits({ values, around: { spend } }: Read) {
  if (values.monthly_budget === null) return 'No budget'
  const currency = spend && !several(spend) && spend.currency ? ` ${spend.currency}` : ''
  return `${Number(values.monthly_budget).toLocaleString('en')}${currency} a month`
}

const memory = ({ values }: Read) =>
  values.search_url ? 'Your SearXNG first' : values.search_order === 'cli' ? 'A CLI searches' : 'Built-in search'

function voice({ values, now }: Read) {
  if (!now.voice.models) return 'Not known yet'
  return ready(now.voice, 'reading') && ready(now.voice, 'listening')
    ? `Reads ${values.mode === 'summary' ? 'a summary' : 'the whole answer'}`
    : 'Not all downloaded'
}

function data({ storage }: Read) {
  const all = totalOf(storage)
  return all === null ? 'Its size is not known' : `${all.toLocaleString('en')} MB here`
}

const SHORT = { agents, asking, limits, memory, voice, data }

/** A section as it stands now, in a few words under its name. */
export const shortOf = (section: AppSection, read: Read) =>
  !read.now.settings && section !== 'voice' && section !== 'data' ? 'Not read yet' : SHORT[section](read)
