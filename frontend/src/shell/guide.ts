/**
 * Where the guide says more, for a hint's "Learn more →" (`Hint`'s `doc`): every place in one list, so guide.test.ts
 * holds each to a heading of docs/. KOLONİ serves the guide at /guide/; Zensical makes `x.md` into `x/` and a
 * heading into its slug.
 */
export const GUIDE = {
  settingsAgents: 'settings/#how-agents-work',
  settingsAgentsMore: 'settings/#how-agents-work-more',
  newChat: 'settings/#a-new-chat-starts-with',
  settingsAsking: 'settings/#while-youre-away',
  settingsLimits: 'settings/#limits-and-money',
  settingsChecks: 'settings/#checks-and-git',
  settingsTestRuns: 'settings/#when-the-work-is-done-more',
  settingsCommands: 'settings/#commands-and-secrets',
  settingsMemoryWeb: 'settings/#memory-and-web',
  projectCommands: 'use/project-page/#commands',
  projectTests: 'use/project-page/#tests-and-git',
  answeringForYou: 'automation/answering-for-you/#switching-it-on',
  discussionsEnd: 'agents/discussions/#when-it-ends',
  secrets: 'security/model/#secrets',
  providerModels: 'models/providers/#the-models-of-a-provider',
  cliRuns: 'models/setup-cli/#how-it-runs',
  cliSignIn: 'models/setup-cli/#sign-in-for-claude-code-and-codex',
  copilot: 'models/setup-cli/#github-copilot-cli',
  limits: 'models/limits/',
  tiers: 'models/tiers/#the-tier-lists',
  roleModel: 'models/tiers/#a-roles-model',
  editingRole: 'agents/roles/#editing-a-role',
  rolePanel: 'agents/roles/#a-roles-panel',
  builtInTools: 'tools/built-in/#the-kolonis-tools-tab',
  mcpAdding: 'tools/mcp/#adding-a-server',
  mcpTrust: 'tools/mcp/#trust',
  mcpTools: 'tools/mcp/#reading-its-tools',
  skills: 'tools/skills/#giving-a-skill-to-roles',
  memoryKinds: 'memory/#the-kinds-of-memory',
  memoryWho: 'memory/#who-writes-what',
  memorySearch: 'memory/#searching-memory',
  todoInChat: 'automation/todo/#working-through-to-do',
  todoStories: 'automation/todo/#goals-and-stories',
  todoNotebook: 'automation/todo/#the-storys-notebook',
  knowledge: 'knowledge/#the-knowledge-page',
  neverOpened: 'security/model/#places-agents-never-open',
  planMeters: 'money/usage/#plan-meters',
  prices: 'money/usage/#where-the-money-comes-from',
  checked: 'use/checked/',
  fullAutoJudge: 'use/permissions/#full-autos-judge',
} as const

export type GuidePlace = (typeof GUIDE)[keyof typeof GUIDE]
