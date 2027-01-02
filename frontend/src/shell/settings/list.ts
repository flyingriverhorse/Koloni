import type { JudgeOut } from '../../api/types'
import { ELEVATED_SAID, LEVELS } from '../../chat/levels'
import { nowOf as modelNow } from '../../models/ModelPicker'
import { several } from '../../usage/budgetText'
import { MicChoice } from '../../voice/MicChoice'
import { MicTry } from '../../voice/MicTry'
import { chooseWriter, DEFAULTS, loadModels, PAUSES, readSampleSoon, VOICES } from '../../voice/voice'
import { VoiceListen } from '../../voice/VoiceControls'
import { WriterCard } from '../../voice/WrittenBy'
import { GUIDE } from '../guide'
import { LANGUAGES } from '../ProjectSettings'
import { OWN_USUAL } from '../sections/usual'
import { saveSettings, loadSettings } from '../../state/settings'
import { gone, goneName, keyOf, newChatModels, split } from './newChat'
import { askOwn, type Now, putOwn } from './now'
import { ofApp, ofOwn, ofVoice, type Setting, type Values } from './setting'

const FULL_ACCESS =
  'No judge, no card, no push question: agents do what your account can. KOLONİ’s own data is still kept from them.'

/** Full auto as the judge stands now. */
const FULL_AUTO = {
  looks:
    'Changes and commands run. A command the judge finds risky is not run; ask again in your own words to have it run.',
  off: 'Changes and commands run. The judge is off, so nothing looks for a risky command first.',
  none: 'Changes and commands run. The judge has no model to ask, so a risky command runs on its agent’s own reading.',
}

/** Whether a command is looked at before it runs: `none` where the judge has no model it can ask. */
export const judging = (values: Values, { own }: Now): keyof typeof FULL_AUTO =>
  !values.full_auto_judge ? 'off' : own['/judge']?.now === null ? 'none' : 'looks'

const MODE_WHY =
  'The level every chat you start from now on begins at. A chat made before keeps its own level, Before the work starts and model: they are under its message box, and changing them there changes only that chat. A Native provider’s own level (Models page) goes first for a chat on its model. A chat KOLONİ opens itself - Plan it in a chat, a request from anywhere but this page - starts at Full auto. A chat that was at Auto-edit files, gone in 0.2.1, is at Full auto now. At Full access only KOLONİ’s own data and records are kept from agents, and that only by reading what they run.'

const PLANS: Record<string, string> = {
  off: 'The work starts with your message.',
  plan: 'Each new message gets a plan to approve before anything changes.',
  spec: 'All but a small, obvious job is talked over first: the agent asks what is open, then shows you a design to approve.',
}

const ANSWER_WHY =
  'The language the agents write in, in every project and chat, the ones made before too. Empty, or Auto: the language you write in. Whether the Orchestrator changes files is not a setting here but its Tools tiles, as for any role (Agents page): as it comes it does small jobs itself and hands the rest on; untick its write tiles to have it hand every change on (with Run commands still on, a command of its own can change files).'

const ADVISOR_WHY =
  "A model the Orchestrator may ask for advice. It sees the Orchestrator's summary and its recent steps, masked."

/** The setting's words (the user's, 28 Nov). */
const FROM_WORDS_WHY =
  'When you say in a chat how you want work done from now on, the Orchestrator can keep it: for every project in Your preferences, or for this project alone. Add them, tell me: your own sentence is added at once in your own words - never the model’s wording - and the chat says so, with Undo; it does not count where KOLONİ decides until you Keep it as yours. Ask me first: a card in the chat shows your words and the line, for This project, Every project or Not now.'

const JUDGE_WHY =
  'A small model looks at each command that is no read or ordinary work, told what KOLONİ found. One request of your Judge model for each such command, on your plan or your bill. Not the own tools of a CLI run Native: its own check decides on those. At Full auto no command waits on a card. Whether you are there or not, a command that is no read nor ordinary work (tests, compilers and checkers, local git, your own test command unless it runs a program an agent wrote) is sent to the model first, with your words and what KOLONİ found on its own look - a path outside the project, a file named like a secret, a line it cannot read, a file that steers later answers. One it finds risky does not run: its agent is told a general reason and goes on, the command’s row shows the judge’s sentence, and the answer says what was not done - ask again in your own words to have it run. After 3 refusals in a row or 20 in an answer the agent is told to stop trying. Where the judge cannot look - no model, no answer in time or none it can read, every model refused for want of room - the command runs on its agent’s own reading, and its row says so. A few things never run whatever is said: a change of .koloni, a stop of KOLONİ itself, what reaches the internet while web access is off. Off: commands run with no judge, as in a session with its checker off.'

