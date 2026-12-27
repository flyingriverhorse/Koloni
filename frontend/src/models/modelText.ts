import { AGENT_STATUS } from '../agents/agentStatus'
import {
  EFFORTS,
  type Availability,
  type Limits,
  type ModelLately,
  type ModelsKnown,
  type Provider,
  type Usage,
} from '../api/types'
import { count } from '../board/columns'
import { day } from '../usage/cost'
import { amount, balance, leftNow, onCredits, stepsDown, windowWords } from '../usage/limitsText'
import { paidOf, readingOf, type Reading } from './cards'
import { stateOf } from './ModelsPage'

export type Model = Provider['models'][number]
/** Whether something can be used: yes, no, not known, or switched off. Each has a mark of its own shape beside its word. */
export type Look = 'yes' | 'no' | 'what' | 'off'

/** A window in tokens, short: 272k, 1M. */
export const tokens = (n: number) => (n >= 1e6 ? `${+(n / 1e6).toFixed(1)}M` : `${Math.round(n / 1000)}k`)

/** Whether a model can be used now, in a word or two: its own reason, else its provider's. Only from what was read. */
export function usableOf(provider: Provider, model: Model, avail: Availability | null | undefined): [Look, string] {
  if (provider.off_why) return ['off', 'no longer supported']
  if (provider.enabled === false) return ['off', 'provider off']
  if (model.enabled === false) return ['off', model.off_why ? 'not on your plan' : 'switched off']
  const [look, said] = stateOf(provider, avail)
  if (look === 'bad' || said === 'no key yet' || said === 'looking…') return [look === 'bad' ? 'no' : 'what', said]
  const own = avail?.models.find(m => m.name === model.name)
  if (own?.state === 'usable') return ['yes', 'usable']
  if (own?.state === 'unusable') return ['no', 'not offered now']
  return ['what', 'not checked yet']
}

/** The same in a sentence, for the model being read; with why, where the reading said one. */
export function useSaid(provider: Provider, model: Model, avail: Availability | null | undefined): string {
  const [look, word] = usableOf(provider, model, avail)
  if (provider.enabled === false) return 'Its provider is off.'
  if (model.enabled === false) return model.off_why ?? 'Switched off: nobody uses it.'
  const why = avail?.models.find(m => m.name === model.name)?.why
  const agents = provider.for_agents && model.agents
  const who = agents ? 'The Orchestrator may pick it.' : 'Only you pick it, in a chat.'
  if (look === 'yes') return `Usable now. ${who}`
  if (look === 'no') return `Cannot be used now: ${word}.`
  return `${word === 'not checked yet' ? 'Not checked yet' : `Not known if usable: ${word}`}${why ? `: ${why}` : ''}. ${who}`
}

/** Whose words say what a model is good for: yours first, then its CLI's own list's, then the catalogue's. */
export interface GoodFor {
  from: 'you' | 'web' | 'own' | 'catalogue' | 'ask' | 'none'
  text: string
}

/** The user's own word on a model; a note the catalogue wrote into the list is not one. */
export const wordOf = (model: Model, known: ModelsKnown | null) =>
  model.note && !known?.stock_notes.includes(model.note) ? model.note : ''

export function goodFor(
  provider: Provider,
  model: Model,
  known: ModelsKnown | null,
  avail: Availability | null | undefined,
  web?: { text: string | null },
): GoodFor {
  const word = wordOf(model, known)
  if (word) return { from: 'you', text: `You: ${word}` }
  if (web?.text) return { from: 'web', text: `Web: ${web.text}` }
  const own = avail?.models.find(m => m.name === model.name)
  if (own?.note) return { from: 'own', text: `${own.source ?? 'Its own list'}: ${own.note}` }
  if (model.note) return { from: 'catalogue', text: `Catalogue: ${model.note}` }
  if (provider.for_agents && model.agents) return { from: 'ask', text: 'Say what it is good for' }
  return { from: 'none', text: 'Only you pick it, in a chat.' }
}

/** A provider's jar: how full (null: not known), its label, and the line under it. No plan: no honey. */
export interface JarText {
  left: number | null
  big: string
  word: string
  under: string
  /** The credits: a plan counted in them (Copilot), or those beside it (Codex). Only where its CLI said them. */
  credits?: string
  /** What is left where the plan's picks go a tier lower: a line across the jar. */
  mark?: number | null
}

/** A plan's window that is counted ("1,215 of 1,500"), as Copilot's is; not one read too long ago to say. */
const countedOf = (limits: Limits | null | undefined, now: number) =>
  limits?.windows.find(w => stepsDown(w) && w.remaining != null && w.limit && leftNow(w, limits, now) !== null)

