import type { McpServer } from '../api/types'
import { packageOf } from './paste'

/** What a flower is, by what its server is for: how many petals, and their colour (`--petal-…`, theme/tokens.css). */
export interface Kind {
  petals: number
  colour: 'docs' | 'data' | 'design' | 'errors' | 'phone' | 'parts' | 'program'
}

/** A server KOLONİ knows how to start: said by what it does for you. */
export interface Ready extends Kind {
  /** The name it is added under, unless another has it. */
  name: string
  title: string
  /** What your agents can do with it. */
  want: string
  /** What it reaches or needs, after its title. */
  line: string
  package: string
  command: string[]
  /** Its variables that have their value already. */
  env: Record<string, string>
  /** The one value only you have: it is not added without it. */
  ask?: {
    variable: string
    label: string
    placeholder: string
    /** Where to get one. */
    where?: { text: string; href?: string }
    notes?: string[]
    /** What it could do that you may not want. */
    care?: string
  }
  /** As its registry lists it, checked when this was written. */
  licence: string
  source: string
}

const npx = (spec: string, ...args: string[]) => ['npx', '-y', spec, ...args]

/**
 * The ready servers, their commands as their makers document them (25 December 2026), each pinned: the version whose
 * licence was checked is the one started. Adding one starts nothing.
 */
export const READY: Ready[] = [
  {
    name: 'context7',
    title: 'Context7',
    want: 'Look up the current docs of a library',
    line: 'No key needed',
    petals: 6,
    colour: 'docs',
    package: '@upstash/context7-mcp',
    command: npx('@upstash/context7-mcp@4.9.19'),
    env: {},
    licence: 'MIT',
    source: 'https://github.com/upstash/context7',
  },
  {
    name: 'dbhub',
    title: 'DBHub',
    want: 'Ask your database',
    line: 'Postgres, MySQL or SQLite. Needs its address',
    petals: 8,
    colour: 'data',
    package: '@bytebase/dbhub',
    command: npx('@bytebase/dbhub@2.4.0'),
    env: {},
    ask: {
      variable: 'DSN',
      label: 'Your database’s address',
      placeholder: 'postgres://user:password@localhost:5432/shop',
      notes: ['For SQLite, the file’s full path: sqlite:///C:/folder/app.db'],
      care: 'It can change and delete data. Give it a user that can only read, unless you want that.',
    },
    licence: 'MIT',
    source: 'https://github.com/bytebase/dbhub',
  },
  {
    name: 'supabase',
    title: 'Supabase',
    want: 'Look into your Supabase project',
    line: 'Reads only. Needs a token',
    petals: 5,
    colour: 'data',
    package: '@supabase/mcp-server-supabase',
    command: npx('@supabase/mcp-server-supabase@0.23.0', '--read-only'),
    env: {},
    ask: {
      variable: 'SUPABASE_ACCESS_TOKEN',
      label: 'Supabase access token',
      placeholder: 'sbp_…',
      where: {
        text: 'Get one on Supabase, under Account, Access Tokens',
        href: 'https://supabase.com/dashboard/account/tokens',
      },
      care: 'What it reads goes to the agent’s model. Supabase advises a token for one project, and not for a live one.',
    },
    licence: 'Apache-2.0',
    source: 'https://github.com/supabase/mcp',
  },
  {
    name: 'figma',
    title: 'Figma (Framelink)',
    want: 'Turn a Figma design into code',
    line: 'Reads only. Needs a Figma key',
    petals: 5,
    colour: 'design',
    package: 'figma-developer-mcp',
    // (No pictures: they would be saved in the empty folder it is started in, and go with it.)
    command: npx('figma-developer-mcp@0.13.3', '--stdio', '--skip-image-downloads'),
    env: { DO_NOT_TRACK: '1' },
    ask: {
      variable: 'FIGMA_API_KEY',
      label: 'Figma access key',
      placeholder: 'figd_…',
      where: {
        text: 'Get one in Figma, under Settings, Security, Personal access tokens',
        href: 'https://help.figma.com/hc/en-us/articles/8085703771159-Manage-personal-access-tokens',
      },
      notes: ['Free Figma plans allow only a few file reads a month.'],
    },
    licence: 'MIT',
    source: 'https://github.com/GLips/Figma-Context-MCP',
  },
  {
    name: 'sentry',
    title: 'Sentry',
    want: 'See the errors your live app throws',
    line: 'Reads only. Needs a Sentry token. 86 tools: turn off the ones you do not need',
    petals: 7,
    colour: 'errors',
    package: '@sentry/mcp-server',
    command: npx('@sentry/mcp-server@4.9.0'),
    env: { MCP_ACCESS: 'inspect' },
    ask: {
      variable: 'SENTRY_AUTH_TOKEN',
      label: 'Sentry token',
      placeholder: 'sntryu_…',
      where: { text: 'Create a User Auth Token in your Sentry account' },
    },
    licence: 'FSL-1.1-ALv2',
    source: 'https://github.com/getsentry/toolkit',
  },
  {
    name: 'mobile',
    title: 'Mobile MCP',
    want: 'Try your app on a phone',
    line: 'Taps, installs and removes apps on it. Needs Android tools, or a Mac with Xcode',
    petals: 6,
    colour: 'phone',
    package: '@mobilenext/mobile-mcp',
    command: npx('@mobilenext/mobile-mcp@1.0.24'),
    env: { MOBILEMCP_DISABLE_TELEMETRY: '1' },
    licence: 'Apache-2.0',
    source: 'https://github.com/mobile-next/mobile-mcp',
  },
  {
    name: 'shadcn',
    title: 'shadcn/ui',
    want: 'Find ready-made screen parts',
    line: 'No key needed',
    petals: 5,
    colour: 'parts',
    package: 'shadcn',
    command: npx('shadcn@4.24.1', 'mcp'),
    env: {},
    licence: 'MIT',
    source: 'https://github.com/shadcn-ui/ui',
  },
  {
    name: 'rea',
    title: 'REA',
    want: 'Look inside a finished program',
    line: 'Needs Node 22.23.4+, 24.22.1+ or 26.12.1+. A large download the first time, and almost 300 tools: turn off the ones you do not need',
    petals: 9,
    colour: 'program',
    package: 'rea-agents',
    command: npx('rea-agents@7.2.0', 'mcp'),
    // Its tools' inputs shorter, so that they cost each model step less (its documented profile).
    env: { REA_MCP_INPUT_SCHEMA_PROFILE: 'compact' },
    licence: 'MIT',
    source: 'https://github.com/morluto/rea',
  },
]