const JUDGE_MODEL_WHY =
  'For every project: the model Full auto’s judge asks whether a command looks risky - and, for a push at Full auto, whether your words ask for it. It is sent your words and the command, with the secrets KOLONİ knows masked, and answers with no tools - one request for each such command, on your plan or your bill; Usage shows it under that model.'

const AWAY_WHY =
  'When the Orchestrator asks you something and you do not answer in time, it decides what can be undone itself, records it under Decided for you, and leaves the rest - a push, a send, a delete, spending - for you; its answer says which. Or its question waits for you as long as it takes. Its agents’ questions go to the Orchestrator, never to you as a card: only its own question is yours.'

const CANARY_WHY =
  'Each message’s commands get a made-up key, KOLONI_CANARY_KEY, that no agent is told of. A command, web request, browser or MCP call that would send it out is refused and the work stops: a page, file or tool output the agent read may have told it to. Claude Code, Codex, Copilot and agy working with their own tools get it too, but KOLONİ sees only what reaches it before a tool runs: a web search of their own that asks nothing, a step of Codex run Native in a Full auto chat, a key sent without its name, encoded or from a file is not caught. Printed in a command’s output it is hidden, and nothing stops.'

const TOKENS_WHY =
  'A job’s budget: tokens sent and written by all the agents working on one message, together - and by every answer their reports wake after it: work you leave running for the night, this is its limit. A message that goes on with it starts from zero. Checked before each model step, and for a CLI session as its messages arrive. Once over, whatever is still at work is stopped and the work ends as failed, saying so. Only what a model reports is counted: a CLI that reports no tokens is not limited by this, and one that reports only at its end can go past it. Agents at work at the same time can each take one more step before the limit is seen.'

const TREE_WHY =
  'For every project: knowledge from a repository or a folder stops before it reads more than this. A learning at work keeps what it started with.'

/** What so many levels allow: "Orchestrator → sub-agent → its own sub-agent" for 2. */
const chain = (levels: number) =>
  levels === 1
    ? 'Orchestrator → sub-agent (it opens no more)'
    : ['Orchestrator', 'sub-agent', ...Array<string>(levels - 1).fill('its own sub-agent')].join(' → ')

/** The Judge's or the Advisor's list, and its choice as one value. */
type Asked = Pick<JudgeOut, 'choices' | 'provider_id' | 'model_id'>
const listed = (from: Asked | undefined): [string, string][] =>
  (from?.choices ?? []).map(one => [
    keyOf(one.provider_id, one.model_id),
    `${one.provider_name} · ${one.model_id} (${one.tier})`,
  ])
const chosenOf = (from: Asked | undefined) =>
  from && (from.provider_id && from.model_id ? keyOf(from.provider_id, from.model_id) : '')
const isLost = (from: Asked | undefined, value: unknown) =>
  !!from && !!value && !listed(from).some(([one]) => one === value)

const ofModel = (path: '/judge' | '/advisor') => ({
  path,
  usual: '',
  usualSaid: 'the default',
  read: ({ own }: Now) => chosenOf(own[path]),
  save: (value: unknown) => {
    const [provider_id, model_id] = split(String(value))
    return putOwn(path, { provider_id, model_id })
  },
  reload: () => askOwn(path),
  lost: (value: string) => `${split(value)[1]} (cannot be asked now)`,
})

/** Whether a model is there but its provider, or its own row, is closed to agents (Models page). */
const isClosed = (value: unknown, providers: Now['providers']) => {
  const [provider_id, model_id] = split(String(value))
  const one = providers.find(p => p.id === provider_id)
  return !!one && !(one.for_agents && one.models.find(m => m.name === model_id)?.agents !== false)
}

const judgeNote = (judge: JudgeOut | undefined, value: unknown, providers: Now['providers']) =>
  [
    isLost(judge, value) &&
      (!judge?.closed_too && isClosed(value, providers)
        ? `Your choice, ${split(String(value))[1]}, is closed to agents, so the Fast tier’s first is asked. To have yours asked, turn on “Ask it even if closed to agents”.`
        : `Your choice, ${split(String(value))[1]}, cannot be asked now - its provider is gone, off or down - so the Fast tier’s first is asked.`),
    judge?.now === null &&
      'No model can be asked: each command Full auto’s judge would look at runs on its agent’s own reading, and its row says so. Give a model a tier on the Models page.',
    judge?.now?.cli && 'On a CLI each such command waits for it to start.',
  ]
    .filter(Boolean)
    .join(' ')

