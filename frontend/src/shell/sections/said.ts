import type { AppSettings, Budget, JudgeOut, Project, Storage } from '../../api/types'
import type { VoiceSettings } from '../../voice/voice'
import { USUAL } from './usual'
import { several } from '../../usage/budgetText'

/**
 * Each section of Settings first reads itself in a sentence or two (0.1.10): what happens now, made from the values as
 * they stand on the page - `{...settings, ...what its Save would send}` - so it changes as they are changed. A clause
 * whose value is not known is left out, never guessed.
 */
type AppNow<K extends keyof AppSettings> = Pick<AppSettings, K>

export const times = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`

const LEAD: Record<AppSettings['lead_work'], string> = {
  delegates: 'The Orchestrator plans, asks and checks; sub-agents change the files.',
  decides: 'The Orchestrator makes a small change itself; bigger work goes to a sub-agent.',
  itself: 'The Orchestrator changes the files itself.',
}
/** Settings › How agents work (0.1.11). (What a new chat starts with is said after it: `NewChatStart.newChatSaid`; its
 *  teams and folders are the Project page's.) `answer_in`: the language agents write in, '' Auto - left out until read. */
export function agentsSaid(now: AppNow<'lead_work' | 'suggest_tasks' | 'suggest_tier'> & { answer_in?: string }) {
  const language =
    now.answer_in === undefined
      ? ''
      : ` Agents answer in ${now.answer_in ? now.answer_in : 'the language you write in'}.`
  const scout = now.suggest_tasks
    ? `After each turn the Scout suggests follow-up tasks, from the ${now.suggest_tier} tier.`
    : 'No follow-up tasks are suggested.'
  return `${LEAD[now.lead_work] ?? ''}${language} ${scout}`
}

const SPAWN: Record<AppSettings['spawn_approval'], string> = {
  auto: 'Opening a sub-agent asks you when it matters.',
  always: 'Every sub-agent asks you before it opens.',
  never: 'Sub-agents open without asking.',
}

/** What When you’re asked folds under More, as it stands - what the judge does with a risky command (said only while
 *  the judge is on) left out where the sentence's own judge part says it (`judgeSaid`). */
export type Folded = Pick<AppSettings, 'disposable_deletes' | 'longest_command' | 'hide_secrets' | 'canary'> &
  Partial<Pick<AppSettings, 'judge_risky' | 'full_auto_judge'>>

/** What of When you’re asked's More is not its default, in words: its sentence says it, and More's button - so a
 *  folded value that lets more run, or shows more, is never unsaid. */
export function askedMore(now: Folded): string[] {
  return [
    now.full_auto_judge && now.judge_risky === 'ask' && 'a command the judge finds risky waits for you on a card',
    now.disposable_deletes && 'agents delete what is disposable without asking',
    now.longest_command !== USUAL.longest_command && `a command may take ${now.longest_command} minutes at most`,
    !now.hide_secrets && 'secret files are not hidden from commands',
    !now.canary && 'no planted test key',
  ].filter((one): one is string => typeof one === 'string')
}

type Judged = AppNow<'full_auto_judge' | 'judge_risky' | 'judge_words'> & {
  /** The Judge model as read (`/api/judge`): no model to ask (`now` null), or the one asked. Left out until read. */
  judge?: JudgeOut
}

/** Settings › When you’re asked (0.1.11). */
export function askedSaid(
  now: Judged &
    AppNow<'when_away' | 'away_minutes' | 'spawn_approval'> & {
      /** What of More is not its default (`askedMore`). */
      folded?: string[]
    },
) {
  const away =
    now.when_away !== 'lead'
      ? 'Every card waits for you, while you’re away too.'
      : now.away_minutes === 0
        ? 'The Orchestrator answers what it safely can of a card at once.'
        : `When a card has waited ${times(now.away_minutes, 'minute')} - at once while you’re away - the Orchestrator answers what it safely can.`
  const folded = now.folded?.length ? ` Under More: ${now.folded.join('; ')}.` : ''
  return `${judgeSaid(now)} ${away} ${SPAWN[now.spawn_approval] ?? ''}${folded}`.trim()
}

/** When you’re asked's judge: what it does with a command, its box for your words, and whom it asks. */
function judgeSaid(now: Judged) {
  const none = now.judge?.now === null
  const judge = !now.full_auto_judge
    ? 'At Full auto no judge looks at commands: what the list does not stop runs.'
    : none
      ? 'At Full auto no model can be asked for the judge now: each command the list does not stop waits for you on a card.'
      : now.judge_risky === 'ask'
        ? 'At Full auto a small model looks at each command the list does not stop; one it finds risky waits for you on a card.'
        : 'At Full auto a small model looks at each command the list does not stop; one it finds risky is refused and its agent goes another way - after 3 refusals in a row it is told to stop trying.'
  const words =
    now.full_auto_judge && !none && now.judge_words
      ? ' It also lets a delete or a push run when a line you saved names it.'
      : ''
  return `${judge}${words}${now.full_auto_judge && now.judge?.now ? ` ${judgeAsks(now.judge)}` : ''}`
}

/** Whom the judges ask: the model chosen, or the Fast tier's first. */
function judgeAsks(judge: JudgeOut) {
  const own = judge.now && judge.provider_id === judge.now.provider_id && judge.model_id === judge.now.model_id
  return `KOLONİ’s judges ask ${judge.now?.model_id}${own ? '' : ', the Fast tier’s first'}.`
}

const AFTER: Record<AppSettings['after_change'], string> = {
  check: 'After a change tests run, and a Reviewer reads a big or security-touching one',
  tests: 'After a change tests run',
  nothing: 'Nothing is tested or reviewed after a change.',
}

/** Settings › When the work is done (This project's before 0.1.11). (How a team's finished branch reaches yours: the Project page's, 0.1.11.) */
export function doneSaid(
  now: AppNow<'after_change' | 'stronger_model' | 'git_commit'> & { fix_rounds: number | null },
) {
  const back =
    now.after_change === 'nothing'
      ? ''
      : `; failing work goes back ${now.fix_rounds === null ? 'until it passes' : `up to ${times(now.fix_rounds, 'time')}`}${now.stronger_model ? ', then to a stronger model' : ''}.`
  const commit = now.git_commit ? ' Each sub-agent’s work is offered as a git commit.' : ''
  return `${AFTER[now.after_change] ?? ''}${back}${commit}`
}

const amount = (value: number) => value.toLocaleString('en', { maximumFractionDigits: 2 })

/** Settings › Limits and money (This project's before 0.1.11). */
export function moneySaid(
  now: { monthly_budget?: number | null; turn_token_limit?: number | null },
  spend: Budget | null,
) {
  const currency = spend?.currency ? ` ${spend.currency}` : ''
  // (Prices in several currencies: none is added to another - the budget is held for each, the nearest one's spend said.)
  const two = spend !== null && several(spend)
  const month =
    now.monthly_budget == null
      ? 'No monthly budget.'
      : `This month may cost at most ${amount(now.monthly_budget)}${two ? ` in each of ${spend.currencies.join(' and ')} on its own` : currency}: at 80% you are told, at 100% a new message asks before its work starts.`
  const spent =
    spend?.spent != null
      ? ` ${spend.at_least ? 'At least ' : ''}${amount(spend.spent)}${currency} so far${two ? ', the nearest' : ''}.`
      : ''
  const job =
    now.turn_token_limit == null
      ? 'A message’s work has no token limit.'
      : `A message’s work stops past ${amount(now.turn_token_limit)} tokens.`
  return `${month}${spent} ${job}`
}

/** Settings › Memory and web (This project's before 0.1.11). (Where recall also looks is the Project page's since 0.1.11.) */
export function memorySaid(now: AppNow<'auto_notes' | 'search_url' | 'search_order'>) {
  const notes = now.auto_notes
    ? 'After each message’s work a fast model notes what it found.'
    : 'Nothing is noted by itself.'
  const then = now.search_order === 'cli' ? 'a CLI, then the built-in search' : 'the built-in search, then a CLI'
  const search = now.search_url?.trim() ? `your SearXNG first, then ${then}` : then
  return `${notes} A web search asks ${search}.`
}

/** Settings › Notifications (This project's before 0.1.11). */
export function notifySaid(now: AppNow<'notify_desktop' | 'day_note_at'>, available: boolean) {
  const desktop = !available
    ? `A desktop notification is not available on this system${now.notify_desktop ? ', though it is on here' : ''}.`
    : now.notify_desktop
      ? 'A desktop notification shows when an agent notifies you or something waits for you.'
      : 'No desktop notification is shown.'
  return desktop + dayOf(now.day_note_at, available && now.notify_desktop)
}

/** The day's summary is a desktop notification: sent only where one shows (app/nights/clock.py). */
const dayOf = (at: string | null, shows: boolean) =>
  !at
    ? ' No day’s summary is sent.'
    : shows
      ? ` The day’s summary comes at ${at}.`
      : ` The day’s summary at ${at} is sent only with a desktop notification on.`

/** The Project page (This folder before 0.1.11): what of the project the folder’s .koloni/ keeps. */
export function folderSaid(koloni: Project['koloni'] | undefined) {
  if (!koloni) return 'This folder’s .koloni/ is not read by this server.'
  const settings = koloni.settings_kept
    ? 'Some of this project’s settings are kept in .koloni/settings.json in this folder, in git.'
    : 'No setting of this project is kept in this folder.'
  const rules = koloni.rules_kept ? ' Every agent here is given the rules in .koloni/rules.md.' : ''
  return settings + rules
}

/** Settings › Voice: this browser’s. */
export function voiceSaid(now: Pick<VoiceSettings, 'autoRead' | 'mode' | 'language' | 'voice'>, gemini: boolean) {
  const reads = now.mode === 'summary' ? 'a short summary when the work ends' : 'the whole answer as it is written'
  const voice = gemini ? 'Gemini’s voice' : now.voice ? 'the voice you chose' : 'the browser’s own voice'
  return `Auto-read is ${now.autoRead ? 'on' : 'off'}; it reads ${reads}. Dictation listens for ${now.language}; reading aloud is ${voice}. Kept in this browser.`
}

/** Settings › Your data: what KOLONİ's data takes on this machine, once counted, and the places no agent opens. */
export function dataSaid(storage: Storage | null, never: number | null) {
  const sizes = storage ? [storage.db_mb, storage.backups_mb, storage.copies_mb, storage.logs_mb] : []
  const counted = sizes.every(size => size !== null)
  const total = sizes.reduce<number>((sum, size) => sum + (size ?? 0), 0)
  return [
    storage && counted && `KOLONİ’s data takes ${amount(total)} MB on this machine.`,
    never !== null && `${times(never, 'place')} no agent opens, in any project.`,
  ]
    .filter(Boolean)
    .join(' ')
}
