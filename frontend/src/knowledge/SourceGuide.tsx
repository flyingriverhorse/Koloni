import { useState } from 'react'
import type { KnowledgeItem, ProjectFile } from '../api/types'
import { Markdown } from '../chat/Markdown'
import { guideParts, unframed } from './guideParts'
import { plainSource } from './kind'
import { Kept, Opens } from './Opens'

/** The heading the server writes them under (app/memory/knowledge.py `learn`). */
const FOUND = 'Found while answering'

/** What agents found while answering, each with its way out of the guide. */
function Found({
  added,
  removed,
  busy,
  onLeaveOut,
}: {
  added: { text: string; source: string }[]
  removed: string[]
  busy: boolean
  onLeaveOut: (source: string) => void
}) {
  return (
    <ul className="source-skipped">
      {added.map(({ text, source }) => (
        <li key={text}>
          {text} <span className="muted">{plainSource(source)}</span>{' '}
          {removed.includes(source) ? (
            <span className="muted">, left out from the next learning on</span>
          ) : (
            <button
              type="button"
              className="link-btn"
              aria-label={`Leave this out: ${text}`}
              title={`Everything found at ${plainSource(source)} goes with it`}
              disabled={busy}
              onClick={() => onLeaveOut(source)}
            >
              Leave this out
            </button>
          )}
        </li>
      ))}
    </ul>
  )
}

/** The guide KOLONİ wrote, each part opened under its heading. */
export function SourceGuide({
  item: { knowledge, state },
  busy,
  onReadFile,
  onLeaveOut,
}: {
  item: KnowledgeItem
  busy: boolean
  onReadFile: (path: string) => Promise<ProjectFile>
  onLeaveOut: (source: string) => void
}) {
  const { before, parts: all, kept } = guideParts(state.guide ?? '')
  const added = state.learned?.added ?? []
  const parts = added.length ? all.filter(part => part.name !== FOUND) : all
  const [open, setOpen] = useState<string | null>(parts.length ? 'part 0' : null)
  const press = (key: string) => setOpen(open === key ? null : key)
  return (
    <>
      {before && (
        <div className="source-open">
          <Markdown written>{before}</Markdown>
        </div>
      )}
      {parts.length + added.length > 0 && (
        <ul className="source-rows">
          {parts.map((part, at) => (
            <Opens key={at} name={part.name} open={open === `part ${at}`} onOpen={() => press(`part ${at}`)}>
              <Markdown written>{part.text}</Markdown>
            </Opens>
          ))}
          {added.length > 0 && (
            <Opens name={FOUND} open={open === FOUND} onOpen={() => press(FOUND)}>
              <Found added={added} removed={knowledge.removed ?? []} busy={busy} onLeaveOut={onLeaveOut} />
            </Opens>
          )}
        </ul>
      )}
      {kept.length > 0 && (
        <>
          <h4>More, by its pages</h4>
          <ul className="source-rows">
            {kept.map(section => (
              <Opens
                key={section.file}
                name={section.from}
                open={open === section.file}
                onOpen={() => press(section.file)}
              >
                <Kept ask={() => onReadFile(`${state.folder}${section.file}`)}>
                  {file => <Markdown written>{unframed(file.text ?? 'It is too large to show here.')}</Markdown>}
                </Kept>
              </Opens>
            ))}
          </ul>
        </>
      )}
    </>
  )
}
