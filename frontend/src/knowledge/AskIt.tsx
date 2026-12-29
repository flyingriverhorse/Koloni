import { type FormEvent, useId, useState } from 'react'
import { errorText } from '../api/client'
import type { KnowledgeState } from '../api/types'
import { Markdown } from '../chat/Markdown'

/** Who answers, said before it is asked (B-372); a scan of the code answers with no model. */
function whoAnswers({ answers_refused, answers_on, per_token }: KnowledgeState, question: string): string | null {
  if (answers_refused) return `No model can answer it: ${answers_refused}`
  if (!question.trim() || !answers_on) return null
  return `Answers on ${answers_on}${per_token ? ', paid per token' : ''}`
}

/** A question to one source, answered from its guide and its pages as an agent would. */
export function AskIt({ state, onTry }: { state: KnowledgeState; onTry: (question: string) => Promise<string> }) {
  const id = useId()
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [answer, setAnswer] = useState<{ text: string; refused: boolean } | null>(null)
  const refused = !!state.answers_refused
  const ask = (event: FormEvent) => {
    event.preventDefault()
    if (!question.trim() || busy) return
    setBusy(true)
    setAnswer(null)
    onTry(question.trim())
      .then(
        text => setAnswer({ text, refused: false }),
        err => setAnswer({ text: errorText(err), refused: true }),
      )
      .finally(() => setBusy(false))
  }
  const who = whoAnswers(state, question)
  return (
    <form className="source-ask" onSubmit={ask}>
      <div className="source-ask-in">
        <label className="visually-hidden" htmlFor={id}>
          Ask it something
        </label>
        <input
          id={id}
          autoComplete="off"
          placeholder="Ask it something"
          value={question}
          maxLength={2000}
          disabled={refused}
          aria-describedby={who ? `${id}-who` : undefined}
          onChange={event => setQuestion(event.target.value)}
        />
        <button type="submit" className="link-btn" disabled={busy || !question.trim() || refused}>
          Ask
        </button>
      </div>
      {who && (
        <p id={`${id}-who`} className="muted">
          {who}
        </p>
      )}
      <div role="status">
        {busy && <p className="muted">Asking…</p>}
        {answer && !answer.refused && <Markdown written>{answer.text}</Markdown>}
      </div>
      {answer?.refused && (
        <p role="alert" className="alert">
          {answer.text}
        </p>
      )}
    </form>
  )
}
