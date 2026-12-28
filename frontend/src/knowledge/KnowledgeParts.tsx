import { type FormEvent, useId, useState } from 'react'
import type { Knowledge, Provider } from '../api/types'
import { modelChoices } from '../shell/modelName'

export type Sent = Omit<Knowledge, 'topic'>

const lines = (text: string) =>
  text
    .split('\n')
    .map(line => line.trim())
    .filter(Boolean)
const OWN = ''
const RESEARCH = /^research:/i
// A repository, a folder on this machine (knowledge.py REPO, LOCAL): it has code files.
const KEPT_CODE = /^(repo|folder):/i

/** A number as typed; null: not one from `low` to 1000. */
const upTo = (typed: string, low: number) =>
  /^\d{1,4}$/.test(typed.trim()) && Number(typed) >= low && Number(typed) <= 1000 ? Number(typed) : null

/** An expert's sources, its limits and the model it learns with, as typed (Agents › New role › Expert). */
export function Sources({
  providers,
  busy,
  button,
  onSave,
  typed,
  onTyped,
}: {
  providers: Provider[]
  busy: boolean
  button: string
  onSave: (sent: Sent) => void
  /** The sources typed before, and what hears them typed: kept outside, while the page is left. */
  typed: string
  onTyped: (text: string) => void
}) {
  const id = useId()
  const [sources, setSources] = useState(typed)
  const [pages, setPages] = useState('500')
  const [withModel, setWithModel] = useState(OWN)
  const [weekly, setWeekly] = useState(false)
  const [codeFiles, setCodeFiles] = useState('100')
  const listed = lines(sources)
  const hasCode = listed.some(one => KEPT_CODE.test(one))
  const researches = listed.some(one => RESEARCH.test(one))
  // K-bilgi 5: a site is checked weekly too (app/memory/knowledge.py stale); a project's files say when they change.
  const weeklyOffered = researches || listed.some(one => /^https?:\/\//i.test(one))
  // Not said yet: an expert of a topic to research may search while answering.
  const [searchSet, setSearches] = useState<boolean | null>(null)
  const searches = searchSet ?? researches
  const [maxPages, maxCode] = [upTo(pages, 1), hasCode ? upTo(codeFiles, 0) : 100]
  const [provider_id, ...model] = withModel.split(' ')
  const sent: Sent | null =
    listed.length > 0 && maxPages !== null && maxCode !== null
      ? {
          sources: listed,
          max_pages: maxPages,
          max_code_files: maxCode,
          learn_with: withModel === OWN ? null : { provider_id, model_id: model.join(' ') },
          removed: [],
          weekly: weeklyOffered && weekly,
          search_answering: searches,
        }
      : null
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (sent) onSave(sent)
  }
  return (
    <form className="role-editor" onSubmit={submit}>
      <div className="field">
        <label htmlFor={`${id}-sources`}>Sources</label>
        <textarea
          id={`${id}-sources`}
          className="input"
          rows={3}
          value={sources}
          aria-describedby={`${id}-sources-note`}
          onChange={e => {
            setSources(e.target.value)
            onTyped(e.target.value)
          }}
        />
        <span id={`${id}-sources-note`} className="muted">
          One a line: the documents’ address (https://…), a file or folder of the project, or{' '}
          <code>research: a topic</code> to search the web for. A site is read only under the path given; a repository (
          <code>repo: https://github.com/owner/name</code>) is cloned on Learn, outside the project, and a folder on
          this machine (<code>folder: C:\work\mylib</code>) is read where it is, never written to; each is its
          knowledge’s only source.
        </span>
      </div>
      {weeklyOffered && (
        <label className="choice" htmlFor={`${id}-weekly`}>
          <input id={`${id}-weekly`} type="checkbox" checked={weekly} onChange={e => setWeekly(e.target.checked)} />
          <span>
            Learn again weekly
            {/* shortcut: checked only when an expert of it next works (knowledge.py brief); a Map-only one shows "old" - check it on a timer if that is missed. */}
            <span className="choice-note">
              Once its guide is a week old, it learns before its next answer - only what changed is read and written
              again.
            </span>
          </span>
        </label>
      )}
      <label className="choice" htmlFor={`${id}-searches`}>
        <input id={`${id}-searches`} type="checkbox" checked={searches} onChange={e => setSearches(e.target.checked)} />
        <span>
          Agents may search the web when it has no answer
          <span className="choice-note">Each search costs, and runs without asking.</span>
        </span>
      </label>
      <div className="field">
        <label htmlFor={`${id}-pages`}>At most this many pages (a safety cap)</label>
        <input
          id={`${id}-pages`}
          className="input"
          inputMode="numeric"
          value={pages}
          onChange={e => setPages(e.target.value)}
        />
        {hasCode && (
          <>
            <label htmlFor={`${id}-code`}>At most this many code files a learning</label>
            <input
              id={`${id}-code`}
              className="input"
              inputMode="numeric"
              value={codeFiles}
              aria-describedby={`${id}-code-note`}
              onChange={e => setCodeFiles(e.target.value)}
            />
            <span id={`${id}-code-note`} className="muted">
              The most central first; Learn more goes on with the next ones. 0: no guide to its code - its docs’ guide
              and the free scan only.
            </span>
          </>
        )}
      </div>
      <div className="field">
        <label htmlFor={`${id}-with`}>Learn with</label>
        <div className="knowledge-copy">
          <select id={`${id}-with`} className="input" value={withModel} onChange={e => setWithModel(e.target.value)}>
            <option value={OWN}>The model of a role that uses it</option>
            {modelChoices(providers).map(one => (
              <option key={one.value} value={one.value} disabled={one.off}>
                {one.label}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="knowledge-copy">
        <button type="submit" className="btn btn-small" disabled={busy || !sent}>
          {button}
        </button>
      </div>
    </form>
  )
}
