/**
 * Where a link a model wrote leads, read from its text alone (0.1.12): a path of the project - by its path in the
 * project, to ask the Workspace for (the server judges whether it is there and may be shown) -, another path on this
 * machine - shown as text, never an address -, or null: a web address, kept as it was.
 * A path of the project: one with no scheme, relative (`reports/x.pptx`, `./a\b.md`) - or absolute under the
 * project's folder (`C:\work\p\x.md`, `/home/me/p/x.md`, `file:///C:/work/p/x.md`). One whose `..` climbs out of where
 * it starts, on another machine (`file://host/…`, `\\host\…`) or outside the project is another path.
 */
export type LinkTo = { project: string } | { local: string } | null

const DRIVE = /^\/?[a-z]:[\\/]/i
const SCHEME = /^[a-z][a-z\d+.-]*:/i

/** Its parts with `.` and empty ones dropped and each `..` taking the one before; null where a `..` has none. */
function folded(path: string): string[] | null {
  const parts: string[] = []
  for (const part of path.split(/[\\/]/)) {
    if (part === '..') {
      if (!parts.length) return null
      parts.pop()
    } else if (part && part !== '.') parts.push(part)
  }
  return parts
}

/** A path on this machine as written: from a `file:` address, its path - or null where it names another machine. */
function onThisMachine(text: string): string | null {
  if (!/^file:/i.test(text)) return text
  const at = /^file:(?:\/\/([^/\\]*))?(.*)$/is.exec(text)
  const host = at?.[1] ?? ''
  return host && host.toLowerCase() !== 'localhost' ? null : (at?.[2] ?? '')
}

/** A link's text percent-decoded, or as it is where it is not well formed. */
export function decoded(text: string) {
  try {
    return decodeURIComponent(text)
  } catch {
    return text
  }
}

/** Under the project's folder: its path in it, '/' between; else null. (One case on Windows, as the system has it.) */
function under(path: string, root: string | null): string | null {
  const rootParts = root === null ? null : folded(root)
  const parts = folded(path.replace(/^\/(?=[a-z]:)/i, ''))
  if (!rootParts || !parts || parts.length <= rootParts.length) return null
  // shortcut: a drive's path is compared in one case, any other as written; macOS's own folders fold case too.
  const same = DRIVE.test(root ?? '') ? (a: string, b: string) => a.toLowerCase() === b.toLowerCase() : Object.is
  return rootParts.every((part, n) => same(part, parts[n])) ? parts.slice(rootParts.length).join('/') : null
}

/** A link's address, decoded - null where it is a web address (or a page's own anchor): not a path at all. */
function asPath(href: string): string | null {
  // (decoded first: the renderer hands a `\` or a space on percent-encoded)
  const text = decoded(href.split(/[?#]/)[0])
  if (!text || text.startsWith('//')) return null
  return SCHEME.test(text) && !DRIVE.test(text) && !/^file:/i.test(text) ? null : text
}

/** A path from the project's folder, `..` never climbing out of it; null with no project or out of it. */
const relative = (path: string, root: string | null) => (root === null ? null : folded(path)?.join('/') || null)

export function linkTo(href: string, root: string | null): LinkTo {
  const text = asPath(href)
  if (text === null) return null
  const path = onThisMachine(text)
  if (path === null || path.startsWith('\\\\')) return { local: text }
  const inProject = /^[\\/]/.test(path) || DRIVE.test(path) ? under(path, root) : relative(path, root)
  return inProject ? { project: inProject } : { local: text }
}
