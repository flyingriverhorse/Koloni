import type { BoardPost } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { noteId, readLine, writerOf } from './notesText'

/** The notes of one turn's notebook, in the order they were written. (An old chat's team notes are in it too, as any.) */
export function NoteList({ state, runId }: { state: ConvState; runId: string }) {
  const notes = state.boardPosts.filter(p => p.run_id === runId).sort((a, b) => a.seq - b.seq)
  return (
    <>
      {notes.map(note => (
        <Note key={note.id} state={state} note={note} />
      ))}
    </>
  )
}

function Note({ state, note }: { state: ConvState; note: BoardPost }) {
  return (
    <div id={noteId(note.id)} className={`channel-message${note.koloni ? ' note-koloni' : ''}`}>
      <div className="channel-head">
        <span className="mono">{writerOf(state, note)}</span>
        <span className="mono muted">
          {new Date(note.created_at).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}
        </span>
      </div>
      <div className="channel-body">{note.content}</div>
      <div className="mono muted note-read">{readLine(state, note)}</div>
    </div>
  )
}
