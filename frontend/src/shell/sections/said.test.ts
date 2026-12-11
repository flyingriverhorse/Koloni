import { expect, test } from 'vitest'
import type { Budget, JudgeOut, Storage } from '../../api/types'
import {
  agentsSaid,
  askedMore,
  askedSaid,
  dataSaid,
  doneSaid,
  folderSaid,
  memorySaid,
  moneySaid,
  notifySaid,
  voiceSaid,
} from './said'

// Each section's sentence is made from the values as they stand: another value, another sentence - never a fixed claim.

const judge: JudgeOut = {
  provider_id: null,
  model_id: null,
  now: { provider_id: 'p1', provider_name: 'Local', model_id: 'quick', cli: false, measured: false },
  choices: [],
}

test('How agents work: who changes the files, the language agents write in once it is read, and the Scout (what a new chat starts with is the Project page’s, 0.1.11)', () => {
  const now = { lead_work: 'delegates', suggest_tasks: true, suggest_tier: 'fast' } as const
  expect(agentsSaid(now)).toBe(
    'The Orchestrator plans, asks and checks; sub-agents change the files. After each turn the Scout suggests follow-up tasks, from the fast tier.',
  )
  expect(agentsSaid({ ...now, lead_work: 'itself', suggest_tasks: false })).toBe(
    'The Orchestrator changes the files itself. No follow-up tasks are suggested.',
  )
  // (Answer in, The app's Agents' before 0.1.11: said once read - Auto is the language you write in)
  expect(agentsSaid({ ...now, answer_in: '' })).toBe(
    'The Orchestrator plans, asks and checks; sub-agents change the files. Agents answer in the language you write in. After each turn the Scout suggests follow-up tasks, from the fast tier.',
  )
  expect(agentsSaid({ ...now, answer_in: 'Türkçe' })).toContain(' Agents answer in Türkçe. ')
})

test('When you’re asked: the judge as it is set, who answers a card that waits, and when a sub-agent asks', () => {
  const now = {
    full_auto_judge: true,
    judge_risky: 'refuse',
    judge_words: false,
    when_away: 'lead',
    away_minutes: 5,
    spawn_approval: 'auto',
  } as const
  expect(askedSaid(now)).toBe(
    'At Full auto a small model looks at each command the list does not stop; one it finds risky is refused and its agent goes another way - after 3 refusals in a row it is told to stop trying. When a card has waited 5 minutes - at once while you’re away - the Orchestrator answers what it safely can. Opening a sub-agent asks you when it matters.',
  )
  expect(askedSaid({ ...now, judge_risky: 'ask', judge_words: true })).toMatch(
    /^At Full auto a small model .*; one it finds risky waits for you on a card\. It also lets a delete or a push run when a line you saved names it\./,
  )
  // Off: no judge - and its box for your words says nothing then, whatever it holds.
  expect(
    askedSaid({ ...now, full_auto_judge: false, judge_words: true, when_away: 'waits', spawn_approval: 'never' }),
  ).toBe(
    'At Full auto no judge looks at commands: what the list does not stop runs. Every card waits for you, while you’re away too. Sub-agents open without asking.',
  )
  // No model to ask: every such command waits for you, whatever Refuse and go on says - and so the box for your words.
  expect(askedSaid({ ...now, judge: { ...judge, now: null }, judge_words: true })).toMatch(
    /^At Full auto no model can be asked for the judge now: each command the list does not stop waits for you on a card\. When a card/,
  )
  // The Judge model beside the judge (0.1.11; The app's Agents before): whom it asks, once read - while it is on.
  expect(askedSaid({ ...now, judge })).toContain(
    'stop trying. KOLONİ’s judges ask quick, the Fast tier’s first. When a card',
  )
  expect(askedSaid({ ...now, judge: { ...judge, provider_id: 'p1', model_id: 'quick' } })).toContain(
    'KOLONİ’s judges ask quick. When a card',
  )
  expect(askedSaid({ ...now, full_auto_judge: false, judge })).not.toContain('judges ask')
  expect(askedSaid({ ...now, away_minutes: 1 })).toContain('When a card has waited 1 minute -')
  expect(askedSaid({ ...now, away_minutes: 0 })).toContain(
    'The Orchestrator answers what it safely can of a card at once.',
  )
})

test('When you’re asked › More: what of it is not its default, in words - said in the sentence too', () => {
  const usual = { disposable_deletes: false, longest_command: 0, hide_secrets: true, canary: true } as const
  expect(askedMore(usual)).toEqual([])
  // (what the judge does with a risky command is under More - Refuse and go on its default since 0.1.13, Ask me yours)
  expect(askedMore({ ...usual, judge_risky: 'refuse' })).toEqual([])
  expect(askedMore({ ...usual, full_auto_judge: true, judge_risky: 'ask' })).toEqual([
    'a command the judge finds risky waits for you on a card',
  ])
  // (the judge off: no judge looks at commands - its choice is not said, though kept)
  expect(askedMore({ ...usual, full_auto_judge: false, judge_risky: 'ask' })).toEqual([])
  // (0.1.11: where commands run and the secret variables they see are the Project page's, not under More)
  expect(
    askedMore({ ...usual, disposable_deletes: true, longest_command: 30, hide_secrets: false, canary: false }),
  ).toEqual([
    'agents delete what is disposable without asking',
    'a command may take 30 minutes at most',
    'secret files are not hidden from commands',
    'no planted test key',
  ])
  const now = {
    full_auto_judge: true,
    judge_risky: 'refuse',
    judge_words: false,
    when_away: 'waits',
    away_minutes: 5,
    spawn_approval: 'auto',
  } as const
  expect(askedSaid({ ...now, folded: ['no planted test key', 'commands see NPM_TOKEN'] })).toMatch(
    / Under More: no planted test key; commands see NPM_TOKEN\.$/,
  )
  expect(askedSaid({ ...now, folded: [] })).not.toContain('Under More')
})

