import type { AppSettings, Conversation, PermissionMode, Provider } from '../api/types'

/** Each permission level: its name, its short name on the comb's button, what it does in a line, and its comb's cells (0.1.5;
 *  0.2.1: Auto-edit files is gone, Full access above Full auto - its cells are its rank, `firstChat.refreshed`). */
export const LEVELS: Record<PermissionMode, { name: string; short: string; says: string; cells: 1 | 2 }> = {
  full_auto: {
    name: 'Full auto',
    short: 'Full auto',
    // (0.2.1: no command card - the judge's "risky" is refused; the user asks for it again in words.)
    says: 'Changes and commands run; a command the judge finds risky is not run - ask again in your own words to have it run',
    cells: 1,
  },
  full_access: {
    name: 'Full access',
    short: 'Full access',
    says: 'No judge, no card, no push question in this chat: its agents do what your account can. KOLONİ’s own data and records are still kept from them',
    cells: 2,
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

/** Full auto: commands run on this machine unasked - said on the level's control and in its menu. */
export const RUNS_UNASKED = 'Commands run on this machine without asking.'

/** The one-time confirm on choosing Full access (per browser): it promises no wall. */
export const FULL_ACCESS_CONFIRM =
  'This chat’s agents can do what your account can - change any file, use the network, push - with no second look. Only KOLONİ’s own data and records are kept from them, and that only by reading what they run.'

const JUDGE_ELSEWHERE =
  ' KOLONİ’s judge looks at agents on API-key models, at CLIs run as a session, and at this one’s steps in KOLONİ’s browser: a site marked Ask first, a form, a sign-in.'

/** Who looks at Full auto in a chat whose model is a CLI run Native on its own check (`own_check`): said in the level's menu. */
const WHO_LOOKS: Partial<Record<Provider['kind'], string>> = {
  claude_cli: `Who looks here: Claude Code’s own check, at its own tools.${JUDGE_ELSEWHERE}`,
  codex_cli: `Who looks here: Codex’s own sandbox and review, at its own tools; KOLONİ sees a step only after it ran. On Windows its commands reach the internet unreviewed in Codex’s older sandbox, not in Windows’ own, which “Sign-in: Its own for KOLONİ” uses on an up-to-date Windows 11.${JUDGE_ELSEWHERE}`,
  copilot_cli: `Who looks here: Copilot’s own check, at its own tools.${JUDGE_ELSEWHERE}`,
  agy_cli: `Who looks here: agy’s own check, at its own tools.${JUDGE_ELSEWHERE}`,
}

/** That line for a provider's agents; undefined where KOLONİ looks (`CodexNativeClient.own_check`). */
export const whoLooks = (provider?: Provider) => (provider?.mode === 'native' ? WHO_LOOKS[provider.kind] : undefined)

/** What a step's row says that ran unjudged in a Full access chat (`app.levels.NOT_JUDGED`). */
export const NOT_JUDGED = 'not judged: Full access'

/** Why Full access is not offered (`AppSettings.elevated`; `app.levels.ELEVATED`). */
export const ELEVATED_SAID = 'Not offered while KOLONİ runs as administrator (root): start it as your own user'

const CONFIRMED = 'koloni-full-access-confirmed'

/** Whether this browser was shown the Full access confirm and said yes (`FULL_ACCESS_CONFIRM`). */
export function fullAccessConfirmed(): boolean {
  try {
    return localStorage.getItem(CONFIRMED) === '1'
  } catch {
    return false
  }
}

export function confirmFullAccess() {
  try {
    localStorage.setItem(CONFIRMED, '1')
  } catch {
    // (a browser that keeps nothing asks again next time)
  }
}

/** Whether the work is agreed on first (`plan_first`): Plan first (slice 49), Spec and plan (0.2.2) or neither. */
export type PlanFirst = Conversation['plan_first']

/** Each choice: its name, its short name after the level's on the button, and what it does. */
export const PLAN_FIRST: Record<PlanFirst, { name: string; short: string; says: string }> = {
  off: { name: 'Off', short: '', says: 'The work starts with your message' },
  plan: {
    name: 'Plan first',
    short: 'plan',
    says: 'Each new message gets a plan to approve before anything changes',
  },
  spec: {
    name: 'Spec and plan',
    short: 'spec',
    says: 'All but a small, obvious job is talked over first: the agent writes a design and a plan in .koloni, and asks you before it starts',
  },
}

/** A chat's level (null: before the first chat, not known yet), Plan first and model. */
export type Start = Pick<Conversation, 'plan_first' | 'provider_id' | 'model_id'> & {
  permission_mode: PermissionMode | null
}

/**
 * The level a chat the user opens from this page on `providerId`'s model starts at (null: the Models page's first), as the
 * server makes it (`conversations._made`): that provider's own level while it runs Native (kept in its
 * options - CLI plan §5a), else Settings' - never Full access where KOLONİ runs elevated. Null: Settings not read, not known.
 */
export function startLevel(app: AppSettings | null, providers: Provider[], providerId: string | null) {
  if (!app) return null
  // (one switched off or gone is none to the server: the Models page's first, `conversations._made`)
  const provider = providers.find(p => p.id === providerId && p.enabled !== false) ?? providers[0]
  const own =
    provider?.mode === 'native' ? (provider.options as { level?: PermissionMode } | null | undefined)?.level : null
  const level = own ?? app.new_chat_mode
  return level === 'full_access' && app.elevated ? 'full_auto' : level
}

/**
 * A chat's own level, Plan first and model - or, before there is a chat (the first start), what Settings › How agents
 * work › A new chat starts with says, as the server will make it from this page (`app.db.models.new_chat`) - its model's
 * provider's own level first (`startLevel`): the chat a first message or a pick here opens starts so, and a pick unlike
 * it is made with it (`firstChat`). With Settings not read (not yet, or the read failed) the level is not known: null,
 * never a guess - and no first message makes a chat then (`firstChat.sendInto`).
 * shortcut: a chosen model that cannot be used now is shown before the chat exists, which then starts on the Models
 * page's first (Settings' row says so); look it up here (`NewChatStart.usable`) if that confuses.
 */
export function startOf(chat: Conversation | undefined, app: AppSettings | null, providers: Provider[] = []): Start {
  if (chat) return chat
  return {
    permission_mode: startLevel(app, providers, app?.new_chat_provider_id ?? null),
    plan_first: app?.new_chat_plan_first ?? 'off',
    provider_id: app?.new_chat_provider_id ?? null,
    model_id: app?.new_chat_model_id ?? null,
  }
}
