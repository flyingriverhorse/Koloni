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
import type { Knowledge, KnowledgeItem } from '../api/types'

export type Kind = 'site' | 'repo' | 'folder' | 'file' | 'topic' | 'code' | 'guide'

/** Each kind of source: its mark, its name, and what learning it does. */
export const KINDS: Record<Kind, { icon: Icon; name: string; note: string }> = {
  site: { icon: Globe, name: 'A site', note: 'only the pages under this address are read' },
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

const GITHUB = /^(https?:\/\/)?(www\.)?github\.com\/[^/\s]+\/[^/\s]+/i
const ELSEWHERE = /^([a-z]:[\\/]|\/|~|\\\\)/i
// A name alone is a file of the project by its ending ("README.md" is no site) - not by .js: "node.js" is a topic.
const FILE = /\.(pdf|mdx?|txt|rst|docx?|xlsx?|csv|html?|json|ya?ml|toml|py|tsx?|jsx|go|rs|java|cs|cpp|rb|php|sh)$/i
const SITE = /^(?![^/]+\.js$)[^\s/\\]+\.\p{L}{2,}(:\d+)?([/?#]\S*)?$/iu

/**
 * What was typed, as the source the server reads (`checked`, app/memory/knowledge.py).
 * shortcut: worked out here, with its name (`topicOf`), until the server says both.
 */
export function sourceOf(text: string): string {
  const typed = text.trim()
  if (GITHUB.test(typed)) return `repo: https://${plainSource(typed)}`
  if (NAMED.some(([starts]) => starts.test(typed))) return typed
  if (ELSEWHERE.test(typed)) return `folder: ${typed}`
  const site = SITE.test(typed)
  if (FILE.test(typed) && !(site && typed.includes('/'))) return typed
  if (site) return `https://${typed}`
  return /[\\/]/.test(typed) && !/\s/.test(typed) ? typed : `research: ${typed}`
}

/** A topic's folder (`file_name`, app/memory/knowledge.py): two topics of one folder are refused. */
const folderOf = (topic: string) =>
  topic
    .normalize('NFKD')
    .replace(/[^\p{ASCII}]/gu, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')

const cut = (name: string, most = 40) => Array.from(name).slice(0, most).join('').trim()

/** The names a source goes by, the best first. */
function namesOf(source: string): string[] {
  const plain = plainSource(source).replace(/[\\/]+$/, '')
  const kind = kindOf(source)
  // (A straight ' in it: agents name it as they type it.)
  if (kind === 'code') return ["This project's code"]
  if (kind === 'guide') return ['KOLONİ guide']
  if (kind === 'site') return [plain.split(/[/?#]/)[0], plain]
  if (kind === 'repo') return [(plain.split('/')[2] ?? plain).replace(/\.git$/i, ''), plain]
  return [kind === 'topic' ? plain : plain.split(/[\\/]/).at(-1)!]
}

/** A name for a source, free in this project. */
export function topicOf(source: string, items: KnowledgeItem[]): string {
  const taken = new Set(['', 'code', 'project-notes', ...items.map(one => folderOf(one.knowledge.topic))])
  const names = namesOf(source).map(name => cut(name))
  const free = names.find(name => !taken.has(folderOf(name)))
  if (free) return free
  const base = folderOf(names[0]) ? cut(names[0], 36) : 'Source'
  let at = 2
  while (taken.has(folderOf(`${base} ${at}`))) at++
  return `${base} ${at}`
}
