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

/** A task's job in a few words: its first line (spawn_agent asks for it so), past a label of one word ("# Task",
 *  "Context:") and a code block, cut where the model wrote a long one. */
export function jobOf(task: string): string {
  const whole = task.trim()
  if (whole.length <= JOB && !whole.includes('\n')) return whole
  const lines = linesOf(whole).filter(line => line !== CODE && line.trim())
  const job = lines.map(bare).find(line => /[\p{L}\d]\s+\S/u.test(line))
  return cut(job ?? bare(lines[0] ?? whole.split('\n', 1)[0]), JOB)
}

/** A line of a paragraph. */
const plain = (line: string) => line !== CODE && line.trim() !== '' && !APART.test(line)
/** A line that goes on with the one above it, in a list. */
const goesOn = (line: string) => /^\s{2}/.test(line) && !APART.test(line)

/**
 * What a report opens with: its first plain paragraph, and all that stands before it as plain words - a heading, a list or
 * a warning there may say what went wrong; only "Done" is left out. "…" where it is cut, or where code or a table before
 * the paragraph is not in it.
 */
export function openingOf(report: string): string {
  const lines = linesOf(report.trim())
  const start = lines.findIndex(line => plain(line) && !goesOn(line))
  const before = start < 0 ? lines : lines.slice(0, start)
  const rest = start < 0 ? [] : lines.slice(start)
  const end = rest.findIndex(line => !plain(line))
  const said = [
    ...before
      .filter(line => line !== CODE && !/^\W*done\W*$/i.test(line))
      .map(line => (goesOn(line) ? ` ${line.trim()}` : `\n\n${bare(line)}`)),
    '\n\n',
    rest.slice(0, end < 0 ? undefined : end).join('\n'),
  ]
  return cut(
    `${before.includes(CODE) ? '… ' : ''}${said
      .join('')
      .trim()
      .replace(/\n{3,}/g, '\n\n')}`,
    OPENING,
  )
}
