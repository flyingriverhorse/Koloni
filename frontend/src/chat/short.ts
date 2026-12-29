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

/** A text's lines with no code block and no empty line. */
function outsideCode(text: string): string[] {
  let fenced = false
  return text.split('\n').filter(line => {
    const fence = FENCE.test(line)
    if (fence) fenced = !fenced
    return !fence && !fenced && line.trim() !== ''
  })
}

/** A task's job in a few words: its first line (spawn_agent asks for it so), past a label of one word ("# Task",
 *  "Context:") and a code block, cut where the model wrote a long one. */
export function jobOf(task: string): string {
  const whole = task.trim()
  if (whole.length <= JOB && !whole.includes('\n')) return whole
  const lines = outsideCode(whole).map(bare)
  return cut(lines.find(line => /[\p{L}\d]\s+\S/u.test(line)) ?? lines[0] ?? whole.split('\n', 1)[0], JOB)
}

/**
 * What a report opens with: its first plain paragraph, and all that stands before it as plain words - a heading, a list or
 * a warning there may say what went wrong; only "Done" is left out. "…" where it is cut, or where code or a table before
 * the paragraph is not in it.
 */
export function openingOf(report: string): string {
  const before: string[] = []
  const said: string[] = []
  let fenced = false
  let left = false
  for (const line of report.trim().split('\n')) {
    const fence = FENCE.test(line)
    if (fence) fenced = !fenced
    const code = fence || fenced || TABLE.test(line)
    if (said.length) {
      if (code || !line.trim() || APART.test(line)) break
      said.push(line)
    } else if (code) left = true
    else if (!line.trim() || RULE.test(line)) continue
    else if (APART.test(line)) before.push(bare(line))
    // (indented under a list: its line that goes on)
    else if (before.length && /^\s{2}/.test(line)) before.push(`${before.pop()} ${line.trim()}`)
    else said.push(line)
  }
  const words = [...before.filter(line => line && !/^done\W*$/i.test(line)), said.join('\n')].filter(Boolean)
  return cut(`${left ? '… ' : ''}${words.join('\n\n')}`, OPENING)
}
