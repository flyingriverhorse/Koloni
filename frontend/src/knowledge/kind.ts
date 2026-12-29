import {
  Binoculars,
  BookOpen,
  BracketsCurly,
  FileText,
  FolderSimple,
  GitBranch,
  Globe,
  type Icon,
} from '@phosphor-icons/react'
import type { Knowledge } from '../api/types'

export type Kind = 'site' | 'repo' | 'folder' | 'file' | 'topic' | 'code' | 'guide'

/** Each kind of source: its mark, its name, and what learning it does. */
export const KINDS: Record<Kind, { icon: Icon; name: string; note: string }> = {
  site: { icon: Globe, name: 'A site', note: 'this page first, then the others of its section' },
  repo: {
    icon: GitBranch,
    name: 'A repository',
    note: 'its documents and its main code files; nothing in it is run',
  },
  folder: { icon: FolderSimple, name: 'A folder on this computer', note: 'it is only read, nothing in it changes' },
  file: { icon: FileText, name: 'A file or folder of this project', note: 'it is only read' },
  topic: { icon: Binoculars, name: 'A topic', note: 'KOLONİ looks for it on the web and names its sources' },
  code: { icon: BracketsCurly, name: 'This project’s code', note: 'no model reads it' },
  guide: { icon: BookOpen, name: 'KOLONİ’s own guide', note: 'how KOLONİ works' },
}

// The sources that are named, not found (app/memory/knowledge.py CODE, KOLONI_GUIDE, REPO, LOCAL, RESEARCH).
export const CODE = 'code:'
export const OWN_GUIDE = 'koloni-guide:'
const NAMED: [RegExp, Kind][] = [
  [/^code:/i, 'code'],
  [/^koloni-guide:/i, 'guide'],
  [/^repo:/i, 'repo'],
  [/^folder:/i, 'folder'],
  [/^research:/i, 'topic'],
  [/^https?:\/\//i, 'site'],
]

export const kindOf = (source: string): Kind => NAMED.find(([starts]) => starts.test(source))?.[1] ?? 'file'
export const isCode = (known: Knowledge) => known.sources.length === 1 && known.sources[0] === CODE
/** A repository or a folder on this computer: its code files are ranked and read too. */
export const hasCode = (kind: Kind) => kind === 'repo' || kind === 'folder'

/** A source without what only names its kind: "github.com/o/n", "C:\work\lib", "stripe webhooks". */
export const plainSource = (source: string) =>
  source.replace(/^(repo|folder|research):\s*/i, '').replace(/^https?:\/\/(www\.)?/i, '')

const GITHUB = /^(https?:\/\/)?(www\.)?github\.com\/[^/\s]+\/[^/\s]+(\/(tree(\/.*)?)?)?$/i
const ELSEWHERE = /^([a-z]:[\\/]|\/|~|\\\\|\.\.([\\/]|$))/i
// A name alone is a file of the project by its ending ("README.md" is no site) - not by .js: "node.js" is a topic.
const FILE =
  /[\p{L}\p{N}_]\.(pdf|mdx?|txt|rst|docx?|xlsx?|csv|html?|json|ya?ml|toml|py|tsx?|jsx|go|rs|java|cs|cpp|rb|php|sh)$/iu
const SITE = /^(?![^/]+\.js$)([\p{L}\p{N}_-]+\.)+\p{L}{2,}(:\d+)?([/?#]\S*)?$/iu

/**
 * What the words typed are, said as they are typed; the server reads them for itself (`source_of`,
 * app/memory/learning.py): both are held to tests/typed_sources.json. Null: nothing to learn from, as it says once asked.
 */
export const typedKind = (text: string): Kind | null => (/^\s*notes:/i.test(text) ? null : readAs(text.trim()))

function readAs(typed: string): Kind {
  const named = kindOf(typed)
  // (With a space in it only a whole address is one.)
  if (GITHUB.test(typed) && (named === 'site' || !/\s/.test(typed))) return 'repo'
  if (named !== 'file') return named
  if (ELSEWHERE.test(typed)) return 'folder'
  const path = /[\\/]/.test(typed)
  const site = SITE.test(typed)
  if (FILE.test(typed) && !(site && path)) return 'file'
  if (site) return 'site'
  return path && !/\s/.test(typed) ? 'file' : 'topic'
}