const AGENTS: Setting[] = [
  {
    ...ofApp('new_chat_mode'),
    key: 'new_chat_mode',
    section: 'agents',
    group: 'A new chat starts with',
    name: 'Permission level',
    says: (value, values, now) =>
      `${value === 'full_access' ? FULL_ACCESS : FULL_AUTO[judging(values, now)]}${
        now.settings?.elevated ? ` Full access: ${ELEVATED_SAID}.` : ''
      }`,
    more: MODE_WHY,
    doc: GUIDE.newChat,
    control: 'pick',
    options: () => [
      ['full_auto', LEVELS.full_auto.name],
      ['full_access', LEVELS.full_access.name],
    ],
    find: 'commands run without asking ask stop permission approve allow full auto access',
  },
  {
    ...ofApp('new_chat_plan_first'),
    key: 'new_chat_plan_first',
    section: 'agents',
    group: 'A new chat starts with',
    name: 'Before the work starts',
    find: 'plan design approve first',
    says: value => PLANS[String(value)],
    control: 'pick',
    options: () => [
      ['off', 'Nothing'],
      ['plan', 'Plan first'],
      ['spec', 'Spec and plan'],
    ],
  },
  {
    key: 'new_chat_model',
    section: 'agents',
    group: 'A new chat starts with',
    name: 'Model',
    find: 'default which llm',
    says: () => 'Who you talk to in a new chat.',
    note: (value, { providers }) =>
      gone(providers, String(value)) &&
      `Your choice, ${goneName(providers, String(value))}, cannot be used now - its provider is gone or switched off, the model is switched off, or the provider does not run with it - so a new chat starts on the Models page’s first.`,
    more: 'Only chats you start from now on. A chat’s own model is under its message box. Which models there are, and their order, is the Models page.',
    doc: GUIDE.newChat,
    control: 'choose',
    options: ({ providers }) => [
      ['', `The Models page’s first (now ${modelNow(providers, null, null).rest})`],
      ...newChatModels(providers),
    ],
    lost: (value, { providers }) =>
      `${goneName(providers, value)}${gone(providers, value) ? ' (cannot be used now)' : ''}`,
    usual: '',
    usualSaid: 'the default',
    read: ({ settings }) =>
      settings
        ? settings.new_chat_provider_id
          ? keyOf(settings.new_chat_provider_id, settings.new_chat_model_id)
          : ''
        : undefined,
    save: value => {
      const [new_chat_provider_id, new_chat_model_id] = split(String(value))
      return saveSettings({ new_chat_provider_id, new_chat_model_id })
    },
    reload: loadSettings,
  },
  {
    path: '/answer-in',
    key: 'answer_in',
    section: 'agents',
    group: 'Every chat, the ones made before too',
    name: 'Answer in',
    says: () => 'The language agents write in. KOLONİ’s own screens stay in English.',
    more: ANSWER_WHY,
    doc: GUIDE.settingsAgents,
    find: 'auto language write files tools translate reply english turkish',
    control: 'text',
    hint: 'The language you write in',
    list: LANGUAGES,
    tidy: text => {
      const sent = /^auto$/i.test(text) ? '' : text.replace(/ +/g, ' ')
      return sent === '' || (sent.length <= 40 && /^\p{L}+(?:[ -]\p{L}+)*$/u.test(sent)) ? sent : undefined
    },
    rule: 'A language’s name: at most 40 letters, spaces and hyphens.',
    usual: '',
    usualSaid: 'the language you write in',
    read: ({ own }) => own['/answer-in'] && (own['/answer-in'].answer_in ?? ''),
    save: value => putOwn('/answer-in', { answer_in: value || null }),
    reload: () => askOwn('/answer-in'),
  },
  {
    ...ofOwn('/keep-awake', 'keep_awake', OWN_USUAL.keep_awake),
    key: 'keep_awake',
    section: 'agents',
    group: 'Every chat, the ones made before too',
    name: 'Keep this computer awake while agents work',
    says: () =>
      'It does not fall asleep by itself meanwhile, nor while work waits for a plan to be back. The screen may go dark. It cannot help when you close the lid, put the computer to sleep, or the battery runs out.',
    more: 'While an answer or an agent is at work. Work that only waits for your answer does not keep it awake. Your power settings are not changed, and nothing is held once the work ends, you turn this off or KOLONİ closes. On battery, some laptops fall asleep all the same.',
    doc: GUIDE.settingsAgents,
    off: (_values, { own }) => own['/keep-awake']?.can === false && 'This system does not let KOLONİ do this.',
    control: 'switch',
    find: 'sleep asleep suspend standby power night overnight screen laptop',
  },
  {
    ...ofOwn('/compaction', 'compact_at', OWN_USUAL.compact_at),
    key: 'compact_at',
    section: 'agents',
    name: 'Summarise a long context at',
    says: () => 'Once an agent’s context is this full, its older part is summarised before the next step.',
    more: 'For every project: once an agent’s context passes this much of its model’s window, the older part is summarised before its next step.',
    doc: GUIDE.settingsAgentsMore,
    control: 'number',
    numbers: { low: 50, high: 95, step: 5, unit: '%' },
    find: 'compaction compact summary window full',
  },
  {
    ...ofModel('/advisor'),
    key: 'advisor',
    section: 'agents',
    name: 'Advisor model',
    find: 'second opinion advice',
    says: () => 'The Orchestrator may ask it for advice. It sees a summary and the recent steps, with secrets masked.',
    note: (value, { own }) =>
      isLost(own['/advisor'], value) &&
      `Your choice, ${split(String(value))[1]}, cannot be asked now, so another provider’s model is asked.`,
    more: ADVISOR_WHY,
    doc: GUIDE.settingsAgentsMore,
    control: 'choose',
    options: ({ own }) => [['', 'Another provider’s than the Orchestrator’s'], ...listed(own['/advisor'])],
  },
  {
    ...ofOwn('/advisor/asks', 'asks_most', OWN_USUAL.asks_most),
    key: 'asks_most',
    section: 'agents',
    name: 'Advisor asks in one answer',
    find: 'advice limit',
    says: () => 'Only for an advisor paid per token. One on your plan has no limit.',
    more: 'For every project: how many times in one answer the Orchestrator may ask an advisor whose provider is paid per request - an API key; not Claude Code, Codex, Copilot or agy, not a model on this machine, not a key you marked as a plan. An advisor on a subscription is never counted. Empty: no limit.',
    doc: GUIDE.settingsAgentsMore,
    control: 'number',
    numbers: { low: 1, high: 100, empty: 'No limit' },
  },
  {
    ...ofOwn('/preferences/from-words', 'mode', OWN_USUAL.from_words),
    key: 'from_words',
    section: 'agents',
    name: 'New preferences from your words',
    find: 'remember wish rule learn',
    says: value =>
      `Say in a chat how you want work done from now on: ${value === 'add' ? 'it is kept, and you are told.' : 'you are asked before it is kept.'}`,
    more: FROM_WORDS_WHY,
    doc: GUIDE.settingsAgentsMore,
    control: 'pick',
    options: () => [
      ['add', 'Add them, tell me'],
      ['ask', 'Ask me first'],
    ],
  },
]