test('When the work is done: what runs after a change, how far failing work goes back, and whether it is offered as a commit', () => {
  const now = { after_change: 'check', fix_rounds: null, stronger_model: true, git_commit: false } as const
  expect(doneSaid(now)).toBe(
    'After a change tests run, and a Reviewer reads a big or security-touching one; failing work goes back until it passes, then to a stronger model.',
  )
  expect(doneSaid({ ...now, after_change: 'tests', fix_rounds: 1, stronger_model: false, git_commit: true })).toBe(
    'After a change tests run; failing work goes back up to 1 time. Each sub-agent’s work is offered as a git commit.',
  )
  // (0.1.11: how a team's finished branch reaches yours is the Project page's: no longer said here)
  expect(doneSaid({ ...now, after_change: 'nothing' })).toBe('Nothing is tested or reviewed after a change.')
})

const spend = (over: Partial<Budget> = {}): Budget => ({
  budget: 50,
  currency: 'USD',
  spent: 23.4,
  at_least: false,
  unpriced_runs: 0,
  share: 0.468,
  warn: false,
  over: false,
  currencies: ['USD'],
  ...over,
})

test('Limits and money: the month’s budget - held for each currency on its own where prices are in several - and a job’s', () => {
  expect(moneySaid({ monthly_budget: null, turn_token_limit: null }, null)).toBe(
    'No monthly budget. A message’s work has no token limit.',
  )
  expect(moneySaid({ monthly_budget: 50, turn_token_limit: 2_000_000 }, spend())).toBe(
    'This month may cost at most 50 USD: at 80% you are told, at 100% a new message asks before its work starts. 23.4 USD so far. A message’s work stops past 2,000,000 tokens.',
  )
  const two = spend({ currency: 'EUR', currencies: ['EUR', 'USD'] })
  expect(moneySaid({ monthly_budget: 50, turn_token_limit: null }, two)).toBe(
    'This month may cost at most 50 in each of EUR and USD on its own: at 80% you are told, at 100% a new message asks before its work starts. 23.4 EUR so far, the nearest. A message’s work has no token limit.',
  )
  expect(moneySaid({ monthly_budget: 12.5 }, spend({ at_least: true }))).toContain('at most 12.5 USD')
  expect(moneySaid({ monthly_budget: 12.5 }, spend({ at_least: true }))).toContain('At least 23.4 USD so far.')
})

test('Memory and web, Notifications and the Project page', () => {
  const memory = { auto_notes: false, search_url: null, search_order: 'builtin' as const }
  expect(memorySaid(memory)).toBe('Nothing is noted by itself. A web search asks the built-in search, then a CLI.')
  expect(memorySaid({ ...memory, auto_notes: true, search_url: 'http://x', search_order: 'cli' })).toBe(
    'After each message’s work a fast model notes what it found. A web search asks your SearXNG first, then a CLI, then the built-in search.',
  )
  expect(notifySaid({ notify_desktop: false, day_note_at: null }, true)).toBe(
    'No desktop notification is shown. No day’s summary is sent.',
  )
  expect(notifySaid({ notify_desktop: false, day_note_at: '18:00' }, false)).toBe(
    'A desktop notification is not available on this system. The day’s summary at 18:00 is sent only with a desktop notification on.',
  )
  expect(notifySaid({ notify_desktop: true, day_note_at: '18:00' }, false)).toBe(
    'A desktop notification is not available on this system, though it is on here. The day’s summary at 18:00 is sent only with a desktop notification on.',
  )
  expect(notifySaid({ notify_desktop: true, day_note_at: '18:00' }, true)).toContain(
    'The day’s summary comes at 18:00.',
  )
  expect(notifySaid({ notify_desktop: true, day_note_at: null }, true)).toMatch(/^A desktop notification shows when/)
  const koloni = { settings_kept: false, rules_kept: false, rules: null, broken: [], asks: {} }
  expect(folderSaid(koloni)).toBe('No setting of this project is kept in this folder.')
  expect(folderSaid({ ...koloni, settings_kept: true, rules_kept: true })).toBe(
    'Some of this project’s settings are kept in .koloni/settings.json in this folder, in git. Every agent here is given the rules in .koloni/rules.md.',
  )
})

test('Voice and Your data: each clause once its value is read - none guessed while it is not', () => {
  expect(voiceSaid({ autoRead: false, mode: 'whole', language: 'en-US', voice: null }, false)).toBe(
    'Auto-read is off; it reads the whole answer as it is written. Dictation listens for en-US; reading aloud is the browser’s own voice. Kept in this browser.',
  )
  expect(voiceSaid({ autoRead: true, mode: 'summary', language: 'tr-TR', voice: 'v' }, true)).toContain(
    'Auto-read is on; it reads a short summary when the work ends. Dictation listens for tr-TR; reading aloud is Gemini’s voice.',
  )
  expect(dataSaid(null, null)).toBe('')
  expect(dataSaid({ db_mb: 1, backups_mb: 2, copies_mb: 3, logs_mb: 4, kept: [] }, 2)).toBe(
    'KOLONİ’s data takes 10 MB on this machine. 2 places no agent opens, in any project.',
  )
  // (a size not counted in time: no total)
  expect(dataSaid({ db_mb: 1, backups_mb: null, copies_mb: 3, logs_mb: 4, kept: [] } as unknown as Storage, 0)).toBe(
    '0 places no agent opens, in any project.',
  )
})
