import { api } from '../api/client'
import type { BacklogTask, Decision, DecisionLog } from '../api/types'
import { decidedOf, unaskedCommands } from '../chat/waiting'
import type { ConvState } from '../state/applyEvent'

/** `heardOf`'s last text, by the arrays it was made of. */
let heard: [BacklogTask[] | null, ConvState['questions'] | undefined, ConvState['commands'] | undefined, string] = [
  null,
  undefined,
  undefined,
  '',
]

/** What the store hears that changes the log: the To-do list's tasks and, of the open chat, what was decided and waits
 *  for your OK - as one text, so that only a change of it reads the log again. The store's selector runs it on every
 *  update - a token streamed too -: made again only where one of the arrays it reads is another. */
export function heardOf(backlog: BacklogTask[] | null, conv: ConvState | null): string {
  const [was, questions, commands, text] = heard
  if (was === backlog && questions === conv?.questions && commands === conv?.commands) return text
  const made = [
    ...(backlog ?? []).map(task => `${task.id}:${task.status}:${task.po?.lead ?? ''}:${task.po?.seen ?? ''}`),
    ...(conv ? [...decidedOf(conv), ...unaskedCommands(conv)].map(one => one.id) : []),
  ].join(',')
  heard = [backlog, conv?.questions, conv?.commands, made]
  return made
}

/** Who decided, in words. */
const WHO: Record<Decision['who'], string> = {
  orchestrator: 'Orchestrator',
  judge: "KOLONİ's judge",
  your_words: 'Your rule',
  agent: 'Sub-agent',
}

/** Who decided a row, in words: a line of your own message is "Your words"; another rule of yours "Your rule". */
export const whoOf = (row: Decision) =>
  row.who === 'your_words' && row.source === 'message' ? 'Your words' : WHO[row.who]

/** Where a project's decisions are asked (null: those of the chats with none). */
export const decisionsOf = (projectId: string | null) => `${projectId ? `/projects/${projectId}` : ''}/decisions`

/** The project's decision log (null: of the chats with none) from a moment on - or, `unseen`, what waits for your OK, of any age (read only: nothing
 *  adds, changes or deletes a row). Throws ApiError. */
export const readDecisions = (projectId: string | null, since: string | null, unseen = false) =>
  api.get<DecisionLog>(
    `${decisionsOf(projectId)}?` + (unseen ? 'unseen=true' : `since=${encodeURIComponent(since ?? '')}`),
  )

/** Monday's midnight here, of the week `now` is in. */
export const weekStart = (now = new Date()) =>
  new Date(now.getFullYear(), now.getMonth(), now.getDate() - ((now.getDay() + 6) % 7)).toISOString()

/** When something was, as this machine's clock says it: "04:40" today, "Mon 04:40" in the last days, "24 Dec 04:40" before. */
export function stamp(iso: string, now = new Date()): string {
  const at = new Date(iso)
  const time = { hour: '2-digit', minute: '2-digit', hour12: false } as const
  return at.toDateString() === now.toDateString()
    ? at.toLocaleTimeString([], time)
    : now.getTime() - at.getTime() < 6 * 24 * 60 * 60 * 1000
      ? at.toLocaleString([], { weekday: 'short', ...time })
      : at.toLocaleString([], { day: 'numeric', month: 'short', ...time })
}

/** An agent's or a model's words in Markdown, inert: on one line in a code span - no link, image, heading, HTML or
 *  @mention is made of them - fenced longer than any run of backticks in them. */
export function inert(text: string): string {
  const line = text.replace(/\s+/g, ' ').trim()
  const fence = '`'.repeat(Math.max(0, ...(line.match(/`+/g) ?? []).map(run => run.length)) + 1)
  return `${fence} ${line} ${fence}`
}

/** `before`, then the words inert - or nothing, where there are none to show. */
const said = (before: string, text: string | null | undefined) => (text?.trim() ? `${before}${inert(text)}` : '')

/** One row as a line of Markdown: when, who, KOLONİ's sentence, then the words it is of, each inert. */
export function markdownRow(row: Decision, now = new Date()): string {
  const words = said(': ', row.quote) + said(' → ', row.answer) + said(' · why: ', row.why)
  return `- ${stamp(row.at, now)} · ${whoOf(row)} · ${row.what}${words}`
}

/** Copy as Markdown: a plain list to paste into a PR's body, as masked as the screen shows it. */
export function markdown(log: DecisionLog, period: string, now = new Date()): string {
  return [
    `Decided for you (${period}):`,
    '',
    ...log.rows.map(row => markdownRow(row, now)),
    ...(log.more ? ['', newestLine(log.rows.length)] : []),
    ...(log.judge_fine ? ['', fineLine(log.judge_fine)] : []),
  ].join('\n')
}

export const fineLine = (n: number) => `The judge let ${n} ${n === 1 ? 'command' : 'commands'} run.`
/** Where the period had more than the log gives (`DecisionLog.more`). */
export const newestLine = (n: number) => `Showing the newest ${n}.`

/** What the chat's chip says in full: the project's decisions you have not said OK to. */
export const decidedSentence = (n: number): string =>
  n === 1
    ? '1 decision made for you in this project waits for your OK.'
    : `${n} decisions made for you in this project wait for your OK.`

/** What Usage says of a period's decisions (`when`: "today", "this month"), from the log: how many, and how many you
 *  have not seen. */
export function periodSentence(log: DecisionLog, when = 'today'): string {
  const n = log.rows.length
  // (More than the log gives: how many is not known here, so not said.)
  if (log.more) return `Decisions were made for you ${when}.`
  if (n === 0) return `No decisions were made for you ${when}.`
  const unseen = log.rows.filter(row => row.seen === false).length
  const made = n === 1 ? `1 decision was made for you ${when}` : `${n} decisions were made for you ${when}`
  return unseen > 0 ? `${made}, ${unseen} of them you haven't seen.` : `${made}.`
}
