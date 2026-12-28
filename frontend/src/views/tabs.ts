import type { ConvState } from '../state/applyEvent'
import { keep, stored } from './TwoPane'
import { FOLDER, PREVIEW_OF, keyOf, servedOf } from './views'

/**
 * On a phone the chat and the Canvas are a tab each: there `CANVAS` - what is under the files - is the chat, and this the
 * Canvas alone. On a wide page the two stand beside each other, and this is `CANVAS`.
 */
export const MAP = '~canvas'
/** The two tabs that are always there. */
export const CANVAS = ''
export const SPACE = '~workspace'

/** What stands beside the chat, for one project: the files on tabs, the tab shown, and whether the list of files stands beside a file. */
export interface Middle {
  tabs: string[]
  at: string
  beside: boolean
  /** The answer (`lastAsked`) during which the user went to the Canvas themselves (`goTo`): nothing comes in front of it until the next. */
  stays?: string
}
export const NO_TABS: Middle = { tabs: [], at: CANVAS, beside: false }
/** The chat's newest answer to the user: one an agent's report woke is the same work going on. */
export const lastAsked = (conv: ConvState | null) => conv?.runs.filter(run => !run.woken).at(-1)?.id

const KEY = 'koloni-tabs'
/** A tab of one chat is not kept over a reload or shown in another chat. */
export const ofChat = (tab: string) => /^(copy|preview|draft):/.test(tab)
export const isDraft = (tab: string) => tab.startsWith('draft:')
export const draftOf = (tab: string, conv: ConvState | null) =>
  isDraft(tab) ? conv?.runs.find(run => run.id === tab.slice(6) && run.plan) : undefined

// Different tries can change the same path. A file in a copy stays on that agent's tab.
export function copyOf(tab: string) {
  const [agentId, path] = tab.slice(5).split(/\/(.*)/s)
  return { agentId, path }
}

const isMiddle = (read: unknown): read is Middle => {
  const one = read as Partial<Middle> | null
  return Array.isArray(one?.tabs) && one.tabs.every(tab => typeof tab === 'string') && typeof one.at === 'string'
}
/** Each project's tabs as this browser kept them. */
export function keptTabs(): Record<string, Middle> {
  const read = stored<Record<string, unknown>>(KEY, {}, all => typeof all === 'object' && all !== null)
  return Object.fromEntries(Object.entries(read).filter((one): one is [string, Middle] => isMiddle(one[1])))
}
export const keepTabs = (all: Record<string, Middle>) =>
  keep(
    KEY,
    Object.fromEntries(
      Object.entries(all).map(([project, one]) => [
        project,
        { ...one, tabs: one.tabs.filter(tab => !ofChat(tab)), at: ofChat(one.at) ? CANVAS : one.at },
      ]),
    ),
  )

export const tabsIn = (tabs: string[], conv: ConvState | null) =>
  tabs.filter(tab => {
    if (!ofChat(tab)) return true
    if (!conv) return false
    if (isDraft(tab)) return draftOf(tab, conv)
    if (tab.startsWith('copy:')) return conv.agents.some(a => copyOf(tab).agentId === a.id)
    return servedOf(conv).some(s => tab === `preview:${s.id}`)
  })

/** The tab shown in this chat: the Canvas where the one chosen is another chat's. */
export function tabShown({ at }: Middle, conv: ConvState | null, phone = false) {
  if (at === MAP) return phone ? MAP : CANVAS
  return at === SPACE ? at : (tabsIn([at], conv)[0] ?? CANVAS)
}

/** On `at`: a file not on a tab yet comes at the end, one that is on one keeps its place. `beside`: from the list, which stays beside it. */
export function onTab(middle: Middle, at: string, beside = middle.beside): Middle {
  if (at === CANVAS || at === SPACE || at === MAP) return { ...middle, at }
  const was = middle.tabs.find(tab => keyOf(tab) === keyOf(at))
  return { ...middle, tabs: was ? middle.tabs : [...middle.tabs, at], at: was ?? at, beside }
}

/** What was asked for from outside (`openFiles`): a file on its tab; the Workspace for nothing named, or a folder. */
export const askedFor = (middle: Middle, key: string | null) =>
  onTab(middle, key === null || key.startsWith(FOLDER) ? SPACE : key.replace(PREVIEW_OF, '').replaceAll('\\', '/'))

/** What comes by itself, not asked for by the user: on its tab, shown now only if `front`. */
export const cameTo = (middle: Middle, key: string, front: boolean): Middle => {
  const now = askedFor(middle, key)
  return front ? now : { ...now, at: middle.at, beside: middle.beside }
}

/** A tab closed. The one shown gives its place to the tab before it (of those `drawn`); the first, to the list it stood beside, else the Canvas. */
export function offTab(middle: Middle, tab: string, drawn: string[]): Middle {
  const tabs = middle.tabs.filter(other => other !== tab)
  if (middle.at !== tab) return { ...middle, tabs }
  return { ...middle, tabs, at: drawn[drawn.indexOf(tab) - 1] ?? (middle.beside ? SPACE : CANVAS) }
}
