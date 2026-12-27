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

/** A place in Settings: a section, what is rarely needed there, a setting by its key. */
export type AppPlace = AppSection | `more-${AppSection}` | `set-${string}`
/** The sections' names before, which Ctrl+K still finds them by. */
export const APP_OLD_NAMES: Partial<Record<AppSection, string[]>> = {
  agents: ['Agents'],
  asking: ['Asking and away'],
}
