import type { Element, Root, RootContent } from 'hast'
import {
  type ComponentProps,
  type ReactNode,
  createContext,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from 'react'
import ReactMarkdown, { type Components, type ExtraProps, type UrlTransform, defaultUrlTransform } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { api } from '../api/client'
import type { ProjectFound } from '../api/types'
import { LONGEST_COLOURED, MOST_COLOURED, canColour, colour } from '../changes/highlight'
import { type PickedLines, useApp } from '../state/store'
import { codeKind, fileNamed } from './codeKind'
import { decoded, linkTo } from './projectLink'
import { IN_SHOTS, shotOf, shotUrl } from './toolSummary'

/** The words being rendered, and whether they are written to their end: a mermaid block reads them to see whether its fence has closed yet. */
const Source = createContext({ text: '', written: false })
/** Whether the words stand in a link already: a path in its text is no button of its own. */
const InLink = createContext(false)

/**
 * B-182: a link into an agent's working copy leads nowhere the user can open (nor may it: nothing of it is in the
 * project before Take in): it stands as the file's path in the project, as text. Every layout KOLONİ makes - a copy in
 * the user-data folder (".../copies/<its folder>/tree/notes.md", seen live in a report), one in the project's
 * `.koloni/copies/<runtime>/<its folder>/tree/`, a branch's `.koloni/worktrees/<runtime>/<name>/tree/` - and as
 * written or percent-encoded. Kept past the renderer's own check only to be told so - never as an address. A path on
 * this machine only (file:// or none): a web address that has such a path (https://github.com/x/copies/y/tree/z)
 * stays a link.
 */
const IN_COPY =
  /^(?!(?!file:)[a-z][a-z\d+.-]*:\/\/).*?(?:^|[\\/])(?:copies|worktrees)[\\/](?:[^\\/]+[\\/]){1,2}?tree[\\/]([^?#]+)/i
const inCopy = (url: string) => IN_COPY.exec(url) ?? IN_COPY.exec(decoded(url))
// (A path on this machine - `file:`, `C:\…` - is kept past the renderer's check too, only to be read by `Link`: never
// an address.)
const urlTransform: UrlTransform = (url, key, node) =>
  node?.tagName === 'a' && key === 'href' && (inCopy(url) !== null || linkTo(url, null) !== null)
    ? url
    : defaultUrlTransform(url)

/**
 * A link in a model's words (0.1.12). One into an agent's working copy: its path as text (B-182). One to a file of the
 * project (`linkTo`): a button that asks the Workspace for it - opened there if the server reads it, else its path as
 * text. Another path on this machine: text, never an address of the app. A web address: in a tab of its own.
 * shortcut: a relative link in a note of the project's is read from the project's folder, not the note's.
 */
function Link({ node: _node, href, children, ...props }: ComponentProps<'a'> & ExtraProps) {
  const root = useApp(s => s.projects.find(p => p.id === s.projectId)?.root_path ?? null)
  const copied = typeof href === 'string' ? inCopy(href) : null
  if (copied) {
    const path = copied[1].replaceAll('\\', '/')
    return (
      <code className="md-path" title={`${path}, in the project`}>
        {typeof children === 'string' && IN_COPY.test(children) ? path : children}
      </code>
    )
  }
  const to = typeof href === 'string' ? linkTo(href, root) : null
  // denetim-010 #20: in a tab of its own - in the app's, a link to it with `#key=` would offer the page another key.
  if (!to)
    return (
      <a href={href} {...props} target="_blank" rel="noopener noreferrer">
        <InLink value={true}>{children}</InLink>
      </a>
    )
  if ('local' in to) return <code className="md-path">{children}</code>
  return (
    <FileLink path={to.project} lines={to.lines}>
      <InLink value={true}>{children}</InLink>
    </FileLink>
  )
}

/** A file of the project named in the words: a button that opens it, its text alone where the server does not read it. */
function FileLink({
  path,
  lines,
  code,
  bare,
  children,
}: {
  path: string
  lines?: PickedLines
  /** Written as code: it looks as any path in the words does. */
  code?: boolean
  bare?: boolean
  children: ReactNode
}) {
  const projectId = useApp(s => s.projectId)
  const [reason, setReason] = useState<string>()
  if (reason || !projectId)
    return (
      <code className="md-path" title={reason}>
        {children}
      </code>
    )
  const open = async () => {
    let file = path
    try {
      if (bare) {
        const url = `/projects/${projectId}/files/find?name=${encodeURIComponent(path)}`
        const { paths, more } = await api.get<ProjectFound>(url)
        const matches = paths.filter(one => one.split('/').at(-1) === path)
        if (more || matches.length > 1) return setReason('Could not identify one file. Use the full path.')
        if (!matches.length) return setReason('Not a file of the project')
        file = matches[0]
      }
      await api.get(`/projects/${projectId}/file?path=${encodeURIComponent(file)}`)
      const state = useApp.getState()
      if (state.projectId === projectId) state.openFiles(file, lines)
    } catch {
      setReason('Not a file of the project')
    }
  }
  return (
    <button type="button" className="link-btn md-file" title={`${path}: open it in the Workspace`} onClick={open}>
      {code ? <code className="md-path">{children}</code> : children}
    </button>
  )
}

/**
 * An inline span that names a path or a command is coloured so (K-sohbet-renk), and one that names a file of the project
 * opens it: models write `lib/shop.js:12` far oftener than a link. A fenced block's text ends in a line end; it keeps
 * its own colouring.
 */
function Code({ node, className, ...props }: ComponentProps<'code'> & ExtraProps) {
  const root = useApp(s => s.projects.find(p => p.id === s.projectId)?.root_path ?? null)
  const linked = useContext(InLink)
  const text = node ? textOf(node) : ''
  const kind = text.endsWith('\n') ? null : codeKind(text)
  const file = kind === 'path' && !linked && !inCopy(text) ? fileNamed(text) : null
  const to = file && linkTo(encodeURI(file), root)
  if (file && to && 'project' in to)
    return (
      <FileLink key={file} path={to.project} lines={to.lines} code bare={!/[/\\]/.test(file)}>
        {props.children}
      </FileLink>
    )
  return <code {...props} className={kind ? `md-${kind}` : className} />
}

const SHOT = new RegExp(`^${IN_SHOTS.source}$`, 'u')
/** The path of an agent's screenshot an image's address is, as the answer spells it (Markdown encodes an "ö"). */
function shotAt(src: unknown): string | null {
  try {
    const path = decodeURI(String(src))
    return SHOT.test(path) ? path : null
  } catch {
    return null
  }
}
const gap = (node: RootContent) =>
  (node.type === 'text' && !node.value.trim()) || (node.type === 'element' && node.tagName === 'br')

type Parts = Element['children']
const span = (children: Parts, className: string[] = []): Element => ({
  type: 'element',
  tagName: 'span',
  properties: { className },
  children,
})
const isShot = (node: RootContent) =>
  node.type === 'element' && node.tagName === 'img' && shotAt(node.properties.src) !== null
const wordsOf = (node: RootContent): string =>
  node.type === 'text' ? node.value : node.type === 'element' ? node.children.map(wordsOf).join('') : ''
/** "After (phone, dark):", a line that only names the picture under it. */
const names = (parts: Parts) => !parts.some(isShot) && /^[^\n]{1,80}:$/.test(parts.map(wordsOf).join('').trim())

// Keep consecutive pictures together across soft breaks, hard breaks, blank lines and the lines that name them.
const groupShots = () => (root: Root) => {
  let row: Element | undefined
  /** The paragraph just before, where it only names what comes next. */
  let named: Element | undefined
  const grouped = (block: Element): Parts => {
    const out: Parts = []
    let said: Parts = []
    const say = () => {
      if (said.every(gap)) return
      row = undefined
      out.push(...said)
    }
    for (const child of block.children) {
      if (!isShot(child)) {
        said.push(child)
        continue
      }
      const above = named && said.every(gap) ? named.children : names(said) ? said : []
      if (above.length && above === named?.children) named.children = []
      else if (!above.length) say()
      if (!row) out.push((row = span([], ['md-shots'])))
      row.children.push(above.length ? span([...above.filter(one => !gap(one)), child]) : child)
      said = []
      named = undefined
    }
    say()
    return out
  }
  for (const block of root.children) {
    if (gap(block)) continue
    if (block.type !== 'element' || block.tagName !== 'p') row = named = undefined
    else if (names(block.children)) named = block
    else {
      block.children = grouped(block)
      named = undefined
    }
  }
  root.children = root.children.filter(
    block => block.type !== 'element' || block.tagName !== 'p' || block.children.length > 0,
  )
}

function Screenshot({ path, caption }: { path: string; caption: string }) {
  const cid = useApp(s => s.conv?.conversation.id)
  const calls = useApp(s => s.conv?.toolCalls)
  const call = useMemo(
    () => calls?.find(c => c.origin === 'koloni' && c.name === 'browser_screenshot' && shotOf(c) === path),
    [calls, path],
  )
  const [missing, setMissing] = useState<string>()
  const url = cid && call && shotUrl(cid, call, path)
  if (!url || missing === url) return <span className="md-image">[{caption}] picture no longer kept</span>
  return (
    <button type="button" className="md-shot" onClick={() => useApp.getState().openFiles(path)}>
      <img src={url} alt="" onError={() => setMissing(url)} />
      {caption}
    </button>
  )
}

// Fetching a model's address would let it send data without approval. Only a recorded call supplies a URL.
function Image({ src, alt, node }: ComponentProps<'img'> & ExtraProps) {
  const shot = shotAt(src)
  const { text } = useContext(Source)
  const linked = useContext(InLink)
  const at = node?.position
  // Markdown decodes escapes and entities, so check the spelling in the answer too.
  if (!linked && shot && at && text.slice(at.start.offset, at.end.offset).endsWith(`](${shot})`))
    return <Screenshot path={shot} caption={alt || 'image'} />
  return (
    <span className="md-image">
      [{alt || 'image'}]
      {typeof src === 'string' && src && (
        <>
          {' '}
          <a href={src} target="_blank" rel="noreferrer noopener">
            {src}
          </a>
        </>
      )}
    </span>
  )
}

const components: Components = {
  img: Image,
  a: Link,
  code: Code,
  pre: function Pre({ node, ...props }) {
    const { text: source, written } = useContext(Source)
    const child = node?.children[0]
    const code = child?.type === 'element' && child.tagName === 'code' ? child : null
    const language =
      code &&
      [code.properties.className]
        .flat()
        .map(String)
        .find(name => name.startsWith('language-'))
        ?.slice('language-'.length)
    const text = code ? textOf(code) : ''
    // Coloured as a file is (slice 85a): highlight.js's own output, which escapes the text. (Once per text: an
    // answer being written renders again on every token.)
    const coloured = useMemo(() => {
      const lines = text.split('\n')
      if (
        !language ||
        language === 'mermaid' ||
        !canColour(language) ||
        lines.length > MOST_COLOURED ||
        lines.some(line => line.length > LONGEST_COLOURED)
      )
        return null
      return colour(text, language)
    }, [text, language])
    const block = <pre {...props} />
    if (!code) return block
    if (language !== 'mermaid') {
      if (coloured === null) return block
      return (
        <pre {...props}>
          <code className={`language-${language}`} dangerouslySetInnerHTML={{ __html: coloured }} />
        </pre>
      )
    }
    // A block still being written (no closing fence yet) stays code: drawing it on every token would only fail.
    // Written to their end, the words' last block may run to it unclosed (CommonMark): that is drawn.
    const at = node?.position
    const lines = at ? source.slice(at.start.offset, at.end.offset).trimEnd().split('\n') : null
    if (lines && !written && !closes(lines)) return block
    return <Diagram text={text}>{block}</Diagram>
  },
}

/** Closed by a fence of the opening one's character, at least as long, alone on the last line (CommonMark). */
function closes(lines: string[]) {
  const open = lines[0].match(/^[\s>]*(`{3,}|~{3,})/)?.[1]
  const close = lines.at(-1)!.match(/^[\s>]*(`{3,}|~{3,})\s*$/)?.[1]
  return lines.length > 1 && !!open && !!close && close[0] === open[0] && close.length >= open.length
}

/** Each drawing its own id: mermaid first takes away the element with the id it is given - the one shown. */
let drawings = 0

const textOf = (code: Element) => code.children.map(child => (child.type === 'text' ? child.value : '')).join('')

/** The app's theme is the `dark` class on the page (theme/theme.ts); a diagram is drawn anew when it changes. */
const watchTheme = (changed: () => void) => {
  const watch = new MutationObserver(changed)
  watch.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })
  return () => watch.disconnect()
}
const isDark = () => document.documentElement.classList.contains('dark')

/**
 * A ```mermaid block drawn as a diagram (slice 68). mermaid is fetched only once a diagram is on
 * screen - its own chunk - and draws strictly: the text is a model's or a file's, so no HTML or
 * click in it is honoured, and what is put on the page is mermaid's own sanitised SVG.
 */
function Diagram({ text, children }: { text: string; children: ReactNode }) {
  const dark = useSyncExternalStore(watchTheme, isDark)
  const [drawn, setDrawn] = useState<{ svg: string; type: string } | { error: string } | null>(null)
  const [source, setSource] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    let gone = false
    import('mermaid')
      .then(async ({ default: mermaid }) => {
        mermaid.initialize({
          startOnLoad: false,
          securityLevel: 'strict',
          htmlLabels: false,
          suppressErrorRendering: true,
          theme: dark ? 'dark' : 'default',
          // mermaid 12 lays out with ELK by default; elkjs is not shipped (vite.config.ts), so dagre - and for the
          // two kinds that have a layout of their own, theirs
          layout: 'dagre',
          mindmap: { layout: 'cose-bilkent' },
          swimlane: { layout: 'swimlane' },
          // mermaid's own list, and what a diagram's %%{init}%% or front matter would use to bring back HTML labels,
          // pick its own theme or layout, or add CSS that fetches (themeCSS is not in mermaid's list)
          secure: [
            'secure',
            'securityLevel',
            'startOnLoad',
            'maxTextSize',
            'suppressErrorRendering',
            'maxEdges',
            'htmlLabels',
            'theme',
            'themeVariables',
            'themeCSS',
            'fontFamily',
            'altFontFamily',
            'darkMode',
            'layout',
          ],
        })
        const { svg, diagramType } = await mermaid.render(`mermaid-${++drawings}`, text)
        if (!gone) setDrawn({ svg, type: diagramType })
      })
      .catch(
        (error: unknown) =>
          !gone && setDrawn({ error: String(error instanceof Error ? error.message : error).split('\n')[0] }),
      )
    return () => {
      gone = true
    }
  }, [text, dark])
  const svg = drawn && 'svg' in drawn ? drawn.svg : null
  useLayoutEffect(() => {
    const drawing = box.current?.querySelector('svg')
    if (!drawing || !drawn || !('type' in drawn)) return
    drawing.setAttribute('role', 'img')
    // denetim-010 #20: a diagram's link (`click A href`) in a tab of its own, as any link in the words.
    drawing.querySelectorAll('a').forEach(a => {
      a.setAttribute('target', '_blank')
      a.setAttribute('rel', 'noopener noreferrer')
    })
    // (mermaid's own, e.g. "flowchart-v2", would be read out in place of "image")
    drawing.removeAttribute('aria-roledescription')
    // Its own title (mermaid's accTitle) if it was given one; else what kind of diagram it is.
    const title = drawing.querySelector(':scope > title')?.textContent?.trim()
    drawing.setAttribute('aria-label', title || `Diagram: ${drawn.type.replace(/-v\d+$|Diagram$/, '')}`)
  }, [drawn])
  return (
    <div className="md-diagram">
      {svg && <div ref={box} className="md-diagram-drawing" dangerouslySetInnerHTML={{ __html: svg }} />}
      {(!svg || source) && children}
      {drawn && 'error' in drawn && <p className="muted">Could not draw this diagram: {drawn.error}</p>}
      {svg && (
        <button type="button" className="link-btn" aria-expanded={source} onClick={() => setSource(shown => !shown)}>
          {source ? 'Hide source' : 'Show source'}
        </button>
      )}
    </div>
  )
}