const ASKING: Setting[] = [
  {
    ...ofApp('full_auto_judge'),
    key: 'full_auto_judge',
    section: 'asking',
    group: 'Commands, at Full auto',
    name: 'A judge looks at commands',
    says: value =>
      value
        ? 'A small model looks at each command that is not a read or ordinary work. A risky one is refused, with the reason. Each look is one request on your plan or your bill.'
        : 'No judge looks at commands: they run.',
    more: JUDGE_WHY,
    doc: GUIDE.fullAutoJudge,
    control: 'switch',
    find: 'full auto’s judge check checks risky dangerous safety',
  },
  {
    ...ofModel('/judge'),
    key: 'judge',
    section: 'asking',
    group: 'Commands, at Full auto',
    name: 'Judge model',
    find: 'checks commands',
    says: () => 'It also reads whether your words ask for a push.',
    note: (value, { own, providers }) => judgeNote(own['/judge'], value, providers),
    more: JUDGE_MODEL_WHY,
    doc: GUIDE.fullAutoJudge,
    control: 'choose',
    options: ({ own }) => [
      ['', `The Fast tier’s first (now ${own['/judge']?.first?.model_id ?? 'none'})`],
      ...listed(own['/judge']),
    ],
  },
  {
    ...ofOwn('/judge', 'closed_too', false),
    key: 'judge_closed_too',
    section: 'asking',
    group: 'Commands, at Full auto',
    name: 'Ask it even if closed to agents',
    find: 'judge model provider',
    says: value =>
      value
        ? 'The Judge model you choose is asked, and listed above, also where it is closed to agents. Agents still may not use it.'
        : 'A Judge model that is closed to agents is passed over, and another small model is asked.',
    doc: GUIDE.fullAutoJudge,
    control: 'switch',
  },
  {
    ...ofApp('when_away'),
    key: 'when_away',
    section: 'asking',
    group: 'Questions',
    name: 'When you do not answer',
    says: value =>
      value === 'lead'
        ? 'The Orchestrator decides what can be undone and records it. A push, a send or a delete waits for you.'
        : 'Its question waits for you, however long.',
    more: AWAY_WHY,
    doc: GUIDE.answeringForYou,
    control: 'pick',
    options: () => [
      ['lead', 'The Orchestrator decides'],
      ['waits', 'It waits'],
    ],
    find: 'when you’re away',
  },
  {
    ...ofApp('away_minutes'),
    key: 'away_minutes',
    section: 'asking',
    group: 'Questions',
    name: 'It goes on after',
    says: () => '0 is at once.',
    off: values => values.when_away === 'waits' && 'Its question waits, so no time is counted.',
    control: 'number',
    numbers: { low: 0, high: 1440, step: 5, unit: 'min' },
    find: 'when you’re away',
  },
  {
    ...ofApp('notify_desktop'),
    key: 'notify_desktop',
    section: 'asking',
    group: 'Questions',
    name: 'Show a desktop notification',
    says: (_value, _values, _now, { desktop }) =>
      desktop
        ? 'On this computer, when an agent notifies you or something waits for you, in every chat.'
        : 'A desktop notification is not available on this system.',
    more: 'It is shown as “KOLONİ”, with the project’s name where the chat has a folder. Off, agents have no notify tool.',
    // (One that is already on can still be turned off.)
    off: ({ notify_desktop }, _now, { desktop }) => !desktop && !notify_desktop,
    control: 'switch',
    find: 'notifications notify alert bell',
  },
  {
    ...ofApp('longest_command', 'zero'),
    key: 'longest_command',
    section: 'asking',
    name: 'Longest command',
    find: 'timeout time limit slow',
    says: () => 'A command that runs longer is stopped, KOLONİ’s own test runs too.',
    more: 'No limit by default. Set one to stop any command - an agent’s or KOLONİ’s own test run - that runs longer. An agent may still give its own command a shorter one.',
    doc: GUIDE.settingsCommands,
    control: 'number',
    numbers: { low: 1, high: 1440, unit: 'min', empty: 'No limit' },
  },
  {
    ...ofApp('canary'),
    key: 'canary',
    section: 'asking',
    name: 'Planted test key (canary)',
    find: 'commands and secrets leak',
    says: () =>
      'Commands get a made-up key no agent is told of. If something tries to send it out, it is refused and the work stops.',
    more: CANARY_WHY,
    doc: GUIDE.secrets,
    control: 'switch',
  },
]

