import type { BuiltinTool } from '../api/types'

/** What an expert made on the Agents page is given (roles.py EXPERT_TILES with the reads): tiles like any role's, the user's to change. */
export const EXPERT_TOOLS = [
  'list_dir',
  'read_file',
  'search',
  'view_image',
  'ask_user',
  'message_agent',
  'post_note',
  'read_notes',
  'recall',
  'learn',
  'lookup',
]

/** The groups a role's tools are shown in, in this order. */
export const TOOL_GROUPS = ['Files', 'Commands', 'Web', 'Browser', 'Computer', 'Team', 'To-do', 'Memory'] as const

export interface RoleTool {
  name: string
  group: (typeof TOOL_GROUPS)[number]
  /** Its tile's plain name and one short line (slice 81d). */
  label: string
  line: string
  hint: string
}

/**
 * Every tool a role can be given, in the order the server keeps them.
 * shortcut: assess_task (the Scout's own job) has no tile; a role keeps it as saved, and a tile's
 * save sends it back untouched. Give it one if other roles are to assess tasks.
 */
export const ROLE_TOOLS: RoleTool[] = [
  { name: 'list_dir', group: 'Files', label: 'List folders', line: 'see what is where', hint: 'list folders' },
  { name: 'read_file', group: 'Files', label: 'Read files', line: 'open and read', hint: 'read files' },
  { name: 'search', group: 'Files', label: 'Search', line: 'find text in files', hint: 'search file contents' },
  // 28e: an image of the project, shown to its model where the model takes images.
  {
    name: 'view_image',
    group: 'Files',
    label: 'Look at images',
    line: 'pictures in the project',
    hint: 'look at an image of the project, shown to it if its model takes images',
  },
  {
    name: 'write_file',
    group: 'Files',
    label: 'Write files',
    line: 'create or replace',
    hint: 'create or replace files',
    // (0.2.1's k-yol-kartsiz: no card - a step outside the ordinary is Full auto's judge's)
  },
  {
    name: 'edit_file',
    group: 'Files',
    label: 'Edit files',
    line: 'change parts',
    hint: 'change parts of files',
    // (0.2.1's k-yol-kartsiz: no card - a step outside the ordinary is Full auto's judge's)
  },
  {
    name: 'show',
    group: 'Files',
    label: 'Show you a file',
    line: 'beside the chat',
    hint: 'put a file before you, beside the chat (every agent may, at its own work)',
  },
  // K-drawio: it writes the picture beside the diagram unasked, as the user decided.
  {
    name: 'diagram_image',
    group: 'Files',
    label: 'Diagram pictures',
    line: 'PNG or SVG of a .drawio',
    hint: 'draw a draw.io diagram of the project as a PNG or SVG picture beside it',
  },
  {
    name: 'run_command',
    group: 'Commands',
    label: 'Run commands',
    line: 'tests, builds, git',
    // (0.2.1: no card - Full auto's judge looks at a command, KOLONİ's code limits refuse a few)
    hint: 'run shell commands - Full auto’s judge looks at the risky ones, no card',
  },
  {
    name: 'web_search',
    group: 'Web',
    label: 'Search the web',
    line: 'look things up',
    hint: 'search the web',
  },
  {
    name: 'http_request',
    group: 'Web',
    label: 'Web requests',
    line: 'call an address',
    hint: 'make HTTP requests to the internet',
    // (0.2.1's k-ag-kartsiz: no card - one that sends is Full auto's judge's)
  },
  // k-web-cli (0.2.0): a GET under the same rules, read through a CLI where one can.
  {
    name: 'read_page',
    group: 'Web',
    label: 'Read pages',
    line: 'a page, for a question',
    hint: 'read a web page for a question, through a CLI you set up where one can (GitHub Copilot CLI last: a premium request a read): the address and the question go to its vendor',
  },
  // Slice 51: a headless browser of its own, on this machine's previews unasked; K-tarayici-disari: and the sites you allow.
  {
    name: 'browser_open',
    group: 'Browser',
    label: 'Open a page',
    line: 'previews, public sites',
    hint: 'open a preview on this machine, a page of the project, or a public site, in its own headless browser',
    // (0.2.1's k-ag-kartsiz: no card - an Ask-first site, and a form or a password on a site, are Full auto's judge's)
  },
  {
    name: 'browser_screenshot',
    group: 'Browser',
    label: 'Screenshots',
    line: 'see the page; you too',
    hint: 'take a picture of the page, shown to it and to you',
  },
  {
    name: 'browser_click',
    group: 'Browser',
    label: 'Click',
    line: 'buttons, links, points',
    hint: 'click an element by selector, by its words or at a point',
  },
  {
    name: 'browser_type',
    group: 'Browser',
    label: 'Type',
    line: 'into a field',
    hint: 'type text into a field of the page',
  },
  {
    name: 'browser_key',
    group: 'Browser',
    label: 'Press keys',
    line: 'Enter, Tab, arrows',
    hint: 'press a key on the page',
  },
  { name: 'browser_scroll', group: 'Browser', label: 'Scroll', line: 'up and down', hint: 'scroll the page' },
  {
    name: 'browser_read',
    group: 'Browser',
    label: 'Read the page',
    line: 'text and outline',
    hint: "read the page's text and an outline of what can be acted on",
  },
  {
    name: 'browser_console',
    group: 'Browser',
    label: 'Console',
    line: 'messages and errors',
    hint: "read the page's console messages and errors",
  },
  // 0.2.2: your own computer - where KOLONİ can use one (`toolsHere`).
  {
    name: 'computer_windows',
    group: 'Computer',
    label: 'Open windows',
    line: 'what is open',
    hint: 'list the open windows of your computer',
  },
  {
    name: 'computer_look',
    group: 'Computer',
    label: 'Look at a window',
    line: 'see it; you too',
    hint: 'take a picture of a window or the screen, shown to it and to you',
  },
  {
    name: 'computer_read',
    group: 'Computer',
    label: 'Read a window',
    line: 'buttons, fields, texts',
    hint: 'read what is in a window, each button and field by a number',
  },
  {
    name: 'computer_press',
    group: 'Computer',
    label: 'Press',
    line: 'buttons, points',
    hint: 'press a button of a window, or a point of its picture, or do several steps in one go - in a program of yours Full auto’s judge looks first',
  },
  {
    name: 'computer_type',
    group: 'Computer',
    label: 'Write',
    line: 'into a field',
    hint: 'write text into a field of a window; what goes into a terminal is held to what a command is',
  },
  {
    name: 'computer_keys',
    group: 'Computer',
    label: 'Press keys',
    line: 'Enter, ctrl+s',
    hint: 'press a key or a combination in a window',
  },
  {
    name: 'computer_scroll',
    group: 'Computer',
    label: 'Scroll',
    line: 'up and down',
    hint: 'turn the mouse wheel in a window',
  },
  {
    name: 'computer_window',
    group: 'Computer',
    label: 'Move windows',
    line: 'front, close, size',
    hint: 'work in front of your windows or behind them, minimize, maximize, move or close a window',
  },
  {
    name: 'computer_open',
    group: 'Computer',
    label: 'Open a program',
    line: 'or a file in its own',
    hint: 'open a program, or a file in its own program; held to what a command is, and needs Run commands',
  },
  {
    name: 'notify',
    group: 'Team',
    label: 'Notify you',
    line: 'where you set an address',
    hint: 'send you a notification, where you set an address',
  },
  {
    name: 'spawn_agent',
    group: 'Team',
    label: 'Open sub-agents',
    line: 'hand work on',
    hint: 'hand work to sub-agents',
  },
  { name: 'create_role', group: 'Team', label: 'New roles', line: 'define one', hint: 'define new roles' },
  {
    name: 'add_skill',
    group: 'Team',
    label: 'New skills',
    line: 'add one, judged',
    hint: 'add a skill to KOLONİ, which Full auto’s judge looks at first; its scripts are judged each run until you let them run unasked',
    // (0.2.1's k-ag-kartsiz: no card - app/agent/skills_mixin.py)
  },
  {
    name: 'ask_user',
    group: 'Team',
    label: 'Ask questions',
    // (k-soru: a sub-agent's question goes to the Orchestrator; only the Orchestrator's own is your card.)
    line: 'the Orchestrator’s to you, an agent’s to the Orchestrator',
    hint: 'ask questions - the Orchestrator’s come to you on a card, an agent’s go to the Orchestrator',
  },
  {
    name: 'message_agent',
    group: 'Team',
    label: 'Message agents',
    line: 'talk to the others',
    hint: 'talk to other agents',
  },
  {
    name: 'discuss',
    group: 'Team',
    label: 'Discussions',
    line: 'between agents',
    hint: 'open a discussion between agents',
  },
  {
    name: 'read_backlog',
    group: 'To-do',
    label: 'Read the To-do list',
    line: 'see the project’s tasks',
    hint: "read the project's To-do list",
  },
  {
    name: 'add_task',
    group: 'To-do',
    label: 'Add tasks',
    line: 'on the list at once',
    hint: 'add a task to the To-do list',
  },
  {
    name: 'change_task',
    group: 'To-do',
    label: 'Change tasks',
    line: 'at once; done with its evidence',
    hint: 'change a task of the To-do list',
  },
  // k-uzman-kutucuk: tiles like any other; offered only where the role uses a knowledge here.
  {
    name: 'learn',
    group: 'Memory',
    label: 'Learn',
    line: 'read its sources again',
    hint: 'read the sources of the knowledge it uses in full again and write its guide (an expert’s)',
  },
  {
    name: 'lookup',
    group: 'Memory',
    label: 'Look up',
    line: 'in its knowledge’s pages',
    hint: 'look a question up in the pages of the knowledge it uses',
  },
  {
    name: 'post_note',
    group: 'Team',
    label: 'Leave notes',
    line: 'on the notebook',
    hint: 'leave notes on the shared notebook',
  },
  {
    name: 'read_notes',
    group: 'Team',
    label: 'Read notes',
    line: 'the shared notebook',
    hint: 'read the shared notebook',
  },
  {
    name: 'remember',
    group: 'Memory',
    label: 'Remember',
    line: 'note what it found',
    hint: "note what it found in the project's memory",
  },
  {
    name: 'recall',
    group: 'Memory',
    label: 'Recall',
    line: 'look in memory',
    hint: "look in the project's memory and in what was said in earlier messages",
  },
]

