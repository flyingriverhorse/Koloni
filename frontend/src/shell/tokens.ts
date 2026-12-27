import type { Agent, Run, Usage } from '../api/types'
import type { AgentLive, ConvState } from '../state/applyEvent'

/** The agents that ran in these runs. */
export const ranIn = (conv: ConvState, runs: Run[]) =>
  conv.agents.filter(a => a.started_at && runs.some(run => run.id === a.run_id))

/** Tokens of the whole turn - or of `runs`, a request's answers: every agent that started; unknown if any did not report. */
export function turnTokens(
  conv: ConvState,
  run: Run,
  runs: Run[] = [run],
): Pick<Run, 'input_tokens' | 'output_tokens'> {
  const agents = ranIn(conv, runs)
  if (agents.length === 0) return run
  const sum = (values: (number | null)[]) =>
    values.some(v => v === null) ? null : values.reduce<number>((total, v) => total + (v ?? 0), 0)
  return {
    input_tokens: sum(agents.map(a => a.input_tokens)),
    output_tokens: sum(agents.map(a => a.output_tokens)),
  }
}

/** How much of what the turn's agents sent was read again from a cache, in words; null where none of them said so. */
export function readAgain(conv: ConvState, run: Run): string | null {
  const read = ranIn(conv, [run]).reduce((sum, a) => sum + (a.cache_read_tokens ?? 0), 0)
  return read > 0
    ? `Every step sends the whole chat again: ${read.toLocaleString('en-US')} of it came from the cache.`
    : null
}

/**
 * K-r152: a turn where some agents said their tokens and some did not - "≥ 277k tokens · 3 unknown", what was said and
 * how many did not say. Null where all said, or none did: `tokens(turnTokens(…))` says those.
 */
export function partTokens(conv: ConvState, run: Run, runs: Run[] = [run]): string | null {
  const agents = ranIn(conv, runs)
  const unknown = agents.filter(a => a.input_tokens === null || a.output_tokens === null).length
  const known = agents.reduce((sum, a) => sum + (a.input_tokens ?? 0) + (a.output_tokens ?? 0), 0)
  if (unknown === 0 || agents.every(a => a.input_tokens === null && a.output_tokens === null)) return null
  return partSaid(known, unknown)
}

const partSaid = (known: number, unknown: number) =>
  `≥ ${known >= 1000 ? `${Math.round(known / 1000)}k` : known} tokens · ${unknown} unknown`

/** The tokens of what a cost is said of (`knownCost`), KOLONİ's own requests with them, in `tokensSaid`'s words. */
export function tokensSpent(rows: Usage['by_model']): string {
  const sum = (of: 'input_tokens' | 'output_tokens') =>
    rows.reduce<number | null>((all, row) => (row[of] === null ? all : (all ?? 0) + row[of]), null)
  const [sent, wrote] = [sum('input_tokens'), sum('output_tokens')]
  const unknown = rows.reduce((all, row) => all + row.unknown_agents, 0)
  const part = unknown > 0 && (sent !== null || wrote !== null)
  return tokensSaid(part ? partSaid((sent ?? 0) + (wrote ?? 0), unknown) : null, sent, wrote)
}

/** "675k", "1.2M": sent and written, of agents or of models' rows, in one short number; "+": a part is not known; a dash: none is. */
export function tokensShort(
  rows: (Pick<Run, 'input_tokens' | 'output_tokens'> & Partial<Pick<Usage['by_model'][number], 'unknown_agents'>>)[],
): string {
  const said = rows.flatMap(row => [row.input_tokens, row.output_tokens]).filter(n => n !== null)
  if (said.length === 0) return '–'
  const all = said.reduce((sum, n) => sum + n, 0)
  const short = all < 1000 ? `${all}` : all < 999_500 ? `${Math.round(all / 1000)}k` : `${(all / 1e6).toFixed(1)}M`
  return said.length < 2 * rows.length || rows.some(row => row.unknown_agents) ? `${short}+` : short
}