const WHOLE = 2 ** 53 - 1

const LIMITS: Setting[] = [
  {
    ...ofApp('monthly_budget'),
    key: 'monthly_budget',
    section: 'limits',
    group: 'Money',
    name: 'Monthly budget',
    says: (_value, _values, _now, { spend }) =>
      `At 80% you are told. At 100% a new message asks before its work starts.${
        spend && several(spend)
          ? ` Your prices are in ${spend.currencies.join(' and ')}: the budget is held for each on its own.`
          : ''
      }`,
    more: 'For this calendar month’s messages, in every project and in chats with no folder. In the currency of your prices (Usage, under Prices), else USD, as models.dev’s prices are used where you set none. Work on a model with no price is not counted: Usage says how many there were.',
    doc: GUIDE.settingsLimits,
    control: 'number',
    numbers: { low: 0, high: WHOLE, empty: 'No budget', money: true },
    rule: 'An amount above zero with no thousands mark, as 1000 or 12.50, or empty for no budget.',
    find: 'money cost spend spent stop cap limit',
  },
  {
    ...ofApp('turn_token_limit'),
    key: 'turn_token_limit',
    section: 'limits',
    group: 'Money',
    name: 'Tokens one message’s work may take',
    says: () =>
      'Counted over all its agents together. Past it, the work is stopped and says so. A CLI that reports no tokens is not held to it.',
    more: TOKENS_WHY,
    doc: GUIDE.settingsLimits,
    control: 'number',
    numbers: { low: 1, high: WHOLE, unit: 'tokens', empty: 'No limit' },
    rule: 'A whole number above zero, or empty for no limit.',
    find: 'job’s budget limit stop',
  },
  {
    ...ofApp('spawn_max_parallel'),
    key: 'spawn_max_parallel',
    section: 'limits',
    group: 'The team',
    name: 'Agents at the same time',
    says: () => 'In one answer. Agents on a CLI spend your subscription together.',
    // (Above 8 it is said, not refused: the user may take the risk, 25 Oct.)
    note: value => Number(value) > 8 && 'This may strain this computer and your subscription.',
    more: 'In one answer, over all providers. Empty, only each provider’s own limit holds, set in its window.',
    doc: GUIDE.settingsLimits,
    control: 'number',
    numbers: { low: 1, high: 32, empty: 'No limit' },
    find: 'parallel once simultaneous team',
  },
  {
    ...ofApp('spawn_max_agents'),
    key: 'spawn_max_agents',
    section: 'limits',
    group: 'The team',
    name: 'Sub-agents per request',
    find: 'subagents team limit',
    says: value =>
      value === null
        ? 'The Orchestrator opens as many as the job needs.'
        : 'The most the Orchestrator opens in one answer, in all.',
    more: 'Counted over one answer, the sub-agents of sub-agents too. Empty, the Orchestrator decides how many a job needs. Each spends tokens: Tokens one message’s work may take holds them all together.',
    doc: GUIDE.settingsLimits,
    control: 'number',
    numbers: { low: 1, high: 20, empty: 'No limit' },
  },
  {
    ...ofApp('spawn_max_depth'),
    key: 'spawn_max_depth',
    section: 'limits',
    group: 'The team',
    name: 'Sub-agent levels',
    find: 'subagents deep depth',
    says: value => chain(Number(value)),
    more: 'How deep sub-agents may open their own, from 1 to 4.',
    doc: GUIDE.settingsLimits,
    control: 'number',
    numbers: { low: 1, high: 4, step: 1 },
  },
  {
    ...ofApp('max_agents', 'zero'),
    key: 'max_agents',
    section: 'limits',
    name: 'Agents at work, all chats together',
    find: 'once limit everywhere',
    says: () => 'When that many are at work, a new one waits for its turn.',
    save: value => saveSettings({ max_agents: value as number | null }),
    more: 'When that many are at work, a new agent (a conversation’s Orchestrator too) waits and starts in its turn. An agent that waits for you, for a file or for its sub-agents does not count. The Chats list shows which chats are at work.',
    doc: GUIDE.settingsLimits,
    control: 'number',
    numbers: { low: 1, high: 1000, empty: 'No limit' },
  },
  {
    ...ofApp('discussion_budget'),
    key: 'discussion_budget',
    section: 'limits',
    name: 'Tokens of one discussion',
    find: 'limit budget',
    says: () =>
      'Sent and written by its speakers together, in discussions opened from now on. A model that reports no tokens is not held to it.',
    more: 'Each step of a speech sends the speaker’s whole work so far again, so the count grows faster than the talk does. A model that reports no tokens is not limited. Its speakers count toward the message’s own tokens too: above that, the work stops first.',
    doc: GUIDE.discussionsEnd,
    control: 'number',
    numbers: { low: 1, high: WHOLE, unit: 'tokens', empty: 'No limit' },
    rule: 'A whole number above zero, or empty for no limit.',
  },
  {
    ...ofApp('candidates_most'),
    key: 'candidates_most',
    section: 'limits',
    name: 'Ways at most',
    find: 'best candidates tries alternatives',
    says: () => 'When you ask for several ways to be tried, each one is an agent run.',
    more: 'When you ask for the best way in a chat, with /best or in words, the Orchestrator decides how many to open, at most this many - each one an agent run. A number you type with the request may not ask for more.',
    doc: GUIDE.settingsLimits,
    control: 'number',
    numbers: { low: 2, high: 5, step: 1 },
  },
  {
    ...ofApp('evolve_rounds'),
    key: 'evolve_rounds',
    section: 'limits',
    name: 'Rounds at most',
    find: 'best evolve improve again',
    says: () => 'Rounds in all, the first one too.',
    more: 'After a round of /best the Orchestrator may run another where that would make the work clearly better. It asks you first, unless you said how far to go.',
    doc: GUIDE.settingsLimits,
    control: 'number',
    numbers: { low: 1, high: 6, step: 1 },
  },
  {
    ...ofOwn('/unattended', 'stuck_minutes', OWN_USUAL.stuck_minutes),
    key: 'stuck_minutes',
    section: 'limits',
    name: 'Stuck after',
    find: 'hang hangs idle progress',
    says: () => 'A background agent with no progress for this long is told, then stopped. Its work is kept.',
    more: 'For every project: an agent that works on after the Orchestrator’s answer - one it opened in the background - is told, then stopped, its work kept, once nothing of its work has moved for this long: no file of it changed, no agent it opened finished, no failing command passed. A card waiting for you, a command or a model step under way is not nothing. (An agent below an answer that is still at work is only told, at 10 minutes, and so is its opener: nothing stops it.)',
    doc: GUIDE.settingsLimits,
    control: 'number',
    numbers: { low: 5, high: 1440, step: 5, unit: 'min' },
  },
  {
    ...ofOwn('/unattended', 'turn_hours', OWN_USUAL.turn_hours),
    key: 'turn_hours',
    section: 'limits',
    name: 'A background agent runs at most',
    find: 'hours night overnight time limit',
    says: () => 'A last resort: it is stopped then however it goes. Its work is kept.',
    more: 'For every project: an agent that works on after the Orchestrator’s answer is stopped after this many hours however it goes, its work kept - a last resort, and the only clock of a CLI’s agent (it has no idle one); not while a card of it waits for you. Empty: no limit - such an agent then runs until it ends, Stop everything or your provider’s limit stops it.',
    doc: GUIDE.settingsLimits,
    control: 'number',
    numbers: { low: 1, high: 72, unit: 'hours', empty: 'No limit' },
  },
]

