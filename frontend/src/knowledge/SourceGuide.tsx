import { useState } from 'react'
import type { KnowledgeState, ProjectFile } from '../api/types'
import { Markdown } from '../chat/Markdown'
import { guideParts, unframed } from './guideParts'
import { Kept, Opens } from './Opens'

/** The guide KOLONİ wrote, each part opened under its heading. */
export function SourceGuide({
  state,
  onReadFile,
}: {
  state: KnowledgeState
  onReadFile: (path: string) => Promise<ProjectFile>
}) {
  const { before, parts, kept } = guideParts(state.guide ?? '')
  const [open, setOpen] = useState<string | null>(parts.length ? 'part 0' : null)
  const press = (key: string) => setOpen(open === key ? null : key)
  return (
    <>
      {before && (
        <div className="source-open">
          <Markdown written>{before}</Markdown>
        </div>
      )}
      {parts.length > 0 && (
        <ul className="source-rows">
          {parts.map((part, at) => (
            <Opens key={at} name={part.name} open={open === `part ${at}`} onOpen={() => press(`part ${at}`)}>
              <Markdown written>{part.text}</Markdown>
            </Opens>
          ))}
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
