import { useState } from 'react'
import { errorText } from '../api/client'
import type { Story } from '../api/types'

const NEW = '__new__'

interface Props {
  id: string
  value: string | null
  stories: Story[]
  onChange: (storyId: string | null) => void
  /** A new story of this title, made now: its id. Throws ApiError. */
  onNewStory: (title: string) => Promise<string>
}

/** The story a task goes to: the one chosen, or none where it is gone or closed since. */
export const goesTo = (value: string | null | undefined, stories: Story[]) =>
  stories.find(story => story.id === value && story.state !== 'done')?.id ?? null

/** A task's story: none, an open one of the project's (or its own), or "New story…" - its title typed here, then Enter. */
export function StoryPicker({ id, value, stories, onChange, onNewStory }: Props) {
  const [naming, setNaming] = useState(false)
  const [title, setTitle] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // (The list comes back where the title was typed: it takes the focus.)
  const [back, setBack] = useState(false)
  const leave = () => {
    setNaming(false)
    setTitle('')
    setError(null)
    setBack(true)
  }
  const make = async () => {
    if (!title.trim() || busy) return
    setBusy(true)
    try {
      onChange(await onNewStory(title.trim()))
      leave()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="wk-story-pick">
      {naming ? (
        <>
          <input
            id={id}
            className="input"
            aria-label="New story’s title"
            placeholder="New story’s title"
            autoFocus
            maxLength={200}
            value={title}
            onChange={e => setTitle(e.target.value)}
            // (In a task's form: Enter makes the story, never sends the form; Esc goes back to the list.)
            onKeyDown={e => {
              if (e.key === 'Enter') {
                e.preventDefault()
                void make()
              }
              if (e.key === 'Escape') {
                e.stopPropagation()
                leave()
              }
            }}
          />
          <button type="button" className="btn" onClick={() => void make()}>
            Create
          </button>
        </>
      ) : (
        <select
          id={id}
          className="input"
          autoFocus={back}
          value={value ?? ''}
          onChange={e => (e.target.value === NEW ? setNaming(true) : onChange(e.target.value || null))}
        >
          <option value="">Without a story</option>
          {stories
            .filter(story => story.state !== 'done' || story.id === value)
            .map(story => (
              <option key={story.id} value={story.id}>
                {story.title}
              </option>
            ))}
          <option value={NEW}>New story…</option>
        </select>
      )}
      {error && (
        <p role="alert" className="wk-refused">
          {error}
        </p>
      )}
    </div>
  )
}
