import { endedShort, titleOf } from './agents/agentStatus'
import { groupsHere, switchedOff } from './agents/roleTools'
import { type ReactNode, useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { createPortal } from 'react-dom'
import { api, download, keyRefused } from './api/client'
import { useLooking } from './api/looking'
import type { Board, Project } from './api/types'
import { AgentsPage } from './agents/AgentsPage'
import { type AgentAsks, AgentWindow } from './agents/AgentWindow'
import { BacklogPage, type TodoAsked } from './backlog/BacklogPage'
import { declined, isDone } from './backlog/tree'
import { OPEN_TODO } from './chat/TodoCards'
import { ConflictStrip } from './board/ConflictStrip'
import { QuestionCard } from './agents/QuestionCard'
import { CanvasView } from './canvas/CanvasView'
import { DiscussionWindow } from './discussion/DiscussionWindow'
import { ChangeActions } from './changes/ChangeActions'
import { MergeCard } from './changes/MergeCard'
import { DiffView } from './changes/DiffView'
import { AskAboutThis } from './chat/AskAboutThis'
import { ChatPanel } from './chat/ChatPanel'
import { startOf } from './chat/levels'
import { askedId } from './chat/talk'
import { Inspector } from './inspector/Inspector'
import { ConversationList } from './shell/ConversationList'
import { Tour } from './canvas/TourStrip'
import { GitStartSaid } from './shell/GitStartSaid'
import { ModelBanner } from './shell/ModelBanner'
import { KnowledgePage } from './knowledge/KnowledgePage'
import { mayBeOld } from './knowledge/fresh'
import { OWN_GUIDE } from './knowledge/kind'
import { readLearning, stopLearning } from './knowledge/learningApi'
import { pagesOf } from './knowledge/pagesApi'
import { MemoryPage } from './memory/MemoryPage'
import type { Have } from './models/AddProvider'
import { paidOf } from './models/cards'
import { modelLately, modelsKnown, modelsWeb } from './models/modelsApi'
import { leadOn } from './models/ModelPicker'
import { ModelsPage } from './models/ModelsPage'
import { answeredOf, onlySeeded, pickModel, showFirstSteps, useFirstRun } from './shell/firstRun'
import { ALL_SAMPLES, FirstSteps } from './shell/FirstSteps'
import { useOnPhone } from './shell/phone'
import { openFolderPanel } from './shell/usePanel'
import { Help } from './shell/Help'
import { OpenChats } from './shell/OpenChats'
import { kept, tabOf } from './shell/openTabs'
import { type Place, Palette } from './shell/Palette'
import { PageGuard } from './shell/PageGuard'
import { ProjectWindow, usePageAsk } from './shell/ProjectWindow'
import { Settings, settingsPlaces } from './shell/Settings'
import { foundPlaces } from './shell/settings/search'
import { Rail, type View } from './shell/Rail'
import { RunStatus } from './shell/RunStatus'
import { NotificationBell } from './shell/NotificationBell'
import { TopBar } from './shell/TopBar'
import { ScmButton, SourceControl } from './git/SourceControl'
import { endsRow } from './views/rowEnd'
import { WorkArea } from './views/WorkArea'
import { OPEN_CANVAS, askOrchestrator, leavePage, useScm } from './git/scm'
import { BranchButton, GitStatus } from './shell/GitStatus'
import { frontOf } from './shell/move'
import type { ConvState } from './state/applyEvent'
import { loadSettings, useSettings } from './state/settings'
import { scopeOf, useApp } from './state/store'
import { getStoredTheme, toggleTheme, type Theme } from './theme/theme'
import { ToolsPage } from './tools/ToolsPage'
import { UsagePage } from './usage/UsagePage'
import { TodayView } from './usage/TodayView'
import { DecidedToday } from './ready/DecidedToday'
import { readDecisions } from './ready/decisionLog'
import type { Near } from './usage/limitsText'
import { PlanUse } from './usage/PlanUse'
import { OPEN_WORK, openWork } from './ready/ready'
import { ReadyPage } from './ready/ReadyViews'
import { useReady } from './ready/useReady'

const HEALTH_POLL_MS = 15000
// (A hash has no order: which of the two is newer is not known, so all three steps are said.)
const UPDATED =
  'KOLONİ was updated: the page and the server differ. Build the page (npm run build), restart KOLONİ, then reload.'
/** Whether Source control's full page is open. It is over the canvas: any page asked for closes it - the Canvas too. */
function useGitPage(view: View, projectId: string | null): boolean {
  useEffect(() => {
    if (view !== 'canvas' || !projectId) useScm.setState({ page: null })
  }, [view, projectId])
  return useScm(s => s.page !== null)
}

/** The chat on screen: its view shown, no Settings nor Source control's full page over it (`useLooking`). */
const onScreen = (view: View, over: boolean[], id: string | undefined) =>
  view === 'canvas' && !over.includes(true) ? (id ?? null) : null
const REBUILT = "KOLONİ's page was rebuilt: reload to use it."
/** A build's own mark: the entry script its index.html names, hashed by Vite anew each build (the dev server's never changes). */
const entryOf = (page: Document) => page.querySelector('script[type="module"][src]')?.getAttribute('src') ?? null
/** Whether the server now serves another build of the page than this one; false where that cannot be told. */
async function builtAnew(): Promise<boolean> {
  const mine = entryOf(document)
  if (!mine) return false
  try {
    const served = await fetch('/', { cache: 'no-store' })
    const theirs = served.ok ? entryOf(new DOMParser().parseFromString(await served.text(), 'text/html')) : null
    return theirs !== null && theirs !== mine
  } catch {
    return false // not reached this time: asked again with the next health reading
  }
}
// The events of the project's other conversations do not come here: what waits there is read again this often.
const BOARD_POLL_MS = 5000
/** Where in a chat the question of a message stands that waits for your answer; none: undefined. */
const questionIn = (id: string) => {
  const asked = useApp.getState().everywhere?.conversations.find(c => c.conversation_id === id)?.asked
  return asked ? askedId(asked.message_id) : undefined
}
/** A chat opened, at that question where it has one. */
async function openAtQuestion(id: string) {
  await useApp.getState().openConversation(id)
  const at = questionIn(id)
  if (at) useApp.getState().showChatTab('Chat', true, at)
}
/** The clicks on a Project page button on Chats: only the last one's page opens, once its chat is open. */
let pageAsks = 0
/** The chats those clicks are opening: a later open drops an earlier one's late answer (`openConversation`). */
let pageOpens = 0
async function pageOpen(id: string) {
  pageOpens += 1
  try {
    await useApp.getState().openConversation(id)
  } finally {
    pageOpens -= 1
  }
}
// The Agents page reads what each role would run on in a new conversation, with the levels each model takes: one function, read once per change of roles.
const roleModelsNow = () => useApp.getState().roleModels(null, true)
// The Models page reads what was used in every project: an API key's spend today, a model's last 30 days.
const usageEverywhere = (since: string) => useApp.getState().usage(null, since)
// The top bar's plan use: only the last reading, never read afresh (Claude Code's would run a turn).
const lastLimits = (providerId: string) => useApp.getState().limits(providerId, false)
/** The top bar's readings, of the open chat's providers: not known while the chat the list leads to is read, nor from another's. */
const readingsOf = ({ inUse, conv, conversations }: ReturnType<typeof useApp.getState>) =>
  inUse?.of === (conv?.conversation.id ?? null) && (conv || !conversations.some(c => !c.archived_at))
    ? inUse.readings
    : null
/** ...and the roles of it that cannot run, with them. */
const cannotOf = (state: ReturnType<typeof useApp.getState>) => (readingsOf(state) ? state.inUse?.cannot : undefined)

/** Whether an agent of the open chat was given facts. */
const factsGiven = (conv: ConvState | null) => conv?.agents.some(a => (a.facts_given?.length ?? 0) > 0) ?? false
/** Each chat's turn of the folder and when it ended, as one string: another when a turn ends. */
const turnsEndedOf = (board: Board | null) =>
  board?.conversations.map(c => `${c.turn?.id}:${c.turn?.ended_at}`).join() ?? ''
/** Whether a list of the facts an agent was given is on screen: an agent's window, or an agent or a turn's memory selected. */
const givenOnScreen = (agentWindowId: string | null, selectedNodeId: string | null) =>
  Boolean(agentWindowId) || /^(agent|memory):/.test(selectedNodeId ?? '')

/** First steps' "Use … for new chats": the default changed, and done only once the reading on show is the new one's. */
const makeDefaultAndRead = async (providerId: string) => {
  await useApp.getState().makeDefaultProvider(providerId)
  await useApp.getState().loadFirstRun()
}
/** ...their folder: the open chat's, or a new chat's where it has a turn. */
const workIn = async (project: Project) => {
  await useApp.getState().setFolder(project.id)
  // (The buttons pressed went with the step.)
  document.querySelector<HTMLElement>('.first-steps')?.focus()
}
/** ...a sample in the message box, for the user to send: in another sample's place, after words of the user's own. */
const sampleInBox = (text: string) => {
  const { conv, projectId, drafts, setDraft } = useApp.getState()
  const key = conv?.conversation.id ?? `new in ${projectId ?? ''}`
  if (ALL_SAMPLES.includes(drafts[key])) setDraft(key, '')
  askOrchestrator(text)
}

/** What a provider's Check read: until a first message was answered, the first steps' reading follows it. */
const availabilityAndSteps = async (providerId: string, free?: boolean, again?: boolean) => {
  const app = useApp.getState()
  const told = await app.availability(providerId, free, again)
  if (!free && !answeredOf(app)) void app.loadFirstRun()
  return told
}

/** The rail's pages, by their pages' names and the rail's word where it is another: what Ctrl+K finds (and Work's two
 *  tabs, each its own place: `openWork`, `openTodo`). */
const PAGES: [View, string][] = [
  ['canvas', 'Canvas'],
  ['conversations', 'Chats (Conversations)'],
  ['agents', 'Agents'],
  ['models', 'Models'],
  ['tools', 'Tools'],
  ['memory', 'Memory'],
  ['knowledge', 'Memory › Sources (Knowledge)'],
  ['usage', 'Usage'],
]

export function App() {
  const refused = useSyncExternalStore(keyRefused.subscribe, keyRefused.now)
  const ready = useApp(s => s.ready)
  const loadError = useApp(s => s.loadError)
  const projects = useApp(s => s.projects)
  const projectId = useApp(s => s.projectId)
  // (The project Chats shows: followed here, so picking All projects shows at once.)
  const scope = useApp(scopeOf)
  const conversations = useApp(s => s.conversations)
  const roles = useApp(s => s.roles)
  const categories = useApp(s => s.categories)
  const skills = useApp(s => s.skills)
  const providers = useApp(s => s.providers)
  const conv = useApp(s => s.conv)
  const tabs = useApp(s => s.tabs)
  const noneOpen = useApp(s => s.noneOpen)
  const health = useApp(s => s.health)
  const appSettings = useSettings(s => s.settings)
  const barReadings = useApp(readingsOf)
  const barCannot = useApp(cannotOf)
  const connection = useApp(s => s.connection)
  const selectedNodeId = useApp(s => s.selectedNodeId)
  const agentWindowId = useApp(s => s.agentWindowId)
  const discussionWindowId = useApp(s => s.discussionWindowId)
  const select = useApp(s => s.select)
  const turnId = useApp(s => s.turnId)
  const openChange = useApp(s => s.openChange)
  const revertChange = useApp(s => s.revertChange)
  const memory = useApp(s => s.memory)
  const memoryError = useApp(s => s.memoryError)
  const knowledge = useApp(s => s.knowledge)
  const knowledgeError = useApp(s => s.knowledgeError)
  const prices = useApp(s => s.prices)
  const cataloguePrices = useApp(s => s.cataloguePrices)
  const mcpServers = useApp(s => s.mcpServers)
  const builtinTools = useApp(s => s.builtinTools)
  const board = useApp(s => s.board)
  const everywhere = useApp(s => s.everywhere)
  const boardFailed = useApp(s => s.everywhereMisses > 1)
  const budget = useApp(s => s.budget)
  // The plans' windows near their limit, from the top bar's readings: the bell says each once.
  const [near, setNear] = useState<Near[]>([])
  const backlog = useApp(s => s.backlog)
  const backlogError = useApp(s => s.backlogError)
  const drafter = useApp(s => s.drafter)
  const stories = useApp(s => s.stories)
  const chatList = useApp(s => s.conversations)
  // What waits for your word in the project shown (tek-ev §1; `scopeOf`): the rail's badge and the page.
  const waiting = useReady()
  // The chats it has read: the open one and the others that wait (what Chats says waits in them is its rows alone).
  const readyChats = useApp(s => s.readyChats)
  const [view, setView] = useState<View>('canvas')
  const [theme, setTheme] = useState<Theme>(getStoredTheme)
  const [settingsWanted, setSettingsOpen] = useState(false)
  // Where Ctrl+K went on a page - a role, a provider, a server, words to search: the page opens
  // on it. A new pick is a new count: a list page is made anew for it, as a click on a row makes
  // its form anew; the memory keeps what is being written in it.
  const [pick, setPick] = useState<{ view: View; id: string; n: number } | null>(null)
  const picked = (where: View) => (pick?.view === where ? pick : undefined)
  // A section of the settings asked for - from Ctrl+K, the tab's Project page or a link on a page (the store's,
  // so that any page can ask): apart, so that the page hidden under them is not made anew. Each new ask opens Settings
  // - or, a place of the Project page, its window over the chat (0.1.11).
  const section = useApp(s => s.settingsAsked)
  const [heard, setHeard] = useState(section)
  const pageAsk = usePageAsk(projectId)
  if (section !== heard) {
    setHeard(section)
    if (pageAsk.opensSettings(section)) setSettingsOpen(true)
  }
  // herdr's rule: the chat on screen now, looked at or not - a notice is shown only where nobody looks (looking.ts).
  const gitPage = useGitPage(view, projectId)
  useLooking(onScreen(view, [settingsWanted, gitPage], conv?.conversation.id))
  // The first steps asked for again from Help.
  const stepsAgain = useApp(s => s.stepsAgain)
  const firstRun = useApp(s => s.firstRun)
  const answered = useApp(answeredOf)
  const emptyFolder = useFirstRun(answered)
  // Where the chat puts them on a phone, over its messages.
  const [stepsIn, setStepsIn] = useState<HTMLDivElement | null>(null)
  const phone = useOnPhone()
  const [rebuilt, setRebuilt] = useState(false)
  // The provider First steps say isn't answering: the top bar leaves it to them.
  const [stepsSayProvider, setStepsSayProvider] = useState<string | null>(null)
  // The rail's ⚙ that opens them, where the focus goes back when they are closed.
  const gear = useRef<HTMLButtonElement>(null)
  // Where the canvas puts its turn list, in its own row.
  const [turnsIn, setTurnsIn] = useState<HTMLSpanElement | null>(null)
  // Where the notifications' bell stands: in the top bar, over nothing.
  const [bellIn, setBellIn] = useState<HTMLSpanElement | null>(null)
  // Another page chosen closes the project's settings.
  const show = (next: View) => {
    setView(next)
    setSettingsOpen(false)
    useScm.setState({ page: null })
    if (next !== view) setPick(null)
  }
  const go = (where: View, id: string) => {
    show(where)
    setPick(was => ({ view: where, id, n: (was?.n ?? 0) + 1 }))
  }
  // Work's two tabs (0.1.10): the rail's Work opens the one shown last; these, the one they name. To-do: its tab, in
  // view - at a task's row, where one is asked (the tab shown first: what takes the focus there is not hidden).
  const [todoAsked, setTodoAsked] = useState<TodoAsked | null>(null)
  const openTodo = (task?: string) => {
    show('ready')
    useApp.setState({ readyTab: 'todo' })
    setTodoAsked(was => ({ task, n: (was?.n ?? 0) + 1 }))
  }
  // "Open chat" on the Work page: the chat on the canvas, open.
  const openChat = async (id: string) => {
    await useApp.getState().openConversation(id)
    useApp.getState().showChatTab('Chat', true, questionIn(id))
    show('canvas')
  }
  const openWorkOf = async (id: string, at?: { runId: string; agentId?: string }) => {
    if (!at) return openChat(id)
    await useApp.getState().openTurn(id, at.runId)
    if (at.agentId) useApp.getState().openAgentWindow(at.agentId)
    else useApp.getState().showChatTab('Chat', true)
    show('canvas')
  }

  // The first steps are of the open conversation's provider, the top bar of all it would run on: asked again when it is
  // another conversation, or the same on another provider (one read already is not asked again: the poll reads it).
  const providerOpen = conv?.conversation.provider_id
  const convOpen = conv?.conversation.id
  useEffect(() => void useApp.getState().loadHealth(false), [convOpen, providerOpen])
  useEffect(() => {
    const { loadProjects, loadHealth } = useApp.getState()
    void loadProjects()
    void loadSettings().catch(() => {}) // (0.1.11: the app's How agents work and When you're asked)
    void useApp
      .getState()
      .loadRoles()
      .catch(() => {})
    void useApp
      .getState()
      .loadSkills()
      .catch(() => {})
    void useApp
      .getState()
      .loadProviders()
      .catch(() => {})
    // A turn's summary says its cost from them.
    void useApp
      .getState()
      .loadPrices()
      .catch(() => {})
    // A build of the page since this one was loaded (K-yenile-uyarisi): said once, until the page is reloaded.
    const lookForBuild = () => void builtAnew().then(anew => anew && setRebuilt(true))
    lookForBuild()
    // (Not while the tab is out of sight: asked once as it comes back.)
    const poll = () => {
      if (document.hidden) return
      void loadHealth()
      lookForBuild()
    }
    const timer = setInterval(poll, HEALTH_POLL_MS)
    document.addEventListener('visibilitychange', poll)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', poll)
    }
  }, [])

  // The memory is read when it is looked at: every time its page opens (a file may have
  // changed on disk since), and once for each folder.
  const givenFacts = factsGiven(conv)
  useEffect(() => {
    if (!projectId) return
    if (view === 'memory' || !useApp.getState().memory) void useApp.getState().loadMemory()
  }, [view, projectId])
  // So is the To-do list, whatever page is open, and again when the board read counts another number waiting there.
  const backlogWaiting = board?.backlog_waiting
  useEffect(() => {
    if (projectId) void useApp.getState().loadBacklog()
  }, [projectId, backlogWaiting])
  // The other chats' waiting cards are read while a page that draws them is shown, and only of the project shown
  // (`loadReadyChats`): at once, not at the Board's next reading.
  const cardsShown = view === 'ready' || view === 'conversations'
  useEffect(() => {
    useApp.setState({ cardsShown })
    void useApp.getState().loadReadyChats()
  }, [scope, cardsShown])
  // ...and the memory again as a turn of the folder ends - in any chat: what it put forward waits on Memory.
  const turnsEnded = turnsEndedOf(board)
  useEffect(() => {
    if (projectId && useApp.getState().memory) void useApp.getState().loadMemory()
  }, [projectId, turnsEnded])
  // Beside a fact an agent was given stands how its source is "now": so the memory is read
  // again whenever such a list comes on screen - an agent's window, or an agent or a turn's
  // memory selected on the canvas.
  const givenShown = givenOnScreen(agentWindowId, selectedNodeId)
  useEffect(() => {
    if (projectId && givenFacts && givenShown) void useApp.getState().loadMemory()
  }, [projectId, givenFacts, givenShown, agentWindowId, selectedNodeId])

  // What waits for you in every conversation of every folder (the rail's badge, the bell): read again.
  useEffect(() => {
    // (Not while the tab is out of sight: the first read after it comes back says what changed.)
    const timer = setInterval(() => document.hidden || void useApp.getState().loadBoard('background'), BOARD_POLL_MS)
    return () => clearInterval(timer)
  }, [])

  // This month's spend against the budget, all of KOLONİ's (the strip, the bell, Usage): read as often as what waits.
  useEffect(() => {
    const read = () =>
      void useApp
        .getState()
        .loadBudget()
        .catch(() => {})
    read()
    const timer = setInterval(() => document.hidden || read(), BOARD_POLL_MS)
    return () => clearInterval(timer)
  }, [])

  // K-bilgi: the project's knowledge is read when Memory opens (either part: the sources' tab says how many may be old),
  // and on Agents (a role's Knowledge tab).
  useEffect(() => {
    if (projectId && ['memory', 'knowledge', 'agents'].includes(view)) void useApp.getState().loadKnowledge()
  }, [projectId, view])

  // The roles and their categories as Agents opens, and as the user comes back to it (another window may have changed
  // them), at most every 2 s.
  useEffect(() => {
    if (view !== 'agents') return
    let last = 0
    const read = () => {
      if (document.visibilityState !== 'visible' || Date.now() - last < 2000) return
      last = Date.now()
      void useApp
        .getState()
        .rereadRoles()
        .catch(() => {})
    }
    read()
    window.addEventListener('focus', read)
    document.addEventListener('visibilitychange', read)
    return () => {
      window.removeEventListener('focus', read)
      document.removeEventListener('visibilitychange', read)
    }
  }, [view])

  useEffect(() => {
    // The conversations: what the list says of each (changes kept) may be decided since.
    // So may the board: a chat looked at a moment ago stood in the comb as "not seen" till the next reading (5 s).
    if (view === 'conversations') {
      void useApp.getState().loadConversations()
      void useApp.getState().loadBoard()
    }
    // The prices are read when the Usage page opens.
    if (view === 'usage')
      void useApp
        .getState()
        .loadPrices()
        .catch(() => {})
    // The MCP servers when the Tools page opens, and the Agents page (a role is given one there).
    if (view === 'tools' || view === 'agents')
      void useApp
        .getState()
        .loadMcpServers()
        .catch(() => {})
    // And KOLONİ's own tools switched there, which a role's tools are shown with (slice 61).
    if (view === 'tools' || view === 'agents')
      void useApp
        .getState()
        .loadBuiltinTools()
        .catch(() => {})
    // And the backlog, Work's To-do: its events read it again too.
    if (projectId && view === 'ready') void useApp.getState().loadBacklog()
  }, [view, projectId])
  // 0.1.8: a To-do card in a chat (Open it in To-do), a To-do row of Decided for you: To-do, at that task's row.
  const openTodoAt = useRef(openTodo)
  useEffect(() => {
    openTodoAt.current = openTodo
  })
  useEffect(() => {
    const open = (event: Event) => openTodoAt.current((event as CustomEvent<string>).detail)
    window.addEventListener(OPEN_TODO, open)
    return () => window.removeEventListener(OPEN_TODO, open)
  }, [])
  // `openWork`, from anywhere: Work's Agents' work, at the element asked for once it is there - or until the page is left.
  const [workAsked, setWorkAsked] = useState<string | null>(null)
  useEffect(() => {
    const open = (event: Event) => {
      setView('ready')
      useApp.setState({ readyTab: 'ready' })
      setSettingsOpen(false)
      setWorkAsked((event as CustomEvent<string>).detail)
    }
    window.addEventListener(OPEN_WORK, open)
    return () => window.removeEventListener(OPEN_WORK, open)
  }, [])
  // What Source Control opens on the canvas (Look, See changes) is seen from any page: the Canvas first.
  useEffect(() => {
    const open = () => {
      setView('canvas')
      setSettingsOpen(false)
      leavePage()
    }
    window.addEventListener(OPEN_CANVAS, open)
    return () => window.removeEventListener(OPEN_CANVAS, open)
  }, [])
  useEffect(() => {
    if (view === 'ready') return
    // (Left, the page asked for is as any when it opens again: To-do, too, not opened at the task once asked.)
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setWorkAsked(null)
    setTodoAsked(null)
  }, [view])
  // (One for the project: Decisions reads again only for another period.)
  const decisionsOf = useCallback(
    (from: string | null, unseen?: boolean) => readDecisions(projectId, from, unseen),
    [projectId],
  )
  // B-150: the browser's Back (and Forward) opens the chat that was open before (`openConversation` keeps each in its history).
  useEffect(() => {
    const back = (event: PopStateEvent) => {
      const chat = (event.state as { chat?: unknown } | null)?.chat
      // (One deleted since: what is open stays open.)
      if (typeof chat === 'string')
        void useApp
          .getState()
          .openConversation(chat)
          .catch(() => {})
    }
    window.addEventListener('popstate', back)
    return () => window.removeEventListener('popstate', back)
  }, [])

  // A browser KOLONİ was not opened in yet, or one that has the key of an old link: the page can do nothing.
  if (refused) {
    return (
      <div className="setup">
        <div className="setup-card" role="alert">
          <h1>Open KOLONİ from the link in its window</h1>
          <p className="muted">This browser was not let in yet, its site data was cleared, or a new link was made.</p>
          <p>
            The link is in the window KOLONİ runs in. If KOLONİ is open in another browser, copy it there: Settings ›
            Your data › Copy the link.
          </p>
        </div>
      </div>
    )
  }
  if (loadError) {
    return (
      <div className="setup">
        <div className="setup-card">
          <h1>KOLONİ cannot reach its server</h1>
          <p role="alert" className="alert">
            {loadError}
          </p>
          <button type="button" className="btn btn-primary" onClick={() => void useApp.getState().loadProjects()}>
            Try again
          </button>
        </div>
      </div>
    )
  }
  if (!ready) return null

  // The open chat's main folder; none for a plain chat, whose pages of a folder say so (slice 86a).
  const project = projects.find(p => p.id === projectId) ?? null
  const settingsOpen = settingsWanted
  const noFolder = (page: string) => (
    <div className="memory-page">
      <p className="muted">
        {noneOpen
          ? `No project is open - open one to use the ${page}.`
          : `This chat has no folder - give it one to use the ${page}.`}
      </p>
      <button type="button" className="btn btn-small" onClick={openFolderPanel}>
        {noneOpen ? 'Open a project' : 'Choose a folder'}
      </button>
    </div>
  )

  // What an agent waits on you for: shown with it in the inspector and in its window alike.
  const agentAsks: AgentAsks = conv
    ? {
        renderMerge: (merge, agent) => (
          <MergeCard
            key={merge.id}
            merge={merge}
            name={agent.name || agent.role_name}
            unfinished={endedShort(agent.status)}
            onDecide={(...said) => useApp.getState().decideMerge(merge.id, ...said)}
          />
        ),
        renderQuestion: question => (
          <QuestionCard
            key={question.id}
            question={question}
            onAnswer={answer => useApp.getState().answerQuestion(question.id, answer)}
          />
        ),
      }
    : {}

  /** The rail: its pages, Settings and the theme. */
  const rail = () => (
    <Rail
      view={settingsOpen ? null : view}
      onView={show}
      theme={theme}
      onToggleTheme={() => setTheme(toggleTheme())}
      waiting={waiting.count}
      memoryWaiting={(memory?.suggestions ?? []).length}
      settingsOpen={settingsOpen}
      // (⚙ opens them on their first section: a section asked for before is not asked again.)
      onSettings={() => {
        useApp.setState({ settingsAsked: null })
        setSettingsOpen(open => !open)
      }}
      gear={gear}
    />
  )

  const onCanvas = onScreen(view, [settingsOpen, gitPage], 'canvas') !== null
  /** The strip over every page: what is left of the plans; the state, Stop, the bell and Help. */
  const topBar = () => (
    <TopBar
      plans={
        <PlanUse
          providers={providers}
          onLimits={lastLimits}
          every={BOARD_POLL_MS}
          budget={budget}
          onOpen={() => show('usage')}
          // (Usage at All projects: the budget is KOLONİ's, not shown under This project.)
          onBudget={() => go('usage', 'all')}
          onNear={setNear}
        />
      }
    >
      <RunStatus
        conv={conv}
        connection={connection}
        board={everywhere}
        boardFailed={boardFailed}
        every={BOARD_POLL_MS}
        place={onCanvas || !conv ? null : `${project?.name ?? 'No folder'} · ${conv.conversation.title}`}
        onOpen={id => void openChat(id)}
        // (Every project's: with one project picked, Chats leaves out the others, and those with no folder.)
        onChats={() => {
          useApp.setState({ everyProject: true })
          show('conversations')
        }}
        projectId={projectId}
      />
      <span ref={setBellIn} className="bell-slot" />
      <Help onFirstSteps={showFirstSteps} />
    </TopBar>
  )

  /** Another API than the page was built against, or the page built anew. */
  const banner = () =>
    health && health.api_hash !== import.meta.env.VITE_API_HASH ? (
      <div role="status" className="banner">
        <span className="banner-text" title={UPDATED}>
          {UPDATED}
        </span>
      </div>
    ) : (
      // The same API, but the page built anew (a change of the page alone): a reload brings it.
      rebuilt && (
        <div className="banner">
          <span role="status" className="banner-text" title={REBUILT}>
            {REBUILT}
          </span>
          <button type="button" className="btn btn-small banner-pick" onClick={() => location.reload()}>
            Reload
          </button>
        </div>
      )
    )

  /** The open projects' tabs, over the canvas; the open one's hold its folder, git and chat. */
  const openChats = () =>
    onCanvas && (
      <OpenChats
        tabs={kept(tabs, conversations, projects)}
        conversations={conversations}
        projects={projects}
        board={everywhere}
        openTab={noneOpen ? null : tabOf(projectId)}
        chatId={conv?.conversation.id ?? null}
        title={conv?.conversation.title ?? 'New conversation'}
        onOpen={tab => void useApp.getState().openTab(tab)}
        onOpenChat={id => void openAtQuestion(id)}
        onClose={tab => void useApp.getState().closeTab(tab)}
        onOpenFolder={useApp.getState().openFolder}
        onBrowse={useApp.getState().browseFolders}
        own={{
          project,
          // (Not while the folder shown is not yet the chat's own.)
          conversation: conv && project && conv.conversation.project_id === project.id ? conv.conversation : null,
          onFolders: useApp.getState().setChatFolders,
          onDefault: useApp.getState().saveProjectSettings,
          onMove: useApp.getState().setFolder,
          onPart: useApp.getState().setChatPart,
          onNew: useApp.getState().newConversation,
          onProjectPage: project || conv ? () => useApp.getState().askSettings('project') : undefined,
          branch: project && <BranchButton projectId={project.id} />,
        }}
      />
    )
  /** The canvas's own row: its last messages at its left (drawn in the stage, beside the chat), Source Control at its right. */
  const canvasRow = () =>
    onCanvas &&
    !noneOpen && (
      <div className="canvas-row">
        <span ref={endsRow} className="canvas-row-right">
          {project && <ScmButton projectId={project.id} />}
        </span>
      </div>
    )

  /** What two chats of the folder both want, over the canvas. */
  const conflicts = () =>
    onCanvas && <ConflictStrip board={everywhere} conversationId={conv?.conversation.id ?? null} />

  /** The settings, as a page over the one shown. */
  const settingsPage = () =>
    settingsOpen && (
      <Settings
        project={project}
        picked={section ?? undefined}
        // Not known yet is not "none": the server refuses it where there is none.
        desktopAvailable={health?.desktop_available ?? true}
        spend={budget}
        onPage={show}
        onClose={() => {
          setSettingsOpen(false)
          gear.current?.focus()
        }}
      />
    )

  /** The open chat's Project page - or a plain chat's runs without asking - in a window over whatever is shown. */
  const projectWindow = () => (
    <ProjectWindow
      project={project}
      asked={pageAsk.asked}
      shown={pageAsk.shown}
      onClose={pageAsk.close}
      chat={
        conv && project && conv.conversation.project_id === project.id
          ? { id: conv.conversation.id, title: conv.conversation.title }
          : undefined
      }
      shell={health?.shell ?? null}
      shellNote={health?.shell_note ?? null}
      onSave={useApp.getState().saveProjectSettings}
    />
  )

  // The pages of the rail, each drawn as it is shown; a page of a folder, in a plain chat, says it has none.
  const agentsPage = () => (
    <AgentsPage
      key={picked('agents')?.n}
      picked={picked('agents')?.id}
      roles={roles}
      providers={providers}
      onCreate={useApp.getState().createRole}
      onDelete={useApp.getState().deleteRole}
      onReset={useApp.getState().resetRole}
      onPatch={useApp.getState().patchRole}
      onRead={useApp.getState().readRole}
      categories={categories}
      // (The store's own category methods, by their names.)
      categoryActions={useApp.getState()}
      onActivity={useApp.getState().roleActivity}
      onHistory={useApp.getState().roleHistory}
      onOpenConversation={async id => {
        // Shown only once it is open.
        await useApp.getState().openConversation(id)
        setView('canvas')
      }}
      onOpenTools={name => go('tools', mcpServers.find(server => server.name === name)?.id ?? 'servers')}
      off={switchedOff(builtinTools)}
      groups={groupsHere(builtinTools)}
      serversOff={mcpServers.filter(server => !server.enabled).map(server => server.name)}
      onModels={useApp.getState().providerModels}
      onFacts={useApp.getState().modelFacts}
      onRecord={useApp.getState().record}
      onRoleModels={roleModelsNow}
      onWindows={useApp.getState().modelWindows}
      onSayWindow={useApp.getState().sayModelWindow}
      onJobs={useApp.getState().roleJobs}
      onOpenModels={id => go('models', id)}
    />
  )
  const modelsPage = () => (
    <ModelsPage
      key={picked('models')?.n}
      picked={picked('models')?.id}
      onward={
        !answered && firstRun?.providers.some(one => one.state === 'ready')
          ? {
              next:
                health?.state === 'ready' && projects.length === 0 ? 'Now choose a folder' : 'Back to the first steps',
              go: showFirstSteps,
            }
          : undefined
      }
      providers={providers}
      onCreate={useApp.getState().createProvider}
      onSave={useApp.getState().saveProvider}
      onModel={useApp.getState().saveModel}
      onKnown={modelsKnown}
      onLately={modelLately}
      web={modelsWeb}
      onOpenJob={job => void openWorkOf(job.conversation_id, { runId: job.run_id, agentId: job.agent_id })}
      onUsagePage={() => go('usage', 'all')}
      onDelete={useApp.getState().deleteProvider}
      onTest={useApp.getState().testProvider}
      onModels={useApp.getState().providerModels}
      onMakeDefault={useApp.getState().makeDefaultProvider}
      onFill={useApp.getState().fillFromCatalogue}
      onFillNew={useApp.getState().fillNewFromCatalogue}
      onAvailability={availabilityAndSteps}
      onProviders={useApp.getState().loadProviders}
      onFacts={useApp.getState().modelFacts}
      onSuggest={useApp.getState().suggest}
      onUpdateCatalogue={useApp.getState().updateCatalogue}
      onCatalogue={useApp.getState().catalogue}
      onKeepFresh={useApp.getState().keepCatalogueFresh}
      onLocalServer={useApp.getState().localServer}
      onRunLocalServer={useApp.getState().runLocalServer}
      onFillAll={useApp.getState().fillAll}
      onSaveFillAll={useApp.getState().saveFillAll}
      onTiers={useApp.getState().tiers}
      onSaveTiers={useApp.getState().saveTiers}
      onLimits={useApp.getState().limits}
      every={BOARD_POLL_MS}
      onClaudeSetup={useApp.getState().claudeSetup}
      onUsage={usageEverywhere}
      prices={prices}
    />
  )
  const toolsPage = () => (
    <ToolsPage
      key={picked('tools')?.n}
      picked={picked('tools')?.id}
      servers={mcpServers}
      roles={roles}
      onAdd={useApp.getState().addMcpServer}
      onSave={useApp.getState().saveMcpServer}
      onDelete={useApp.getState().deleteMcpServer}
      onRead={useApp.getState().readMcpServer}
      onRoleServers={(id, mcp, seen) => useApp.getState().patchDrawnRole(id, { mcp }, seen)}
      builtin={builtinTools}
      onSwitchTool={useApp.getState().switchBuiltinTool}
      onAgents={() => show('agents')}
      skills={skills}
      skillActions={{
        onPreviewSkill: useApp.getState().previewSkill,
        onAddSkill: useApp.getState().addSkill,
        onSkillLeave: useApp.getState().setSkillLeave,
        onSkillOn: useApp.getState().setSkillOn,
        onDeleteSkill: useApp.getState().deleteSkill,
        onSkillRecord: useApp.getState().skillRecord,
      }}
    />
  )
  const readyPage = () => (
    <ReadyPage
      projectId={projectId}
      waits={waiting}
      openChat={openChat}
      onOpen={(id, at) => void openWorkOf(id, at)}
      onDecisions={decisionsOf}
      every={BOARD_POLL_MS}
      asked={workAsked}
      onAsked={() => setWorkAsked(null)}
      todo={todoHalf()}
      covered={settingsOpen}
      // (Its tab's count: the tasks not done, once the list is read - and the proposals that wait there.)
      todoOpen={project && backlog ? backlog.filter(task => !isDone(task) && !declined(task)).length : null}
    />
  )
  /** To-do, Work's second tab (0.1.10). */
  const todoHalf = () =>
    !project ? (
      <section className="todo-half" aria-labelledby="todo-head">
        <h2 id="todo-head" tabIndex={-1}>
          To-do
        </h2>
        {noFolder('To-do')}
      </section>
    ) : (
      <BacklogPage
        key={project.id}
        asked={todoAsked}
        backlog={backlog}
        error={backlogError}
        drafter={drafter}
        providers={providers}
        onAdd={useApp.getState().addTask}
        onDraft={useApp.getState().draftTasks}
        onAddTree={useApp.getState().addTree}
        onPlan={async (message, typed, pasted) => {
          // (KOLONİ's words, sent unshown: its chat at Full auto, the lowest level, as one KOLONİ opens itself - and into it)
          const id = await useApp.getState().newConversation(project.id, { permission_mode: 'full_auto' })
          // (what the user typed of it is theirs: KOLONİ's words around it are not - `Message.typed`)
          await useApp.getState().send(message, { typed, pasted }, id)
          setView('canvas')
        }}
        onChange={useApp.getState().changeTask}
        onDelete={useApp.getState().deleteTask}
        onDecide={useApp.getState().decideTask}
        onOpen={id => {
          void useApp.getState().openConversation(id)
          setView('canvas')
        }}
        stories={stories}
        chats={Object.fromEntries(chatList.map(chat => [chat.id, chat.title]))}
        onWork={async words => {
          const id = await useApp.getState().newConversation(project.id)
          // (Words To-do put there, not typed: marked so, and sent only as the user sends them.)
          useApp.getState().setDraft(id, words)
          useApp.getState().showChatTab('Chat', true)
          setView('canvas')
          requestAnimationFrame(() => document.querySelector<HTMLTextAreaElement>('.composer-input')?.focus())
        }}
        tree={{
          onStory: useApp.getState().changeStory,
          onDeleteStory: useApp.getState().deleteStory,
          onNewStory: title => useApp.getState().addStory(title),
        }}
      />
    )
  const usagePage = () => (
    <UsagePage
      key={picked('usage')?.n}
      allFirst={picked('usage')?.id === 'all'}
      project={project}
      projects={projects}
      onLoad={useApp.getState().usage}
      budget={budget}
      providers={providers}
      onLimits={useApp.getState().limits}
      every={BOARD_POLL_MS}
      prices={prices}
      cataloguePrices={cataloguePrices}
      onPrice={useApp.getState().savePrice}
      onRemovePrice={useApp.getState().removePrice}
      onModels={id => go('models', id)}
      onSettings={() => useApp.getState().askSettings('limits')}
      today={
        project && (
          // (Each folder's own day: read anew for another.)
          <TodayView
            key={project.id}
            currentId={conv?.conversation.id ?? null}
            onLoad={useApp.getState().day}
            onWords={useApp.getState().dayWords}
            onOpenTurn={async (id, runId) => {
              // Shown only once it is open; one that is gone is said under the list.
              await useApp.getState().openTurn(id, runId)
              setView('canvas')
            }}
          />
        )
      }
      decisions={projectId ? period => <DecidedToday onLoad={decisionsOf} period={period} /> : undefined}
      onOpen={id => {
        void useApp.getState().openConversation(id)
        setView('canvas')
      }}
    />
  )
  // 0.1.10: Memory's two parts are one page, the same for either view (what is typed in one stays as the other is shown).
  const memoryPage = () =>
    !project ? (
      noFolder('Memory')
    ) : (
      <MemoryPage
        key={project.id}
        sources={view === 'knowledge'}
        onPart={sources => setView(sources ? 'knowledge' : 'memory')}
        sourcesPart={knowledgePart(project)}
        old={knowledge ? knowledge.filter(item => mayBeOld(item.state)).length : null}
        onOwnGuide={
          view !== 'knowledge' || !knowledge || knowledge.some(one => one.knowledge.sources.includes(OWN_GUIDE))
            ? undefined
            : async () => {
                const body = { topic: '', sources: [OWN_GUIDE], learn_with: null }
                go('knowledge', (await useApp.getState().addKnowledge(body)).id)
              }
        }
        linked={projects.filter(one => project.memory_links?.includes(one.id)).map(one => one.name)}
        onLinked={() => useApp.getState().askSettings('memory-links')}
        searchFor={pick?.view === 'memory' ? { words: pick.id, n: pick.n } : undefined}
        memory={memory}
        error={memoryError}
        onReject={useApp.getState().rejectMemory}
        onRestore={useApp.getState().restoreMemory}
        onConfirm={useApp.getState().confirmMemory}
        onCorrect={useApp.getState().correctMemory}
        onWrite={useApp.getState().writeFact}
        onSaveRules={useApp.getState().saveRules}
        onSaveProjectNotes={async text => {
          if (projectId) await api.put(`/projects/${projectId}/project-notes`, { text })
          await useApp.getState().loadMemory()
        }}
        onSavePreferences={useApp.getState().savePreferences}
        onAddPreference={useApp.getState().addPreference}
        onReload={useApp.getState().loadMemory}
        onOlder={useApp.getState().showOlderMemory}
        onSearch={useApp.getState().searchMemory}
        onOpenChat={id => void openChat(id)}
        onExport={projectId ? () => download('GET', `/projects/${projectId}/memory/export`) : undefined}
      />
    )
  const knowledgePart = (project: Project) => (
    <KnowledgePage
      items={knowledge}
      error={knowledgeError}
      picked={picked('knowledge')}
      providers={providers}
      otherProjects={projects.filter(one => one.id !== project.id)}
      onRead={readLearning}
      onAdd={useApp.getState().addKnowledge}
      onSave={useApp.getState().saveKnowledge}
      onDelete={useApp.getState().deleteKnowledge}
      onLearn={useApp.getState().learnKnowledge}
      onStop={stopLearning}
      onTry={useApp.getState().tryKnowledge}
      onCopy={useApp.getState().copyKnowledge}
      {...pagesOf(project.id)}
      onReadFile={useApp.getState().knowledgeFile}
    />
  )
  const conversationsPage = () => (
    <ConversationList
      conversations={conversations}
      projects={projects}
      board={everywhere}
      scope={scope}
      onArchive={useApp.getState().archiveConversation}
      onDelete={useApp.getState().deleteConversations}
      currentId={conv?.conversation.id ?? null}
      onRefresh={useApp.getState().loadConversations}
      // (What waits for your word: each chat's own is said in its cell.)
      waiting={waiting.items}
      readChats={[...(conv ? [conv.conversation.id] : []), ...Object.keys(readyChats)]}
      onReady={() => openWork()}
      onOpen={id => {
        void openAtQuestion(id)
        setView('canvas')
      }}
      // (The Project page is the open chat's project's: a chat of that folder first - the last click's, not where another
      // open or click came after.)
      onProjectPage={async id => {
        const mine = ++pageAsks
        // (its chat open while an earlier click's open is on its way: opened again, so that one lands on nothing)
        if (id !== useApp.getState().conv?.conversation.id || pageOpens > 0) await pageOpen(id)
        if (mine === pageAsks && useApp.getState().conv?.conversation.id === id)
          useApp.getState().askSettings('project')
      }}
      onNew={() => {
        void useApp.getState().newConversation()
        setView('canvas')
      }}
    />
  )

  const have = (what: Have) => {
    const here = providers.find(one => one.kind === 'openai_compat' && paidOf(one) === 'this machine')
    go('models', what === 'local' && here ? `server:${here.id}` : `new:${what}`)
  }
  const modelBanner = () => (
    <ModelBanner
      readings={barReadings}
      // (While First steps say that the model is not there yet, who cannot run without it goes with that.)
      cannot={stepsSayProvider ? [] : barCannot}
      quietFor={stepsSayProvider ?? (onlySeeded(health, firstRun) ? health?.provider_id : null)}
      onModels={() => show('models')}
    />
  )
  /** First steps, over the canvas; on a phone, which shows no canvas beside the chat, in it. */
  const stepsCard = () => {
    const app = useApp.getState()
    const steps = (
      <FirstSteps
        health={health}
        told={firstRun}
        project={projects.length > 0}
        folder={project?.root_path ?? null}
        empty={emptyFolder}
        answered={answered}
        // (Nor does it lie over what they draw on the Canvas first.)
        turn={
          conv
            ? conv.runs.length > 0 || conv.canvasSeq > 0
            : conversations.some(c => !c.archived_at)
              ? undefined
              : false
        }
        again={stepsAgain}
        pinned={!!providerOpen}
        on={leadOn(
          providers,
          startOf(conv?.conversation, appSettings, providers),
          roles.find(role => role.name === 'Lead'),
        )}
        onPickModel={pickModel}
        onModels={place => go('models', place)}
        onHave={have}
        onUse={makeDefaultAndRead}
        onLook={app.loadFirstRun}
        onSignIn={app.openSignIn}
        onBrowse={app.browseFolders}
        onOpenFolder={async path => workIn(await app.openFolder(path))}
        onNewFolder={async name => workIn(await app.newFolder(name))}
        onSample={sampleInBox}
        onHidden={() => useApp.setState({ stepsAgain: false })}
        onSaysProvider={setStepsSayProvider}
      />
    )
    return phone && stepsIn ? createPortal(steps, stepsIn) : steps
  }
  /** On the canvas while no chat is open: the two ways back to one. */
  const nothingOpen = () => (
    <>
      Open a project, or go back to a chat.
      <span className="canvas-empty-ways">
        <button type="button" className="btn btn-small btn-primary" onClick={openFolderPanel}>
          Open a project
        </button>
        <button type="button" className="btn btn-small" onClick={() => show('conversations')}>
          Chats
        </button>
      </span>
    </>
  )
  const canvasPage = () => (
    <>
      {/* The canvas fills the stage; the chat lies over its left edge, open, or its bottom left corner, closed. */}
      {/* The window over the canvas pressed or used last is the one in front. */}
      <div
        className="stage"
        onPointerDownCapture={event => frontOf(event.target)}
        onFocusCapture={event => frontOf(event.target)}
      >
        {!noneOpen && (
          <>
            <ChatPanel
              onSetup={id => go('models', `setup:${id}`)}
              onModels={id => go('models', id)}
              onSource={id => go('knowledge', id)}
              stepsIn={setStepsIn}
            />
            <WorkArea>
              <span ref={setTurnsIn} />
            </WorkArea>
            {stepsCard()}
          </>
        )}
        <CanvasView
          key={conv?.conversation.id ?? 'none'}
          state={conv}
          selectedId={selectedNodeId}
          onSelect={select}
          turnId={turnId}
          onTurn={useApp.getState().showTurn}
          onRenameTopic={useApp.getState().renameTopic}
          over={agentWindowId ?? discussionWindowId}
          turnsIn={turnsIn}
          noneOpen={noneOpen && nothingOpen()}
          onOpenNode={(kind, refId) => {
            if (kind === 'agent') useApp.getState().openAgentWindow(refId)
            if (kind === 'discussion') useApp.getState().openDiscussion(refId)
            if (kind === 'memory') setView('memory')
          }}
        />
        {conv && agentWindowId && (
          <AgentWindow
            state={conv}
            memory={memory}
            providers={providers}
            agentId={agentWindowId}
            onClose={useApp.getState().closeAgentWindow}
            onOpenChange={openChange}
            {...agentAsks}
            onSelectAgent={agentId => {
              select(`agent:${agentId}`)
              useApp.getState().openAgentWindow(agentId)
            }}
          />
        )}
        {conv && discussionWindowId && (
          <DiscussionWindow
            state={conv}
            discussionId={discussionWindowId}
            onClose={useApp.getState().closeDiscussion}
            onSay={useApp.getState().sayInDiscussion}
            onEnd={useApp.getState().endDiscussion}
          />
        )}
      </div>
      <Inspector
        state={conv}
        providers={providers}
        selectedId={selectedNodeId}
        onClose={() => select(null)}
        onOpenChange={openChange}
        onSelect={select}
        onOpenAgent={agentId => useApp.getState().openAgentWindow(agentId)}
        onOpenDiscussion={id => useApp.getState().openDiscussion(id)}
        {...agentAsks}
        renderChange={change => (
          <>
            <ChangeActions key={change.id} change={change} onRevert={() => revertChange(change.id)} />
            <div className="insp-diff">
              <DiffView diff={change.diff} />
            </div>
          </>
        )}
      />
    </>
  )
  /** Each page of the rail but the canvas, by its view. */
  const pageOf: Partial<Record<View, () => ReactNode>> = {
    agents: agentsPage,
    models: modelsPage,
    tools: toolsPage,
    ready: readyPage,
    usage: usagePage,
    memory: memoryPage,
    knowledge: memoryPage,
    conversations: conversationsPage,
  }
  /** The page shown: the one of its view, else the canvas. */
  const page = () => (pageOf[view] ?? canvasPage)()

  /** The notifications, on their bell in the top bar. */
  const bell = () => (
    <NotificationBell
      board={everywhere}
      bellIn={bellIn}
      budget={budget}
      near={near}
      // (the budget's note and a plan's: KOLONİ's both, read at All projects)
      onUsage={() => go('usage', 'all')}
      shownId={onScreen(view, [settingsOpen, gitPage], conv?.conversation.id)}
      onOpen={id => {
        void openAtQuestion(id)
        show('canvas')
      }}
    />
  )

  /** Ctrl+K: the pages, Settings, the chats, roles, models, tool servers and settings, and the first steps again. */
  const palette = () => {
    const places: Place[] = [
      ...PAGES.map(([page, name]) => ({ kind: 'Page', name, go: () => show(page) })),
      { kind: 'Page', name: 'Work › Agents’ work', go: () => openWork() },
      { kind: 'Page', name: 'Work › To-do', go: () => openTodo() },
      {
        kind: 'Page',
        name: 'Settings',
        // (At its first section, as ⚙ opens it - How agents work: over the Project page too, and never a
        // place asked before.)
        go: () => useApp.getState().askSettings('agents'),
      },
      ...conversations.map(c => ({
        kind: 'Conversation',
        name: c.title,
        go: () => {
          void useApp.getState().openConversation(c.id)
          show('canvas')
        },
      })),
      ...roles.map(role => ({ kind: 'Role', name: titleOf(role.name), go: () => go('agents', role.id) })),
      ...providers.map(provider => ({ kind: 'Model', name: provider.name, go: () => go('models', provider.id) })),
      ...mcpServers.map(server => ({ kind: 'Tool server', name: server.name, go: () => go('tools', server.id) })),
      ...settingsPlaces(!!project).map(({ place, name, also }) => ({
        kind: 'Setting',
        name,
        also,
        go: () => useApp.getState().askSettings(place),
      })),
      { kind: 'Help', name: 'Show the first steps', go: showFirstSteps },
    ]
    return (
      <Palette
        places={places}
        onFind={words =>
          foundPlaces(words, { desktop: health?.desktop_available ?? true, spend: budget }, !!project, show)
        }
        onOpen={() =>
          void useApp
            .getState()
            .loadMcpServers()
            .catch(() => {})
        }
        onSearch={words => go('memory', words)}
      />
    )
  }

  return (
    <div className="app">
      {/* Under the project's settings no page of the rail is the one shown. */}
      {rail()}
      {/* Focusable only from code: it takes the focus back from something that went (a dismissed notice). */}
      <div className="main" tabIndex={-1}>
        {topBar()}
        {project && <GitStatus projectId={project.id} />}
        {modelBanner()}
        {/* The page was built from other code than its server runs: what it reads may not be there. A server
            from before slice 65 does not say, and is other code too. */}
        {banner()}
        <GitStartSaid />
        <Tour onCanvas={onCanvas} />
        {openChats()}
        {conflicts()}
        {canvasRow()}
        {settingsPage()}
        {/* Hidden, not gone, under the settings: a message being typed and an open window stay. */}
        <div className="workspace" hidden={settingsOpen}>
          {/* (Memory's two parts are one page: what is typed in one stays as the other is shown.) */}
          <PageGuard key={view === 'knowledge' ? 'memory' : view}>{page()}</PageGuard>
          {/* Source control, opened from the canvas's row: beside the canvas, or its full page over it. */}
          {project && <SourceControl projectId={project.id} hidden={view !== 'canvas'} />}
        </div>
      </div>
      {bell()}
      {projectWindow()}
      <AskAboutThis />
      {palette()}
    </div>
  )
}