/** A turn's tokens as a row says them: as its parts say them (`partTokens`), else in and out - a dash where neither is known. */
export function tokensSaid(parts: string | null, sent: number | null, wrote: number | null): string {
  const show = (n: number | null) => (n === null ? '–' : n.toLocaleString('en-US'))
  return parts ?? (sent === null && wrote === null ? '–' : `in ${show(sent)} · out ${show(wrote)}`)
}

/** A token count the model reported, or "unknown" — never a made-up zero. */
export function tokens(run: Pick<Run, 'input_tokens' | 'output_tokens'>): string {
  if (run.input_tokens === null && run.output_tokens === null) return 'tokens unknown'
  const show = (n: number | null) => (n === null ? 'unknown' : n.toLocaleString('en-US'))
  return `in ${show(run.input_tokens)} · out ${show(run.output_tokens)}`
}

/**
 * What of the tokens sent the provider says it read again from its cache and wrote to it:
 * each part only where it said so, and null where it said neither - never a made-up zero.
 */
export function cached({
  cache_read_tokens: read,
  cache_write_tokens: written,
}: {
  cache_read_tokens: number | null
  cache_write_tokens: number | null
}): string | null {
  const show = (n: number) => n.toLocaleString('en-US')
  if (read === null) return written === null ? null : `${show(written)} written to the cache`
  return `${show(read)} read again from the cache${written === null ? '' : ` · ${show(written)} written to it`}`
}

/** An amount of money: two decimals, thousands set apart; below a hundredth up to four, and less than that is
 *  said so: neither reads as nothing. */
export const cents = (amount: number) =>
  amount > 0 && amount < 0.0001
    ? '< 0.0001'
    : amount.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: amount < 0.01 ? 4 : 2 })

/** What Claude Code says a run cost at list prices - its worth, not money billed; null where it said none. */
export function listed(cost: number | null | undefined, atLeast = false): string | null {
  if (cost === null || cost === undefined) return null
  return `worth ${cost < 0.0001 ? '< 0.0001' : `${atLeast ? '≥' : '≈'} ${cents(cost)}`} USD at list prices`
}

/**
 * What its CLI says an agent spent: Copilot in its own unit - AI credits where it said them (given in billionths), else
 * premium requests, its older unit - and Claude Code at list prices; null where it said none - never a made-up zero.
 */
export function spent({
  nano_aiu: nano,
  premium_requests: premium,
  list_cost: cost,
}: {
  nano_aiu: number | null
  premium_requests: number | null
  list_cost: number | null
}): string | null {
  const show = (n: number) => n.toLocaleString('en-US', { maximumFractionDigits: 2 })
  if (nano !== null) return `${nano > 0 && nano < 1e7 ? '< 0.01' : show(nano / 1e9)} AI credits`
  if (premium === null) return listed(cost)
  return `${show(premium)} premium request${premium === 1 ? '' : 's'}`
}

/**
 * What an agent's context holds, and of what window: what its CLI says, while it works (`live`) or as it ended; else
 * its last step's input, of its model's window. Never the tokens in of a CLI that keeps its own loop (native or a
 * session), nor of one whose window is not known: they are its turn's calls added up, not what it holds.
 */
export function contextOf(agent: Agent, live: AgentLive | undefined): { used: number | null; window: number | null } {
  if (live?.context) return live.context
  // (`!= null`: a server not started again since the upgrade does not say it.)
  if (agent.cli_context_used != null) return { used: agent.cli_context_used, window: agent.cli_context_window }
  const mode = agent.provider_mode
  const summed = mode === 'native' || mode === 'session' || (mode !== null && !agent.context_window)
  return { used: summed ? null : agent.input_tokens, window: agent.context_window }
}

/** What its context holds, as a % of its window; null where either is not known. */
export function percentFull(used: number | null, window: number | null): string | null {
  return used === null || !window ? null : `${Math.round((used / window) * 100)}%`
}

/** How full an agent's context is (`contextOf`); null where what it holds or its window is not known. */
export function contextFull(used: number | null, window: number | null): string | null {
  const full = percentFull(used, window)
  return full && `context ${full}`
}
