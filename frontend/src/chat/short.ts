// The short of what an agent wrote to another: what the user reads first of it, the whole a press away (Said.tsx).

const JOB = 120
const OPENING = 700
const FENCE = /^\s*(?:```|~~~)/
const TABLE = /^\s*\|/
const RULE = /^\s*(?:[-*_]\s*){3,}$/
/** A line that is no sentence of a paragraph: a heading (a line all bold is one too), a list's, a quote. */
const APART = /^\s*(?:#{1,6}(?:\s|$)|[-*+]\s|\d+[.)]\s|>|\*\*[^*]+\*\*:?\s*$)/
const MARKS = /^\s*(?:(?:#{1,6}|[-*+>]|\d+[.)])\s+)+/

/** A line's words without what makes it a heading, a list's or a quote. */
const bare = (line: string) =>
  line
    .replace(MARKS, '')
    .trim()
    .replace(/^\*\*([^*]+)\*\*:?$/, '$1')

/** Its last sentence that ends in it: not at "2." or "e.g.". */
const SENTENCE = /^[\s\S]*(?<!(?<![\p{L}\d])(?:\d+|\p{L}|etc|vs|vb|bkz|örn))[.!?](?=\s)/iu

/** `text` cut to about `most` characters, "…" after it: at a sentence's end where one is far enough in, else between two words. */
function cut(text: string, most: number): string {
  if (text.length <= most) return text
  const head = text.slice(0, most)
  const sentence = SENTENCE.exec(head)?.[0] ?? ''
  const end = head.lastIndexOf(' ')
  let said =
    sentence.length > most / 4
      ? `${sentence} `
      : // (No space in it: before the sign it would cut, an emoji being several characters.)
        head.slice(0, end > 0 ? end : new Intl.Segmenter().segment(text).containing(most)!.index)
  // (A mark whose other half was cut off would stand there raw.)
  for (const mark of ['`', '**'])
    if (said.split(mark).length % 2 === 0) {
      const at = said.lastIndexOf(mark)
      said = said.slice(0, at) + said.slice(at + mark.length)
    }
  return `${said}…`
}

const CODE = '\0'

/** A text's lines, each of a code block or a table as CODE, a rule as an empty one. */
function linesOf(text: string): string[] {
  let fenced = false
  return text.split('\n').map(line => {
    const fence = FENCE.test(line)
    if (fence) fenced = !fenced
    return fence || fenced || TABLE.test(line) ? CODE : RULE.test(line) ? '' : line
  })
}

/** Who an agent is told it is, before its job. */
const ROLE = /^you are (?:the|an?|our|my) [^.!?]*[.!]\s*/i

/** A task's job in a few words: its first line (spawn_agent asks for it so), past a label of one word ("# Task",
 *  "Context:"), who the agent is and a code block; with the line after it where it ends in ":". Cut where the model wrote
 *  a long one. */
export function jobOf(task: string): string {
  const whole = task.trim()
  if (whole.length <= JOB && !whole.includes('\n')) return whole
  const lines = linesOf(whole).filter(line => line !== CODE && line.trim())
  const said = lines.map(line => bare(line).replace(ROLE, ''))
  const at = said.findIndex(line => /[\p{L}\d]\s+\S/u.test(line))
  if (at < 0) return cut(bare(lines[0] ?? whole.split('\n', 1)[0]), JOB)
  return cut(said[at].endsWith(':') ? said.slice(at, at + 2).join(' ') : said[at], JOB)
}

type Kind = 'code' | 'head' | 'list' | 'words'
type Block = { kind: Kind; lines: string[] }

const HEAD = /^\s*(?:#{1,6}(?:\s|$)|\*\*[^*]+\*\*:?\s*$)/

/** What a line is; `last`: the block over it. One that is indented goes on with a list. */
function kindOf(line: string, last?: Block): Kind {
  if (line === CODE) return 'code'
  if (HEAD.test(line)) return 'head'
  return APART.test(line) || (last?.kind === 'list' && /^\s{2}/.test(line)) ? 'list' : 'words'
}

/** A report's paragraphs, headings, lists (a quote is one) and code blocks (a table is one). */
function blocksOf(report: string): Block[] {
  const blocks: Block[] = []
  let gap = true
  for (const line of linesOf(report)) {
    if (line.trim()) {
      const last = blocks.at(-1)
      const kind = kindOf(line, last)
      const goesOn = last?.kind === kind && kind !== 'head' && (!gap || kind !== 'words')
      if (goesOn) last.lines.push(line)
      else blocks.push({ kind, lines: [line] })
    }
    gap = !line.trim()
  }
  return blocks
}

const LEFT = /^(?:open work|known problems)\b/i
/** A heading's depth: a bold line is under all the others. */
const depth = (head: string) => /^\s*(#+)/.exec(head)?.[1].length ?? 7

/** What stands under the headings of what is left or went wrong (`told.sub_agents.REPORT_PROMPT`); null: it has neither. */
function leftIn(blocks: Block[]): string | null {
  let under = 0
  let found: string | null = null
  for (const { kind, lines } of blocks) {
    const words = bare(lines[0])
    const named = kind === 'head' && LEFT.test(words)
    if (named) under = depth(lines[0])
    else if (kind === 'head' && depth(lines[0]) <= under) under = 0
    if (under) found = `${found ?? ''} ${named ? words.replace(LEFT, '') : lines.join(' ')}`
  }
  return found
}

/** Whether a report says, under its headings for it, that something is open or failed. */
export function leavesOpen(report: string): boolean {
  const said = leftIn(blocksOf(report.trim()))
  return said !== null && !/^[^\p{L}\d\0]*(?:(?:nothing|none)[^\p{L}\d\0]*)*$/iu.test(said)
}

/** Its words as an opening shows them: a heading as a plain line, "…" for code or a table. */
const shown = ({ kind, lines }: Block) => (kind === 'code' ? '…' : kind === 'head' ? bare(lines[0]) : lines.join('\n'))

/**
 * What a report opens with; a short one is all of it. Its first paragraph, and all that stands before it - a heading, a list
 * or a warning there may say what went wrong; only "Done" is left out -, with what follows one that ends in ":". One without
 * the headings that say what is left or went wrong (an agent sent on answers so) is shown from its start as far as there is
 * room: what failed may stand anywhere in it. "…" where it is cut.
 */
export function openingOf(report: string): string {
  const whole = report.trim()
  if (whole.length <= OPENING) return whole
  const blocks = blocksOf(whole).filter(({ kind, lines }) => kind !== 'head' || !/^\W*done\W*$/i.test(lines[0]))
  let end = leftIn(blocks) === null ? -1 : blocks.findIndex(one => one.kind === 'words')
  if (end < 0) end = blocks.length
  while (end < blocks.length && (blocks[end].kind === 'head' || /:\W*$/.test(blocks[end].lines.at(-1)!))) end++
  return cut(
    blocks
      .slice(0, end + 1)
      .map(shown)
      .join('\n\n'),
    OPENING,
  )
}
