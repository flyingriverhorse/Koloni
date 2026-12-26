/** Settings' sections, in order: every project's and chat's. (Notifications, one of its own before 0.2.4, is under When
 *  you're asked.) */
export type AppSection = 'agents' | 'asking' | 'limits' | 'memory' | 'voice' | 'data'
export const APP_SECTIONS: [AppSection, string][] = [
  ['agents', 'How agents work'],
  ['asking', 'When you’re asked'],
  ['limits', 'Limits and money'],
  ['memory', 'Memory and web'],
  ['voice', 'Voice'],
  ['data', 'Your data'],
]
export const nameOf = (section: AppSection) => APP_SECTIONS.find(([key]) => key === section)![1]

/** What was a section of its own, or a part with a name, before: where it is now - the setting it opens at, or what is
 *  folded there. Ctrl+K still finds each by its old name. */
export const APP_MOVED = {
  'own-commands': ['agents', 'Slash commands'],
  commands: ['asking', 'Commands and secrets'],
  'more-limits': ['limits', 'More limits'],
  notifications: ['asking', 'Notifications', 'notify_desktop'],
} as const satisfies Record<string, readonly [AppSection, string, string?]>
export type AppPlace = keyof typeof APP_MOVED
/** The sections' names before, which Ctrl+K still finds them by. */
export const APP_OLD_NAMES: Partial<Record<AppSection, string[]>> = {
  agents: ['Agents'],
  asking: ['Asking and away'],
}