const MEMORY: Setting[] = [
  {
    ...ofApp('search_url', 'empty'),
    key: 'search_url',
    section: 'memory',
    group: 'Web search',
    name: 'Your own search (SearXNG)',
    find: 'web internet access',
    says: () => 'Its address. It is asked first; turn on its JSON format.',
    more: 'Your own SearXNG. An agent’s web search asks it first (turn on its JSON format). Empty: none.',
    doc: GUIDE.settingsMemoryWeb,
    control: 'text',
    hint: 'http://localhost:8888',
    tidy: text => (text === '' || (text.length <= 500 && /^https?:\/\/\S+$/i.test(text)) ? text : undefined),
    rule: 'An address that starts with http:// or https://.',
    usualSaid: 'none',
  },
  {
    ...ofApp('search_order'),
    key: 'search_order',
    section: 'memory',
    group: 'Web search',
    name: 'Otherwise search with',
    find: 'web internet access duckduckgo google',
    says: value =>
      value === 'cli'
        ? 'A search through a CLI is one model run on your plan. The built-in one is asked if it fails.'
        : 'The built-in search sends the query to DuckDuckGo. A CLI is asked if it fails: one model run on your plan.',
    more: 'The built-in search sends the query to DuckDuckGo. It is not an official service and can stop working. A CLI is your Codex or Claude Code provider (and agy, reading only, if you let it below). A search or a page read through a CLI is a model run on your plan each (a read one more where the first reader cannot open the page), on its fast model where you set one; KOLONİ’s token limits and budget do not count them.',
    doc: GUIDE.settingsMemoryWeb,
    control: 'pick',
    options: () => [
      ['cli', 'A CLI first'],
      ['builtin', 'The built-in first'],
    ],
  },
  {
    ...ofApp('search_agy'),
    key: 'search_agy',
    section: 'memory',
    group: 'Web search',
    name: 'Let agy search too',
    find: 'web internet gemini',
    says: () =>
      'While it searches, agy is not held to its search tool: it may read files on this computer or open pages unasked. Codex and Claude Code are held to it.',
    // Offered where there is an agy provider to search with, or it is already let search.
    hidden: ({ providers, settings }) => !providers.some(one => one.kind === 'agy_cli') && !settings?.search_agy,
    control: 'switch',
  },
  {
    ...ofOwn('/knowledge-limits', 'max_files', OWN_USUAL.max_files),
    key: 'max_files',
    section: 'memory',
    name: 'Knowledge reads at most, files',
    find: 'repository folder limit',
    says: () => 'Reading a repository or a folder stops there.',
    more: TREE_WHY,
    doc: GUIDE.settingsMemoryWeb,
    control: 'number',
    numbers: { low: 100, high: 1_000_000, unit: 'files' },
  },
  {
    ...ofOwn('/knowledge-limits', 'max_mb', OWN_USUAL.max_mb),
    key: 'max_mb',
    section: 'memory',
    name: 'Knowledge reads at most, size',
    find: 'repository folder limit megabytes',
    says: () => 'Reading a repository or a folder stops there.',
    more: TREE_WHY,
    doc: GUIDE.settingsMemoryWeb,
    control: 'number',
    numbers: { low: 1, high: 10_240, unit: 'MB' },
  },
]

