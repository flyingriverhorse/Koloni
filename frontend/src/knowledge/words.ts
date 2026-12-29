import type { KnowledgeItem, KnowledgeState } from '../api/types'
import { standingOf } from './fresh'
import { isCode, kindOf, plainSource } from './kind'

type Learned = NonNullable<KnowledgeState['learned']>

const DAY = 24 * 3600 * 1000
const midnight = (at: Date) => new Date(at.getFullYear(), at.getMonth(), at.getDate()).getTime()

/** When it was learned: "today", "3 days ago", "12 December". */
export function when(iso: string, now = new Date()): string {
  const at = new Date(iso)
  const days = Math.round((midnight(now) - midnight(at)) / DAY)
  if (days <= 0) return 'today'
  if (days === 1) return 'yesterday'
  if (days < 7) return `${days} days ago`
  const year = at.getFullYear() === now.getFullYear() ? undefined : 'numeric'
  return at.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year })
}

const many = (count: number, one: string) => `${count} ${one}${count === 1 ? '' : 's'}`

/** The pages read, or the files scanned. */
export const readBy = (learned: Learned) => learned.pages.filter(page => page.read).length
export const countOf = (learned: Learned, code: boolean) => many(readBy(learned), code ? 'file' : 'page')

/** What it read and when: "24 pages, learned today with haiku". */
export function learnedLine(learned: Learned, code: boolean): string {
  const said = `${countOf(learned, code)}, ${code ? 'scanned' : 'learned'} ${when(learned.learned_at)}`
  const changed = learned.changed ? `, ${learned.changed} of them changed since the time before` : ''
  return `${said}${code ? '' : ` with ${learned.model}`}${changed}`
}

/** What learning it next costs, beside its button: nothing where that is not paid per token (a plan, a CLI). */
export function costLine({ per_token, estimate }: KnowledgeState): string | null {
  if (!per_token) return null
  return estimate == null ? 'paid per token' : `at most about $${Math.max(0.01, estimate).toFixed(2)}`
}

/** What a cell says under its name, and how a screen reader hears the cell. */
export function cellWords({ knowledge, state }: KnowledgeItem): { said: string; label: string } {
  const code = isCode(knowledge)
  const count = state.learned ? countOf(state.learned, code) : ''
  const said = {
    learning: code ? 'being scanned' : 'being read',
    failed: 'failed',
    new: code ? 'not scanned' : 'not learned',
    changed: 'changed',
    learned: count,
  }[standingOf(state)]
  return { said, label: `${knowledge.topic}, ${said === count ? `${count}, learned` : said}` }
}

/** Where a source is from, under its name: an address, or in words. */
export function fromWhere(source: string): { words: string; address: boolean } {
  const kind = kindOf(source)
  if (kind === 'code') return { words: 'Read on this computer, no model', address: false }
  if (kind === 'guide') return { words: 'KOLONİ’s own pages', address: false }
  if (kind === 'topic') return { words: `Looked for on the web: ${plainSource(source)}`, address: false }
  return { words: plainSource(source), address: true }
}

/** Its own address on the web: the page's, or the file's in its repository. None for a file on this computer. */
export function original(source: string, from: string): string | null {
  if (/^https?:\/\//i.test(source)) return source
  const repo = /^repo:\s*(https:\/\/[^/\s]+\/[^/\s]+\/[^/\s]+?)(?:\.git)?(?:\/|$)/i.exec(from)?.[1]
  return repo ? `${repo}/blob/HEAD/${source.split('/').map(encodeURIComponent).join('/')}` : null
}

/** Why it is to be learned again, in the server's words, as a sentence. */
export function staleLine(stale: string): string {
  // (A file's name keeps its own letters.)
  const said = /^[a-z]+ /.test(stale) ? stale[0].toUpperCase() + stale.slice(1) : stale
  return `${said}${/ since$/.test(stale) ? ' it was learned' : ''}.`
}

/** Whether learning again adds to its guide: what its pages hold beyond it, or code files left - not past its page cap. */
export function goesOn({ left, code }: Learned): boolean {
  const codeLeft = !!code && code.in_guide.length < code.ranked && !code.stopped?.startsWith('the page cap')
  return (left ?? 0) > 0 || codeLeft
}

/** What its guide does not hold yet, and why: a sentence each; none where it is whole. */
export function missing(learned: Learned, maxPages: number): string[] {
  const { code, pages, guide_from: written } = learned
  const read = pages.filter(page => page.read && !page.code).length
  const said = []
  if ((learned.left ?? 0) > 0)
    said.push(`The guide is written from ${written} of ${many(read, 'page')} so far. Learn more adds the rest.`)
  if (code && code.in_guide.length < code.ranked)
    said.push(
      `${code.in_guide.length} of ${many(code.ranked, 'code file')} are in the guide${code.stopped ? `, stopped by ${code.stopped}` : ''}.`,
    )
  // (Its tries and its time leave pages too, but never at the cap.)
  if (read >= maxPages && ((learned.unread ?? 0) > 0 || pages.some(page => page.why?.startsWith('the page limit'))))
    said.push(`It stopped at ${many(maxPages, 'page')}: Settings has the limit.`)
  return said
}

/** What its learning came to, for whoever wants it: what it cost, and how sure its entries are. */
export function facts(learned: Learned): string {
  const labels = Object.entries(learned.labels ?? {})
    .filter(([, count]) => count > 0)
    .map(([label, count]) => `${count} ${label}`)
  return [
    learned.cost && `Learning it cost ${learned.cost.amount.toFixed(2)} ${learned.cost.currency}.`,
    labels.length > 0 && `Its entries: ${labels.join(', ')}.`,
    learned.code && `${many(learned.code.scanned, 'code file')} scanned, no model.`,
    learned.symbols != null && `${many(learned.symbols, 'name')} found.`,
  ]
    .filter(Boolean)
    .join(' ')
}