/**
 * Markdown as every place that shows a model's or an agent's words renders it. Raw HTML is not rendered.
 * `written`: the words are whole (a file, a finished answer), not still coming in.
 */
export function Markdown({ children, written = false }: { children: string | null | undefined; written?: boolean }) {
  const source = useMemo(() => ({ text: children ?? '', written }), [children, written])
  return (
    <Source.Provider value={source}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={children?.includes('.koloni/browser/shots/') ? [groupShots] : []}
        components={components}
        urlTransform={urlTransform}
      >
        {children}
      </ReactMarkdown>
    </Source.Provider>
  )
}

/**
 * A fenced block alone on its lines: three or more backticks (no backtick after them on the line: that is
 * inline code) or tildes, closed by the same.
 * shortcut: the closing fence must be the opening one exactly, not CommonMark's "at least as long"; upgrade if a longer one is met.
 */
const FENCED = /^ {0,3}(?:(`{3,})[^`\n]*\n(?:[\s\S]*?\n)? {0,3}\1|(~{3,})[^\n]*\n(?:[\s\S]*?\n)? {0,3}\2)[ \t]*$/gm

/**
 * The user's own words (slice 85a): as written, a `*` or `#` of theirs kept, but for their fenced
 * code, shown as it is in an answer - coloured, a diagram drawn.
 */
export function UserText({ children }: { children: string }) {
  const parts: ReactNode[] = []
  let at = 0
  for (const block of children.matchAll(FENCED)) {
    // (the line ends around the block are the box's own edge)
    parts.push(
      children.slice(at, block.index).replace(/\n$/, ''),
      <div key={block.index} className="markdown">
        <Markdown>{block[0]}</Markdown>
      </div>,
    )
    at = block.index + block[0].length + (children[block.index + block[0].length] === '\n' ? 1 : 0)
  }
  parts.push(children.slice(at))
  return <>{parts}</>
}
