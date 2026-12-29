import { plainSource } from './kind'

// Under the map, in guide.md: each section kept in a file of its own, and the first page it is from
// (app/memory/knowledge.py LISTED): "- guide/<its name>.md: <page> (pages/0001.md to 0004.md)".
const LISTED = '\n## Sections\n'
const SECTION = /^- (guide\/[0-9a-f]{12}\.md): (.*?)(?: \(pages\/\d{4}\.md to \d{4}\.md\))?$/

/** A guide as it is read: what stands before its first heading, a part for each heading, and the sections kept apart. */
export function guideParts(guide: string) {
  const at = guide.lastIndexOf(LISTED)
  const parts: { name: string; text: string }[] = []
  let before = ''
  let fenced = false
  for (const line of (at < 0 ? guide : guide.slice(0, at)).split('\n')) {
    // (A # inside a code block is no heading.)
    if (/^\s*(```|~~~)/.test(line)) fenced = !fenced
    const heading = fenced ? null : /^#{1,2} (.+)$/.exec(line)
    if (heading) parts.push({ name: heading[1].trim(), text: '' })
    else if (parts.length) parts.at(-1)!.text += `${line}\n`
    else before += `${line}\n`
  }
  const kept = (at < 0 ? '' : guide.slice(at + LISTED.length)).split('\n').flatMap(line => {
    const found = SECTION.exec(line)
    return found ? [{ file: found[1], from: plainSource(found[2]) }] : []
  })
  return { before: before.trim(), parts: parts.filter(part => part.text.trim()), kept }
}

/** What a kept text holds between the two lines that say it is data (app/toolbox/web.py FRAMES). */
export function unframed(text: string): string {
  const lines = text.trimEnd().split('\n')
  return lines.length > 1 && lines[0].startsWith('[') && lines.at(-1)!.startsWith('[end of the ')
    ? lines.slice(1, -1).join('\n')
    : text
}
