import type { AppSettings, Conversation, PermissionMode } from '../api/types'
import { AFTER_CHANGE } from '../shell/sections/AfterChange'
import { runsSaid } from '../shell/sections/afterChangeWords'

/** Each permission level: its name, its short name on the comb's button, what it does in a line, and its comb's cells (0.1.5). */
export const LEVELS: Record<PermissionMode, { name: string; short: string; says: string; cells: 1 | 2 | 3 }> = {
  ask: { name: 'Ask before changes', short: 'Ask', says: 'Each file change and command waits for your card', cells: 1 },
  auto_edit: {
    name: 'Auto-edit files',
    short: 'Auto-edit',
    says: 'Writes files at once (revertible); commands still ask',
    cells: 2,
  },
  full_auto: {
    name: 'Full auto',
    short: 'Full auto',
    // (Risky: refused or asked, by Settings' When the judge finds a command risky - this line is shown where it is not read.)
    says: 'Changes and commands run; harmful ones ask, risky ones as Settings says',
    cells: 3,
  },
}

/** Before the first chat, with Settings not read (`startOf`): a level not known, said so - never one it may not be. */
const UNKNOWN = {
  name: 'Not known yet',
  short: 'Not known',
  says: 'Settings › How agents work are not read yet, so the level a new chat starts at is not known',
  cells: 0,
} as const

/** A level as `LEVELS` says it, or one not known yet (null). */
export const levelOf = (mode: PermissionMode | null) => (mode ? LEVELS[mode] : UNKNOWN)

/** Full auto where commands run on this machine, not in Docker: said on the level's control and in its menu. */
export const RUNS_UNASKED = 'Commands run on this machine without asking.'

/** What Plan first does (slice 49). */
export const PLAN_FIRST = 'Each new message gets a plan to approve before anything changes'

/** S10 (plan decision 17): Test and review changes, for one chat - this chat's word (null: Settings'), Settings' After a
 *  change (`project`: what the chat's project follows - the app's since 0.1.11), the command it runs and Fix rounds. */
export interface Checks {
  chat: Conversation['after_change']
  project: AppSettings['after_change']
  /** What runs (`testsRun`): the project's command, or that the Orchestrator names one. */
  command: string
  /** Settings' Fix rounds; null: until it passes (k-canli-016). */
  rounds: number | null
  onChange: (value: Conversation['after_change']) => void
}

/** Whether this chat's changes are checked: its own word, else Settings' (anything but Nothing). */
export const checksOn = ({ chat, project }: Pick<Checks, 'chat' | 'project'>) =>
  chat ? chat === 'on' : project !== 'nothing'

const NONE_HERE = 'nothing is tested or reviewed; each answer says “Not checked”.'

/** The switch's line: what this chat's changes get - as Settings say, off, or on against it - with the command it runs and the Fix rounds. */
export function checksSaid({ chat, project, command, rounds }: Omit<Checks, 'onChange'>): string {
  const theirs = AFTER_CHANGE.find(([value]) => value === project)?.[1] ?? project
  // (On in a project at Nothing is Test and review for this chat: a review too.)
  const runs = runsSaid(command, project !== 'tests', rounds)
  if (chat === 'off') return `Off for this chat: ${NONE_HERE}`
  if (chat === 'on')
    return project === 'nothing' ? `On for this chat · Settings say ${theirs}: ${runs}` : `On for this chat: ${runs}`
  return `As Settings: ${project === 'nothing' ? NONE_HERE : runs}`
}

/** What turning it on or off saves: Settings' (null) where that already says so, else this chat's own word. */
export const checksValue = (on: boolean, project: AppSettings['after_change']): Conversation['after_change'] =>
  on === (project !== 'nothing') ? null : on ? 'on' : 'off'

/** Decision 17: Full auto does not lock the switch - with it off, the menu says what that leaves. */
export const NO_CHECKS_AT_FULL_AUTO = 'Full auto with no checks: nothing checks this chat’s changes'

/** §8: whether the judge's box for your words takes effect by the old choice (Check what I said first on before 0.1.9,
 *  in every project: migration 0200) - else only where the Judge model was measured (`useJudgeMeasured`, `/api/judge`). */
export const wordsMeasured = (settings: Pick<AppSettings, 'full_auto_check'>) => settings.full_auto_check === 'judge'

/** §8: the judge's box for your words as the level menu says it - "unmeasured": on, but not until its measurement. */
export type JudgeWords = 'off' | 'on' | 'unmeasured'
export const judgeWordsOf = (settings: AppSettings | null | undefined): JudgeWords =>
  !settings?.judge_words ? 'off' : wordsMeasured(settings) ? 'on' : 'unmeasured'

/** A chat's level (null: before the first chat, not known yet), Plan first and model. */
export type Start = Pick<Conversation, 'plan_first' | 'provider_id' | 'model_id' | 'lead_auto'> & {
  permission_mode: PermissionMode | null
}

/**
 * A chat's own level, Plan first and model - or, before there is a chat (the first start), what Settings › How agents
 * work › A new chat starts with says, as the server will make it from this page (`app.db.models.new_chat`): the chat a
 * first message or a pick here opens starts so, and a pick unlike it is made with it (`firstChat`). With Settings not
 * read (not yet, or the read failed) the level is not known: null, never a guess - and no first message makes a chat
 * then (`firstChat.sendInto`).
 * shortcut: a chosen model that cannot be used now is shown before the chat exists, which then starts on the Models
 * page's first (Settings' row says so); look it up here (`NewChatStart.usable`) if that confuses.
 */
export function startOf(chat: Conversation | undefined, app: AppSettings | null): Start {
  if (chat) return chat
  return {
    permission_mode: app?.new_chat_mode ?? null,
    plan_first: app?.new_chat_plan_first ?? false,
    provider_id: app?.new_chat_provider_id ?? null,
    model_id: app?.new_chat_model_id ?? null,
    lead_auto: app?.new_chat_lead_auto ?? false,
  }
}