/** The credits of a plan as last read: those it runs on now or has beside it, or what the plan itself is counted in. */
function creditsOf(limits: Limits | null | undefined, now: number): string | undefined {
  const { credits } = limits ?? {}
  const running = limits && onCredits(limits)
  if (running) return running
  if (credits?.unlimited) return 'credits unlimited'
  if (credits?.has_credits && credits.balance) return `+ ${balance(credits.balance)} credits`
  const counted = countedOf(limits, now)
  if (!counted) return undefined
  const what = counted.name === 'premium requests' ? 'premium requests' : 'credits'
  return `${amount(counted.remaining!)} of ${amount(counted.limit!)} ${what}`
}

/** What a jar says of a provider: what is left of its plan, else how it is paid. `said`: why it cannot be used now. */
export function jarOf(
  provider: Provider,
  read: {
    limits?: Limits | null
    today?: Usage['by_model'] | null
    avail?: Availability | null
    unkept?: string | null
  },
  now = Date.now(),
): JarText {
  const [look, said] = stateOf(provider, read.avail)
  const paid = paidOf(provider)
  if (look === 'bad' || said === 'no key yet') return { left: null, big: '!', word: 'not now', under: said }
  if (paid === 'this machine') return { left: 0, big: 'free', word: 'here', under: 'runs on this computer' }
  const reading = readingOf(provider, read)
  if (paid === 'API key') {
    // (Its daily limit, where it can be kept, is the amount's second half: "$1.85 / $5".)
    const [spent, ...most] = reading.value.split(' / ')
    const under = provider.plan ? reading.label : [...most.map(m => `of ${m}`), underKey(reading)].join(' ')
    return { left: 0, big: spent, word: provider.plan ? 'no money' : 'today', under }
  }
  return planJar(provider, read.limits, reading, now)
}

const underKey = ({ value, label }: Reading) =>
  value === '–' && label !== 'today' ? label : 'spent today, paid per token'

/** A plan's jar: the window with the least left among those the whole account has. */
function planJar(provider: Provider, limits: Limits | null | undefined, reading: Reading, now: number): JarText {
  const known = (limits?.windows ?? [])
    .map(w => ({ w, left: limits ? leftNow(w, limits, now) : null }))
    .filter((one): one is { w: Limits['windows'][number]; left: number } => one.left !== null)
  const whole = known.filter(one => stepsDown(one.w))
  const [least] = (whole.length ? whole : known).sort((a, b) => a.left - b.left)
  const credits = creditsOf(limits, now)
  if (!least)
    return {
      left: null,
      big: '?',
      word: 'left',
      under: limits === undefined ? 'looking…' : limits?.windows.length ? 'read too long ago' : reading.label,
      ...(credits && { credits }),
    }
  return {
    left: least.left,
    big: `${least.left}%`,
    word: 'left',
    // (Copilot's counts by the month, which it does not say as a length: when it is full again says it.)
    under:
      least.w === countedOf(limits, now)
        ? `left${least.w.resets_at ? `, resets ${day(least.w.resets_at)}` : ''}`
        : `left ${windowWords(least.w)[0]}`,
    ...(credits && { credits }),
    mark: provider.step_down_at ? 100 - provider.step_down_at : null,
  }
}

type Job = ModelLately['jobs'][number]

/** Why a model was picked for a job, by the record: its opener's words, else how the model came to it. Never made up. */
export function whyOf(job: Job): string {
  const level = job.effort ? `${EFFORTS[job.effort]} thinking. ` : ''
  if (job.why) return level + job.why
  if (job.chosen) return `${level}Picked by name; no reason was written.`
  const by = {
    role: 'It is its role’s own model.',
    goes_on: 'It went on with work of its own.',
    order: 'No model was named, so it was next in line.',
  }
  return level + (job.by ? by[job.by] : 'No model was named.')
}

/** What became of a job: its changes, where it asked to have them taken in; else how it ended. */
export function endOf(job: Job): [word: string, look: 'good' | 'bad' | 'plain'] {
  if (job.taken === 'applied') return ['taken in', 'good']
  if (job.taken === 'rejected') return ['turned down', 'bad']
  if (job.taken === 'discarded') return ['not taken in', 'plain']
  if (job.taken === 'pending') return ['waits for you', 'plain']
  if (job.stopped_by_koloni) return ['stopped by KOLONİ', 'bad']
  return [AGENT_STATUS[job.status][0], job.status === 'failed' ? 'bad' : job.status === 'completed' ? 'good' : 'plain']
}

/** How many jobs it had, and that few say little. */
export const jobsSaid = ({ count: many, days }: ModelLately) =>
  many ? `${count(many, 'job')} in ${days} days${many < 3 ? ': too few to say much' : ''}` : 'No jobs yet.'