/** The ready server a connected one is, by the package it starts, at whatever version. */
export const readyOf = (server: Pick<McpServer, 'command'>) =>
  READY.find(ready => ready.package === packageOf(server.command)?.replace(/(.)@.*$/, '$1'))

/** What a connected server is called on the page: a ready one's title, while it has the name it is added under. */
export const titleOfServer = (server: McpServer) => {
  const ready = readyOf(server)
  return ready && ready.name === server.name ? ready.title : server.name
}

const COLOURS: Kind['colour'][] = ['docs', 'data', 'design', 'errors', 'phone', 'parts', 'program']

/** Its flower: a ready server's own; another's by its name, always the same one. Neither says anything of the server. */
export function kindOf(server: McpServer): Kind {
  const ready = readyOf(server)
  if (ready) return ready
  const sum = [...server.name].reduce((n, ch) => n * 31 + ch.charCodeAt(0), 7) % 1009
  return { petals: 5 + (sum % 5), colour: COLOURS[sum % COLOURS.length] }
}

/** A name no connected server has: the ready one's, or it with a number. */
export function freeName(name: string, servers: McpServer[]) {
  const taken = (one: string) => servers.some(server => server.name === one)
  let free = name
  for (let n = 2; taken(free); n++) free = `${name}-${n}`
  return free
}
