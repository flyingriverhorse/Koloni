import type { components } from './generated'

type Schemas = components['schemas']

export type Project = Schemas['ProjectOut']
/** The app's settings (0.1.11, Settings in one place): How agents work and When you're asked, every project's. */
export type AppSettings = Schemas['AppSettingsOut']
export type AppSettingsPatch = Schemas['AppSettingsPatch']
export type ProjectDeletePreview = Schemas['ProjectDeletePreviewOut']
export type Health = Schemas['HealthOut']
/** How the providers stand, for the first steps. */
export type FirstRun = Schemas['FirstStepsOut']
export type Conversation = Schemas['ConversationOut']
/** What the page picked for a new chat before it was made (0.1.11): each in place of Settings'. */
export type NewChat = Schemas['NewChatIn']
/** A conversation as the project's list has it: also whether changes of it were kept and wait for a decision. */
export type ListedConversation = Schemas['ConversationListed']
export type ConversationsDeleted = Schemas['ConversationsDeletedOut']
export type Run = Schemas['RunOut']
/** A piece of work in a conversation: the turns that go on with the same thing. */
export type Topic = Schemas['TopicOut']
export type Message = Schemas['MessageOut']
/** A file you added to a message (slice 85b); what it is was decided by the server, from its bytes. */
export type Attachment = Schemas['AttachmentOut']
/** The speech models on this computer, and what the microphone's sound came to. */
export type VoiceModels = Schemas['VoiceModelsOut']
export type VoicePart = Schemas['VoicePartOut']
export type Heard = Schemas['HeardOut']
/** What goes with a message beside its words. */
/** A drawn thing sent with a message: which, and where it stands. */
export type DrawnBox = Schemas['DrawnBox']
export type SendWith = Partial<Omit<Schemas['MessageIn'], 'content'>>
export type ToolCall = Schemas['ToolCallOut']
export type FileChange = Schemas['FileChangeOut']
export type Snapshot = Schemas['SnapshotOut']
export type PermissionMode = Conversation['permission_mode']
export type Command = Schemas['CommandOut']
/** A web search or an HTTP request the user is, or was, asked about before it went out. */
export type WebRequest = Schemas['WebRequestOut']
/** What a conversation's turns do on the web without asking: search, or GET from one host. */
export type AllowedWeb = Schemas['AllowedWebOut']
/** What runs without asking in one chat of a project, for the Project page's Runs without asking (0.1.11). */
export type ChatRules = Schemas['ChatRulesOut']
export type Role = Schemas['RoleOut']
/** A source the project learns from (Memory › Sources), and how it stands there. */
export type Knowledge = Schemas['Knowledge']
export type KnowledgeState = Schemas['KnowledgeStateOut']
/** A source as the page lists it. */
export type KnowledgeItem = Schemas['KnowledgeOut']
export type KnowledgePageOut = Schemas['KnowledgePageOut']
export type KnowledgeLearner = Schemas['KnowledgeLearner']
export type KnowledgePageText = Schemas['KnowledgePageText']
/** A knowledge as it is sent: what is left out takes the server's default. */
export type KnowledgeIn = Omit<Knowledge, 'max_pages' | 'max_code_files'> & Partial<Knowledge>
/** How strong the user says a model is, weakest first; a role can ask for one instead of a model. */
export type Tier = NonNullable<Role['tier_min']>
export const TIERS: Tier[] = ['fast', 'balanced', 'strongest']
/** How hard a model is asked to think, lowest first; null is the model's own (Default). */
export type Effort = NonNullable<Role['effort']>
export const EFFORTS: Record<Effort, string> = {
  off: 'Off',
  low: 'Low',
  medium: 'Medium',
  high: 'High',
  xhigh: 'XHigh',
  max: 'Max',
}
/** What an agent of a role would run on now, where that comes from, and which providers may be picked for it. */
export type RoleModel = Schemas['RoleModelOut']
/** A label roles are found by on the Agents page (slice 63b): a role's kind is its key. */
export type Category = Schemas['CategoryOut']
export type Colour = Category['colour']
/** What the Agents page draws from the record: each role's last agent, and who is at work. */
export type RolesActivity = Schemas['RolesActivityOut']
/** The Agents page's History: jobs by role and the latest jobs (`/roles/history`). */
export type RolesHistory = Schemas['RolesHistoryOut']
/** A role's latest agents and its last 30 days (`/roles/{id}/jobs`). */
export type RoleJobs = Schemas['RoleJobsOut']
/** How much a model reads, and the number the user said of it. */
export type ModelWindow = Schemas['ModelWindowOut']
export type Agent = Schemas['AgentOut']
/** A count of an agent's own tool calls or messages: the same failure, result or message, so many times. A fact, not a judgement. */
export type Sign = Schemas['SignOut']
/** What was measured of the agents of one role on one model: counts, and the middle one of steps, seconds and tokens. */
export type RecordRow = Schemas['RecordRow']
export type SkillRecordRow = Schemas['SkillRecordRow']
/** A program that speaks MCP, added by the user: its command, the names of its variables and its tools as last read. */
export type McpServer = Schemas['McpServerOut']
export type McpTool = Schemas['McpToolOut']
/** The agents with a call of a server open right now, and the last call of one on record. */
export type McpInUse = Schemas['McpInUseOut']
export type McpLastUse = Schemas['McpLastUseOut']
export type BuiltinTool = Schemas['BuiltinToolOut']
export type ComputerAccess = Schemas['ComputerAccessOut']
export type ComputerWay = Schemas['ComputerWay']
/** A server after its tools were read, and the names of the tools that reading found new, changed and gone. */
export type McpRead = Schemas['McpReadOut']
/** What is sent to add a server, and to change one: its command, variables to set (null: to take away), marks of its tools. */
export type NewMcpServer = Schemas['McpServerIn']
export type McpServerChange = Schemas['McpServerPatch']
/** A server's package as npm or PyPI lists it, before anything of it is downloaded (slice 92). */
export type PackageAbout = Schemas['PackageOut']
/** What code says outright, read as text and never run: never that it is safe. */
export type CodeSeen = Schemas['SeenOut']
export type PackageSeen = Schemas['PackageSeenOut']
/** One of the user's own slash commands (slice 53); `project_id` null: offered in every project. */
export type OwnCommand = Schemas['OwnCommandOut']
export type NewOwnCommand = Schemas['OwnCommandIn']
export type ChannelMessage = Schemas['ChannelMessageOut']
/** A file of the project that an agent holds until its work is done. */
export type Claim = Schemas['ClaimOut']
/** An agent's working copy on its way into the project: the files it changed, each with how it ended. */
export type Merge = Schemas['MergeOut']
export type MergeFile = Schemas['MergeFileOut']
/** Every conversation of a project and its agents at work, and where two conversations want one file. */
export type Board = Schemas['BoardOut']
/** The project's git, read only (slice 70): the top bar's status and its map. */
export type GitStatus = Schemas['GitOut']
/** A file git says is changed in the working tree (K-degisenler): the Workspace's Changes tab. */
export type GitChange = Schemas['GitChangeOut']
/** The project's repository as Source control shows it (0.1.11): the branch and each list of files. */
export type GitState = Schemas['GitStateOut']
export type GitEntry = Schemas['GitEntryOut']
export type GitDiscarded = Schemas['GitDiscardedOut']
export type GitCommitted = Schemas['GitCommitOut']
export type GitStaged = Schemas['GitStagedOut']
export type GitSynced = Schemas['GitSyncOut']
export type GitStash = Schemas['GitStashOut']
export type GitCommitRow = Schemas['GitCommitRowOut']
/** One of the last works KOLONİ has on record of a file (K-devir-4): the line over it in the Workspace. */
export type FileHistory = Schemas['FileHistoryOut']
export type Handed = Schemas['HandedOut']
/** An agent's working copy as its work goes on (slice 70): each file it changed, with its diff. */
export type WorkingCopy = Schemas['WorkingCopyOut']
/** A task of the project's backlog: what an agent proposed for it waits for your word, its assessment is an opinion. */
export type BacklogTask = Schemas['BacklogTaskOut']
export type NewBacklogTask = Schemas['BacklogTaskIn']
export type BacklogTaskChange = Schemas['BacklogTaskPatch']
/** Whether the backlog works itself, and why it last stopped by itself; and the level and model its chats start with. */
export type BacklogDrafter = Schemas['BacklogDrafter']
/** A model's tasks from the user's note, saved nowhere, and who wrote them. */
export type BacklogDraft = Schemas['BacklogDraftOut']
/** 0.1.8: a goal holds stories, a story holds tasks and bugs; a story's state comes from its tasks. */
export type Story = Schemas['StoryOut']
export type StoryNote = Schemas['StoryNoteOut']
export type TodoTree = Schemas['TodoTreeOut']
/** The draft of a rough note as it is added (a story by its id or a new one), and what was added. */
export type TodoTreeIn = Schemas['TodoTreeIn']
export type TodoTreeAdded = Schemas['TodoTreeAdded']
export type DraftStory = Schemas['DraftStory']
export type Day = Schemas['DayOut']
export type DayWords = Schemas['DayWordsOut']
/** The decision log (karar defteri): what was decided for you in a project, by whom and why, newest first. */
export type DecisionLog = Schemas['DecisionLog']
export type Decision = Schemas['Decision']
/** Text from outside that read like orders to an agent (93-A4): the rule and where, never the text. */
export type InjectionWarning = Schemas['WarningOut']
export type CiWatch = Schemas['CiWatchOut']
export type PlanWait = Schemas['PlanWaitOut']
export type GoOnModel = Schemas['GoOnModel']
export type GoOnOffer = Schemas['GoOnOut']
/** What goes on by itself once a waiting card's work is put in. */
export type StepsAfter = Schemas['StepsAfterOut']
/** What is drawn on a chat's Canvas, and one thing of it: a text, a chart, a group or an arrow. */
export type CanvasDrawn = Schemas['CanvasOut']
export type CanvasThing = Schemas['CanvasThing']
/** What a chart on it is of - a file and its columns -, and what that file held when it was last read. */
export type CanvasChart = Schemas['CanvasChart']
export type CanvasReading = Schemas['CanvasReadingOut']
/** A skill KOLONİ keeps (a SKILL.md and files beside it), and one as it is read from a folder before it is kept. */
export type Skill = Schemas['SkillOut']
export type SkillFound = Omit<Skill, 'id' | 'folder' | 'scripts_run_unasked' | 'enabled' | 'needs' | 'version'>
/** What you are shown before a skill is added: its scripts whole, what is not copied, and a sum over what is kept. */
export type SkillPreview = Schemas['SkillPreview']
/** A skill uploaded from this page: a chosen folder's files, or a .zip, each base64. */
export type SkillUpload = Schemas['SkillUpload']
/** Where a skill is taken from: a folder of this machine, a public GitHub repository, or an upload. */
export type SkillSource = { folder: string } | { github: string } | { upload: SkillUpload }
export type Question = Schemas['QuestionOut']
export type Discussion = Schemas['DiscussionOut']
export type DiscussionPost = Schemas['DiscussionPostOut']
/** A note of the notebook: one per answer. */
export type BoardPost = Schemas['BoardPostOut']
/** A file of the conversation to be seen beside the chat: one an agent wrote, or put before the user with `show`. */
export type View = Schemas['ViewOut']
export type ProjectEntry = Schemas['ProjectEntryOut']
/** The folders every project's agents may also use, and the places KOLONİ never opens, with why. */
export type Folders = Schemas['FoldersOut']
/** One folder as the folder browser lists it (slice 86a): its path, its parts, the shortcuts, and the folders in it. */
export type FolderBrowse = Schemas['FolderBrowseOut']
/** K-cevap-dili: the language every agent writes in, in every project; null: Auto. */
export type AnswerLanguage = Schemas['AnswerLanguage']
/** 0.1.9: whom KOLONİ's judges ask - the user's Judge model, else the Fast tier's first - and what may be chosen. */
export type JudgeOut = Schemas['JudgeOut']
export type AdvisorOut = Schemas['AdvisorOut']
export type Storage = Schemas['StorageOut']
export type OldBackupsOut = Schemas['OldBackupsOut']
export type BackupsDeleted = Schemas['BackupsDeletedOut']
export type DiscardedAll = Schemas['DiscardedAllOut']
export type ProjectFile = Schemas['ProjectFileOut']
export type ProjectFound = Schemas['ProjectFoundOut']
export type OthersInstructions = Schemas['OthersInstructionsOut']
export type ProjectMap = Schemas['ProjectMapOut']
export type Frame = Schemas['FrameOut']
export type Provider = Schemas['ProviderOut']
export type ProviderTest = Schemas['ProviderTestOut']
/** Whether each model of a provider can be used now, and what to run when its CLI is missing or signed out. */
export type Availability = Schemas['AvailabilityOut']
/** A team guide proposed from the catalogue, not saved; how many did not fit. */
export type CatalogueFill = Schemas['CatalogueFillOut']
/** A provider not added yet, as its form has it so far: what its catalogue is found by. */
export type CatalogueDraft = Schemas['CatalogueFillIn']
/** What is known of a model, each fact with where it came from; null where it is not. */
export type ModelFacts = Schemas['ModelFactsOut']
/** A model's last jobs, each with why it was picked, and how many there were. */
export type ModelLately = Schemas['ModelLately']
/** What the Models page tells the user's own words from: the notes a catalogue fill writes. */
export type ModelsKnown = Schemas['ModelsKnown']
/** What the web says of each model (`models.md`), and how a research of them goes. */
export type ModelsWeb = Schemas['ModelsWeb']
/** What a model may take besides text (slice 85b). */
export type ModelInput = Schemas['ModelInputOut']['kind']
export const INPUTS: ModelInput[] = ['image', 'video', 'audio', 'pdf']
/** What the catalogue offers a provider not added yet. */
export type Suggestion = Schemas['SuggestOut']
/** The catalogue read (or what "Update catalogue" kept): its date and counts. */
export type CatalogueUpdate = Schemas['CatalogueUpdateOut']
/** The model server on this machine (slice 64): its program and arguments, how it is, what it printed (masked). */
export type LocalServer = Schemas['LocalServerOut']
export type LocalServerConfig = Schemas['LocalServerIn']
/** One provider's team guide proposed from the catalogue, every provider at once; nothing is saved. */
export type FilledProvider = Schemas['FillAllProvider']
/** Every provider's proposal, and the catalogue's note for each tier. */
export type FillAll = Schemas['FillAllOut']
/** models.dev's price of a model in use, where the user wrote none. */
export type CataloguePrice = Schemas['CataloguePriceOut']
/** Each tier's models in the order they are tried (slice 81a). */
export type Tiers = Schemas['TiersOut']
export type TierOrder = Schemas['TiersIn']
export type MemoryRecord = Schemas['MemoryOut']
export type ProjectMemory = Schemas['ProjectMemoryOut']
/** What an agent's `recall` would find: records of the memory, and what was said in earlier turns. */
export type MemorySearch = Schemas['MemorySearchOut']
export type SaidInTurn = Schemas['SaidOut']
/** Stop everything: whether it holds, what runs and would be held now, and what it stopped. */
export type Hold = Schemas['HoldOut']
/** What the agents' models reported, added up three ways. A sum is null when nothing is known. */
export type Usage = Schemas['UsageOut']
export type Budget = Schemas['BudgetOut']
/** What is left of the plan a CLI is signed in to, as the CLI says - or why that is not known (`unknown`). */
export type Limits = Schemas['LimitsOut']
/** The status line command that keeps Claude Code's reading fresh from the user's own sessions, and KOLONİ's script it runs. */
export type ClaudeSessionSetup = Schemas['ClaudeSessionSetupOut']
/** What an agent's CLI wrote itself, as the backend keeps it in memory: lines, and how many earlier ones are gone. */
export type RawLines = Schemas['RawOut']
export type RawLine = Schemas['RawLine']
/** What the user says a model costs, for a million tokens sent and a million written. */
export type Price = Schemas['PriceOut']
/** A restore staged for the next start (K-disa-aktar). */
export type Restored = Schemas['RestoreOut']
/** The restore staged for the next start, and where the newest a start could not apply is kept. */
export type Staged = Schemas['StagedOut']

/** K-dal-takim D2: what else a branch card's click says - keep the branch after it, and Open pull request's `way`. */
export interface BranchSaid {
  keep_branch?: boolean
  way?: 'merge' | 'pull_request' | 'uncommitted'
}

/** What a message sent comes back with: its record, its turn, and why one sent now waits in the queue (D2). */
export type PostMessageOut = Schemas['PostMessageOut']
/** The Work page's reading of a project: who is at work, the checks watched on GitHub, and what finished. */
export type Work = Schemas['WorkOut']
export type WorkReport = Schemas['WorkReportOut']
export type WorkAgent = Work['at_work'][number]
export type WorkWatch = Work['watches'][number]
export type WorkDone = Work['finished'][number]