/** The Tools page's switch for the Computer tools: the server lists it only where KOLONİ can use the computer. */
const COMPUTER = 'computer'

/** The tools switched off on the Tools page, by name; one switch turns every Computer tool off. */
export const switchedOff = (tools: BuiltinTool[]): string[] =>
  tools.filter(tool => !tool.on).flatMap(({ name }) => (name === COMPUTER ? ofComputer.map(tool => tool.name) : [name]))
const ofComputer = ROLE_TOOLS.filter(tool => tool.group === 'Computer')

/** The groups shown here: Computer's only where KOLONİ can use the computer. */
export const groupsHere = (tools: BuiltinTool[]) =>
  TOOL_GROUPS.filter(group => group !== 'Computer' || tools.some(tool => tool.name === COMPUTER))

/** New role's "It may" (0.1.0-ui): each pack ticks its tools' tiles, and is ticked while all of them are. */
export const PACKS: [string, string, string[]][] = [
  ['Read and search', 'files, folders, images', ['list_dir', 'read_file', 'search', 'view_image']],
  ['Write code', 'write and edit files', ['write_file', 'edit_file']],
  ['Run commands', 'tests, builds, git', ['run_command']],
  ['Use the web', 'search, requests, pages', ['web_search', 'http_request', 'read_page']],
]
