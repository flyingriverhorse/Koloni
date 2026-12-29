import { useEffect, useState } from 'react'
import { errorText } from '../api/client'
import type { KnowledgeItem, KnowledgePageOut, KnowledgePageText, ProjectFile } from '../api/types'
import { fold } from '../shell/fold'
import { isCode, plainSource } from './kind'
import { Kept, Opens } from './Opens'
import { original } from './words'

type Page = NonNullable<KnowledgeItem['state']['learned']>['pages'][number] & { at: number }

/** How many are listed before "Show all". */
const FIRST = 12

/** A text with each place a word stands marked, whatever its case or accents. */
function Marked({ text, find }: { text: string; find: string }) {
  const asked = fold(find.trim())
  // (Where folding a letter makes it longer or shorter the places would not match: then nothing is marked.)
  const folded = asked && fold(text)
  if (!folded || folded.length !== text.length) return <>{text}</>
  const parts = []
  let from = 0
  for (let at = folded.indexOf(asked); at >= 0; at = folded.indexOf(asked, from)) {
    parts.push(text.slice(from, at), <mark key={at}>{text.slice(at, at + asked.length)}</mark>)
    from = at + asked.length
  }
  return (
    <>
      {parts}
      {text.slice(from)}
    </>
  )
}

/** Those it did not read, and why. */
function Skipped({ pages }: { pages: Page[] }) {
  const [open, setOpen] = useState(false)
  if (pages.length === 0) return null
  return (
    <ul className="source-rows source-page-rows">
      <Opens name={`${pages.length} not read`} open={open} onOpen={() => setOpen(!open)}>
        <ul className="source-skipped">
          {pages.map(page => (
            <li key={page.at}>
              {plainSource(page.source)}
              {page.why && <span className="muted">: {page.why}</span>}
            </li>
          ))}
        </ul>
      </Opens>
    </ul>
  )
}

/** Every page it read, opened to the text kept of it, and those it skipped with their why. */
export function SourcePages({
  item,
  busy,
  onPages,
  onPage,
  onReadFile,
  onLeaveOut,
}: {
  item: KnowledgeItem
  busy: boolean
  onPages: (find: string) => Promise<KnowledgePageOut[]>
  onPage: (at: number) => Promise<KnowledgePageText>
  onReadFile: (path: string) => Promise<ProjectFile>
  /** A page a search found, taken off its list: not read from the next learning on. */
  onLeaveOut: (source: string) => void
}) {
  const { knowledge, state } = item
  const code = isCode(knowledge)
  const [find, setFind] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  const [all, setAll] = useState(false)
  const [found, setFound] = useState<Map<number, string | null> | null>(null)
  const [said, setSaid] = useState<string | null>(null)
  const learnedAt = state.learned?.learned_at
  useEffect(() => {
    let late = false
    // (A word being typed is not searched letter by letter.)
    const ask = setTimeout(
      () =>
        onPages(find.trim()).then(
          pages => {
            if (late) return
            setFound(new Map(pages.map(page => [page.at, page.title])))
            setSaid(null)
          },
          err => !late && setSaid(errorText(err)),
        ),
      find.trim() ? 250 : 0,
    )
    return () => {
      late = true
      clearTimeout(ask)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- asked again for a word or a new learning, not for a new function
  }, [find, learnedAt])
  const pages: Page[] = (state.learned?.pages ?? []).map((page, at) => ({ ...page, at }))
  const read = pages.filter(page => page.read && (!find.trim() || found?.has(page.at)))
  const listed = all || find.trim() ? read : read.slice(0, FIRST)
  const textOf = async (page: Page) => {
    if (code) return (await onReadFile(page.source)).text ?? null
    const kept = await onPage(page.at)
    // (Learned again meanwhile, by a chat: its place is another page's now.)
    return kept.source === page.source ? kept.text : null
  }
  return (
    <>
      <input
        className="source-find"
        aria-label={code ? 'Find a file' : 'Find a word in them'}
        placeholder={code ? 'Find a file' : 'Find a word in them'}
        autoComplete="off"
        maxLength={200}
        value={find}
        onChange={event => {
          setFind(event.target.value)
          setOpen(null)
        }}
      />
      {said && (
        <p role="alert" className="alert">
          {said}
        </p>
      )}
      <ul className="source-rows source-page-rows">
        {listed.map(page => {
          const title = found?.get(page.at)
          const link = original(page.source, knowledge.sources[0])
          return (
            <Opens
              key={page.at}
              name={title ?? plainSource(page.source)}
              note={title ? plainSource(page.source) : undefined}
              open={open === page.source}
              onOpen={() => setOpen(open === page.source ? null : page.source)}
            >
              {/* (Learned again: its text is another one.) */}
              <Kept key={learnedAt} ask={() => textOf(page)}>
                {text =>
                  text === null ? (
                    <p className="muted">Its text is not kept here. Learn again to read it.</p>
                  ) : (
                    <p className="source-text">
                      <Marked text={text} find={find} />
                    </p>
                  )
                }
              </Kept>
              <p className="source-page-links">
                {link && (
                  <a className="link-btn" href={link} target="_blank" rel="noreferrer">
                    Open the original
                  </a>
                )}
                {page.found && !(knowledge.removed ?? []).includes(page.source) && (
                  <button type="button" className="link-btn" disabled={busy} onClick={() => onLeaveOut(page.source)}>
                    Leave this page out
                  </button>
                )}
              </p>
            </Opens>
          )
        })}
      </ul>
      {find.trim() && found && read.length === 0 && <p className="muted">None of them has it</p>}
      {listed.length < read.length && (
        <button type="button" className="link-btn" onClick={() => setAll(true)}>
          Show all {read.length}
        </button>
      )}
      {!find.trim() && <Skipped pages={pages.filter(page => !page.read)} />}
    </>
  )
}