const VOICE: Setting[] = [
  {
    ...ofVoice('mode', DEFAULTS.mode),
    key: 'mode',
    section: 'voice',
    group: 'Reading aloud',
    name: 'What is read',
    says: (value, _values, { voice }) =>
      `${
        value === 'summary'
          ? 'What the Orchestrator adds to be said, longer for a long answer; read when the work ends.'
          : 'Sentence by sentence, as it is written.'
      } Auto-read, beside the message box, is ${voice.autoRead ? 'on' : 'off'}.`,
    control: 'pick',
    options: () => [
      ['summary', 'A summary'],
      ['whole', 'The whole answer'],
    ],
    find: 'auto-read',
  },
  {
    ...ofVoice('voice', DEFAULTS.voice),
    key: 'voice',
    section: 'voice',
    group: 'Reading aloud',
    name: 'Voice',
    find: 'speaker sound read aloud',
    says: () => 'You hear it as you choose.',
    control: 'choose',
    options: () => VOICES.map((name, at) => [at, name]),
    chosen: readSampleSoon,
    Beside: VoiceListen,
  },
  {
    ...ofVoice('rate', DEFAULTS.rate),
    key: 'rate',
    section: 'voice',
    group: 'Reading aloud',
    name: 'Rate',
    find: 'speed talk speak fast faster slow slower',
    control: 'range',
    chosen: readSampleSoon,
  },
  {
    ...ofVoice('mic', DEFAULTS.mic),
    key: 'mic',
    section: 'voice',
    group: 'Talking',
    name: 'Microphone',
    find: 'mic talk dictate dictation input',
    // (The names come from the browser, a moment after the page.)
    control: 'choose',
    options: () => [['', 'The browser’s own choice']],
    lost: () => 'the one you chose',
    Control: MicChoice,
    Under: MicTry,
  },
  {
    ...ofVoice('pause', DEFAULTS.pause),
    key: 'pause',
    section: 'voice',
    group: 'Talking',
    name: 'When you pause, it waits',
    find: 'silence talk',
    says: () => 'Then what you said is sent. In the middle of a sentence it waits 4 seconds.',
    control: 'pick',
    options: () => PAUSES.map(([seconds, label]) => [seconds, label.replace(/ \((.+)\)/, ', $1')]),
  },
  {
    ...ofVoice('interrupt', DEFAULTS.interrupt),
    key: 'interrupt',
    section: 'voice',
    group: 'Talking',
    name: 'Let me interrupt while it reads',
    find: 'cut talk over',
    says: () => 'Off, only “Stop” or “Dur” cuts in. For loud speakers that the microphone hears.',
    control: 'switch',
  },
  {
    key: 'writer',
    section: 'voice',
    name: 'Written down by',
    find: 'speech dictation transcribe gpu card',
    says: () =>
      'For every browser. The graphics card is much faster. Automatic takes an NVIDIA card, or the one of a Mac with Apple silicon, once what it needs is downloaded.',
    control: 'pick',
    options: () => [
      ['auto', 'Automatic'],
      ['card', 'Graphics card'],
      ['processor', 'Processor'],
    ],
    usual: 'auto',
    // (An older KOLONİ, not started again since its update, does not say what writes; with no card there is no choice.)
    hidden: ({ voice }) => !voice.models?.writer,
    off: (_values, { voice }) => !voice.models?.parts.some(part => part.name === 'card'),
    read: ({ voice }) => voice.models?.writer?.choice,
    save: async value => {
      const why = await chooseWriter(value as 'auto' | 'card' | 'processor')
      if (why) throw new Error(why)
    },
    reload: loadModels,
    Under: WriterCard,
  },
  {
    ...ofVoice('style', DEFAULTS.style),
    key: 'style',
    section: 'voice',
    name: 'How the Orchestrator speaks',
    find: 'tone style friendly',
    says: () => 'Sent with your message when a summary is to be read.',
    control: 'area',
    hint: 'short and friendly',
    tidy: text => (text.length <= 300 ? text : undefined),
    rule: 'At most 300 letters.',
    usualSaid: 'nothing said of it',
  },
]

/** Every setting, in the order of its section. */
export const SETTINGS: Setting[] = [...AGENTS, ...ASKING, ...LIMITS, ...MEMORY, ...VOICE]
/** The one that lets everything run unasked: it asks first, wherever it is turned on. */
export const opensAll = (setting: Setting, value: unknown) => setting.key === 'new_chat_mode' && value === 'full_access'
