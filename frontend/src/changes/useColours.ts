import { useMemo } from 'react'
import { LONGEST_COLOURED, MOST_COLOURED, colourLines, languageOf } from './highlight'
import type { DiffLine } from './parseDiff'

/**
 * A diff's lines as highlight.js's HTML (which escapes the text), by the language its file's name says; null for a line
 * that has none. `large`: too many lines to colour.
 */
export function useColours(lines: DiffLine[], path: string | undefined) {
  const language = path ? languageOf(path) : null
  // (how long the file is, as far as its line numbers tell)
  const large = language !== null && lines.some(line => Math.max(line.oldNo ?? 0, line.newNo ?? 0) > MOST_COLOURED)
  const html = useMemo(() => {
    if (!language || large) return null
    // Each side coloured as one text - before (unchanged and removed lines), after (unchanged and added) - so a
    // string over several lines is one (a line too long to colour stands in it empty).
    const out: (string | null)[] = lines.map(() => null)
    for (const changed of ['del', 'add']) {
      const side = lines.flatMap((line, i) => (line.kind === 'ctx' || line.kind === changed ? [i] : []))
      const coloured = colourLines(
        side.map(i => (lines[i].text.length > LONGEST_COLOURED ? '' : lines[i].text)).join('\n'),
        language,
      )
      side.forEach((i, n) => {
        if (lines[i].text.length <= LONGEST_COLOURED) out[i] = coloured[n]
      })
    }
    return out
  }, [lines, language, large])
  return { html, large }
}
