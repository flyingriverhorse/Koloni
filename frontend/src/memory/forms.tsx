import { useState } from 'react'
import { spaced } from './memoryText'
import { FOLDER_RULES } from './search'
import { MAX_ABOUT, MAX_TEXT, useAsk } from './useAsk'

type Told = 'rules' | 'preferences' | 'notes'
const MOST: Record<Told, number> = { rules: 1500, preferences: 1500, notes: 4000 }
const LABEL: Record<Told, string> = { rules: 'Rules', preferences: 'Preferences', notes: 'Project notes' }
const EXAMPLE: Record<Told, string> = {
  rules: 'For example: sign off every commit.',
  preferences: 'For example: answer in Turkish; keep answers short.',
  notes: 'For example: the API docs live in docs/api.md; tax is added in pay().',
}

interface RulesProps {
  rules: string | null
  onSave: (rules: string) => Promise<void>
  /** The same box for your preferences (22b), one text for every project, and for the Project notes. */
  what?: Told
}

const RULES_DIFFER = 'The folder’s rules.md differs from what you saved here; Full auto’s check goes by what you saved.'

/**
 * K-yargıç: the folder's rules.md where it says other than the rules saved here, which Full auto's check of a harmful-looking
 * command goes by (a pull or a script may have changed the file) - and one click, in sight, to take it here.
 */
export function FolderRules({ rules, onUse }: { rules: string | null; onUse: (rules: string) => Promise<void> }) {
  const { busy, error, ask } = useAsk()
  return (
    <div className="memory-form">
      <p className="muted">{RULES_DIFFER}</p>
      <pre className="mono" id={FOLDER_RULES} tabIndex={-1}>
        {rules ?? ''}
      </pre>
      <div className="memory-actions">
        <button
          type="button"
          className="btn btn-small"
          disabled={busy}
          onClick={() => void ask(() => onUse(rules ?? ''))}
        >
          Use the folder’s rules here
        </button>
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}

/** What agents working in this project are always told, in your words. Only you write it. */
export function RulesBox({ rules, onSave, what = 'rules' }: RulesProps) {
  const { busy, error, ask } = useAsk()
  const [draft, setDraft] = useState(rules ?? '')
  return (
    <form
      className="memory-form"
      onSubmit={event => {
        event.preventDefault()
        void ask(() => onSave(draft))
      }}
    >
      <div className="field">
        <label htmlFor={`memory-${what}`}>{LABEL[what]}</label>
        <textarea
          id={`memory-${what}`}
          className="input"
          rows={Math.min(12, Math.max(2, draft.split('\n').length + 1))}
          maxLength={MOST[what]}
          value={draft}
          placeholder={EXAMPLE[what]}
          onChange={e => setDraft(e.target.value)}
        />
      </div>
      <div className="memory-actions">
        <button type="submit" className="btn btn-small btn-primary" disabled={busy || draft === (rules ?? '')}>
          Save {what === 'notes' ? 'Project notes' : what}
        </button>
        <span className="mono muted memory-count">
          {spaced(draft.length)} / {spaced(MOST[what])}
        </span>
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </form>
  )
}

export interface NewFact {
  text: string
  about: string | null
  file: string | null
  start_line: number | null
  end_line: number | null
}

const lineOf = (typed: string): number | null => (typed.trim() ? Number(typed) : null)

/** A sentence in your own words; with file lines it rests on those, and is out of effect once they change. */
export function WriteBox({
  room,
  onWrite,
  onDone,
}: {
  room: string
  onWrite: (fact: NewFact) => Promise<void>
  onDone: () => void
}) {
  const { busy, error, ask } = useAsk()
  const [text, setText] = useState('')
  const [about, setAbout] = useState('')
  const [file, setFile] = useState('')
  const [first, setFirst] = useState('')
  const [last, setLast] = useState('')
  return (
    <form
      className="memory-form"
      aria-label="Add a sentence"
      onSubmit={event => {
        event.preventDefault()
        const fact: NewFact = {
          text: text.trim(),
          about: about.trim() || null,
          file: file.trim() || null,
          start_line: lineOf(first),
          end_line: lineOf(last),
        }
        void ask(() => onWrite(fact)).then(done => done && onDone())
      }}
    >
      <div className="memory-row">
        <div className="field memory-grow">
          <label htmlFor="new-fact">Sentence</label>
          <input
            id="new-fact"
            autoFocus
            className="input"
            maxLength={MAX_TEXT}
            value={text}
            placeholder="One plain statement of what is the case in this project"
            onChange={e => setText(e.target.value)}
          />
        </div>
        <div className="field memory-subject">
          <label htmlFor="new-about">Subject</label>
          <input
            id="new-about"
            className="input"
            maxLength={MAX_ABOUT}
            value={about}
            placeholder="A word or two: agents find it by this"
            onChange={e => setAbout(e.target.value)}
          />
        </div>
      </div>
      <details className="more">
        <summary>It rests on lines of a file</summary>
        <div className="memory-row">
          <div className="field memory-grow">
            <label htmlFor="new-file">File</label>
            <input
              id="new-file"
              className="input mono"
              value={file}
              placeholder="A path in the project"
              onChange={e => setFile(e.target.value)}
            />
          </div>
          <div className="field memory-line">
            <label htmlFor="new-first">First line</label>
            <input
              id="new-first"
              className="input mono"
              type="number"
              min={1}
              value={first}
              onChange={e => setFirst(e.target.value)}
            />
          </div>
          <div className="field memory-line">
            <label htmlFor="new-last">Last line</label>
            <input
              id="new-last"
              className="input mono"
              type="number"
              min={1}
              value={last}
              onChange={e => setLast(e.target.value)}
            />
          </div>
        </div>
        <p className="muted memory-hint">
          Agents are given it at their start only while those lines read as they do now.
        </p>
      </details>
      <div className="memory-actions">
        <button type="submit" className="btn btn-small btn-primary" disabled={busy || !text.trim()}>
          Add
        </button>
        <button type="button" className="btn btn-small" disabled={busy} onClick={onDone}>
          Cancel
        </button>
        <span className="muted memory-hint">
          It takes the place of your sentence on the same subject. Yours in all: {room}.
        </span>
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </form>
  )
}
