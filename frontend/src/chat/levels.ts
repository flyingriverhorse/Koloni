import type { AppSettings, Conversation, PermissionMode } from '../api/types'

/** Each permission level: its name, its short name on the comb's button, what it does in a line, and its comb's cells (0.1.5;
 *  one level since 0.2.1: Auto-edit files is gone). */
export const LEVELS: Record<PermissionMode, { name: string; short: string; says: string; cells: 1 | 2 }> = {
  full_auto: {
    name: 'Full auto',
    short: 'Full auto',
    // (0.2.1: no command card - the judge's "risky" is refused; the user asks for it again in words.)
    says: 'Changes and commands run; a command the judge finds risky is not run - ask again in your own words to have it run',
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

/** What Plan first does (slice 49). */
export const PLAN_FIRST = 'Each new message gets a plan to approve before anything changes'

/** A chat's level (null: before the first chat, not known yet), Plan first and model. */
export type Start = Pick<Conversation, 'plan_first' | 'provider_id' | 'model_id'> & {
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
  }
}
