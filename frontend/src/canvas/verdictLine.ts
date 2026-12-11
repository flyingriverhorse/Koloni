/**
 * A look's verdict, read as the end gate reads it (`review_mixin.verdict_of`) - one reader, one rule. A verdict line is one of the
 * report's own lines (not in a fenced block, not indented as code, not a `>` quote nor a diff line) which, its stars taken off and its
 * leading `#`, `-`, a list number and spaces too, is `Verdict` + `:`, `-`, `–` or `—` + MERGE or HOLD + at most a full stop, any case.
 * One of its own lines that speaks of a verdict (up to two words, then "verdict") but is not one makes the verdict unclear: null. Else
 * any HOLD wins; null: none. The same characters as the gate's: spaces and tabs, ASCII digits, Python's line breaks, a BOM.
 */
// (a word never begins with a leading mark: the marks are never tried again as a word)
const START = /^[# \t-]*(?:[0-9]{1,3}[.)][ \t]*)?(?:[^ \t#-][^ \t]*[ \t]+){0,2}verdict(?![A-Za-z0-9_])/i
const LINE = /^[# \t-]*(?:[0-9]{1,3}[.)][ \t]*)?verdict[ \t]*[:—–-][ \t]*(merge|hold)\.?[ \t]*$/i
/** Where Python's `str.splitlines` breaks a line. */
const BREAKS = /\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/

const isFence = (bare: string) =>
  bare.startsWith('~~~') || (bare.startsWith('```') && !bare.replace(/^`+/, '').includes('`'))

/** Whether a line outside a fence is the report's own: not indented as code, not a quote, not a diff line. */
const isOwn = (line: string, bare: string) =>
  !/^( {4}|\t)/.test(line) && !/^[>+]/.test(bare) && !(bare.startsWith('-') && !bare.startsWith('- '))

/** What one of the report's own lines says: "MERGE", "HOLD", "unclear" (it speaks of a verdict but is not one), or null. */
function lineSays(line: string): string | null {
  const plain = line.replace(/\*/g, '')
  const said = LINE.exec(plain)?.[1]
  if (said) return said.toUpperCase()
  return START.test(plain) ? 'unclear' : null
}

export function verdictLine(report: string): 'MERGE' | 'HOLD' | null {
  const found = new Set<string>()
  let fenced = false
  for (const line of report.replace(/^\uFEFF/, '').split(BREAKS)) {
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
