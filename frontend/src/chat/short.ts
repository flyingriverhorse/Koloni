// The short of what an agent wrote to another: what the user reads first of it, the whole a press away (Said.tsx).

const JOB = 120
const OPENING = 360
const FENCE = /^\s*(?:```|~~~)/
/** A line that is no sentence: a heading (a line all bold is one too), a list's, a quote, a table's row, a rule. */
const NO_SENTENCE = /^\s*(?:#{1,6}(?:\s|$)|[-*+]\s|\d+[.)]\s|>|\||\*\*[^*]+\*\*:?\s*$|(?:[-*_]\s*){3,}$)/
const MARKS = /^\s*(?:(?:#{1,6}|[-*+>]|\d+[.)])\s+)+/

/** `text` cut to `most` characters: at a sentence's end where one is far enough in, else between two words with "…". */
function cut(text: string, most: number): string {
  if (text.length <= most) return text
  const head = text.slice(0, most)
  const sentence = /^[\s\S]*[.!?](?=\s)/.exec(head)?.[0] ?? ''
  let said = sentence.length > most / 4 ? sentence : `${head.slice(0, head.lastIndexOf(' ') + 1 || most).trimEnd()}…`
  // (A mark whose other half was cut off would stand there raw.)
  for (const mark of ['`', '**'])
    if (said.split(mark).length % 2 === 0) {
      const at = said.lastIndexOf(mark)
      said = said.slice(0, at) + said.slice(at + mark.length)
    }
  return said
}

/** A task's job in a few words: its first line (spawn_agent asks for it so), cut where the model wrote a long one. */
export function jobOf(task: string): string {
  const whole = task.trim()
  if (whole.length <= JOB && !whole.includes('\n')) return whole
  return cut(whole.split('\n', 1)[0].replace(MARKS, ''), JOB)
}

/** A report's first sentences: its first paragraph that is no heading, list, table or code; with none, its first line. */
export function openingOf(report: string): string {
  const lines = report.trim().split('\n')
  const said: string[] = []
  let fenced = false
  for (const line of lines) {
    const fence = FENCE.test(line)
    if (fence) fenced = !fenced
    if (fence || fenced || !line.trim() || NO_SENTENCE.test(line)) {
      if (said.length) break
    } else if (said.length || !/^\s{2}/.test(line)) said.push(line) // (indented: a list's line that goes on)
  }
  const first = lines.find(line => !FENCE.test(line) && !/^\s*#/.test(line) && line.trim()) ?? lines[0]
  return cut(said.join('\n') || first.replace(MARKS, ''), OPENING)
}
