/**
 * A look's verdict, read as the end gate reads it (`review_mixin.verdict_of`) - one reader, one rule. A verdict line is one of the
 * report's own lines (not in a fenced block, not indented as code, not a `>` quote nor a diff line) which, its stars taken off and its
 * leading `#`, `-`, a list number and spaces too, is `Verdict` + `:`, `-`, `–` or `—` + MERGE or HOLD + at most a full stop, any case.
 * One of its own lines that begins as a verdict line but is not one makes the verdict unclear: null. Else any HOLD wins; null: none.
 */
const START = /^[#\s-]*(?:\d{1,3}[.)]\s*)?verdict\s*[:—–-]/i
const LINE = /^[#\s-]*(?:\d{1,3}[.)]\s*)?verdict\s*[:—–-]\s*(merge|hold)\.?\s*$/i

const isFence = (bare: string) =>
  bare.startsWith('~~~') || (bare.startsWith('```') && !bare.replace(/^`+/, '').includes('`'))

/** Whether a line outside a fence is the report's own: not indented as code, not a quote, not a diff line. */
const isOwn = (line: string, bare: string) =>
  !/^( {4}|\t)/.test(line) && !/^[>+]/.test(bare) && !(bare.startsWith('-') && !bare.startsWith('- '))

/** What one of the report's own lines says: "MERGE", "HOLD", "unclear" (it begins as a verdict line but is not one), or null. */
function lineSays(line: string): string | null {
  const plain = line.replace(/\*/g, '')
  const said = LINE.exec(plain)?.[1]
  if (said) return said.toUpperCase()
  return START.test(plain) ? 'unclear' : null
}

export function verdictLine(report: string): 'MERGE' | 'HOLD' | null {
  const found = new Set<string>()
  let fenced = false
  for (const line of report.split(/\r?\n/)) {
    const bare = line.trimStart()
    if (isFence(bare.trim())) fenced = !fenced
    else if (!fenced && isOwn(line, bare)) {
      const said = lineSays(line)
      if (said === 'unclear') return null
      if (said) found.add(said)
    }
  }
  return found.has('HOLD') ? 'HOLD' : found.has('MERGE') ? 'MERGE' : null
}
