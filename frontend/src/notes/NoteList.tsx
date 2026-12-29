import type { BoardPost } from '../api/types'
import { UserText } from '../chat/Markdown'
import { KoloniAdded, Said, Words } from '../chat/Said'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { atItsEnd, noteId, notesOf, readLine, writerOf } from './notesText'

const clock = (note: BoardPost) =>
  new Date(note.created_at).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })

/**
 * The notes of one turn's notebook, in the order they were written, and under them, folded, KOLONİ's own of where the
 * work stood as it ended: for the next answer, not for the reader. One KOLONİ wrote while the work went on (a round's
 * order of /evolve) keeps its place. (An old chat's team notes are in it too, as any.)
 */
export function NoteList({ state, runId }: { state: ConvState; runId: string }) {
  const all = state.boardPosts.filter(p => p.run_id === runId).sort((a, b) => a.seq - b.seq)
  return (
    <>
      {notesOf(state, runId).length === 0 && <p className="muted note-none">{NO_NOTES}</p>}
      {all.map(note => !atItsEnd(state, note) && <Note key={note.id} state={state} note={note} />)}
      {all.map(note => atItsEnd(state, note) && <EndNote key={note.id} state={state} note={note} />)}
    </>
  )
}

export const NO_NOTES = 'Notes that agents and you leave for everyone working on a message show here.'

function Note({ state, note }: { state: ConvState; note: BoardPost }) {
  return (
    <div id={noteId(note.id)} className={`channel-message${note.koloni ? ' note-koloni' : ''}`}>
      <div className="channel-head">
        <span className="mono">{writerOf(state, note)}</span>
        <span className="mono muted">{clock(note)}</span>
      </div>
      {note.koloni ? (
        <KoloniWords>{note.content}</KoloniWords>
      ) : note.agent_id ? (
        <Words>{note.content}</Words>
      ) : (
        <div className="channel-said said-plain">
          <UserText>{note.content}</UserText>
        </div>
      )}
      <div className="mono muted note-read">{readLine(state, note)}</div>
    </div>
  )
}

/** Folded to its heading; open where something led to it (`chatAt`). */
function EndNote({ state, note }: { state: ConvState; note: BoardPost }) {
  const asked = useApp(s => s.chatAt === noteId(note.id))
  return (
    <div id={noteId(note.id)} className="channel-message note-koloni">
      <KoloniAdded to="Orchestrator" at={clock(note)}>
        <Said key={String(asked)} short="" whole="" of="KOLONİ’s note" start={asked}>
          <KoloniWords>{note.content}</KoloniWords>
          <div className="mono muted note-read">{readLine(state, note)}</div>
        </Said>
      </KoloniAdded>
    </div>
  )
}

/** A line each, as KOLONİ wrote it; the `__` of a file's name (`__init__.py`) is no mark, but in code. */
const KoloniWords = ({ children }: { children: string }) => (
  <div className="koloni-words">
    <Words>
      {children
        .split(/(`[^`]*`)/)
        .map((part, i) => (i % 2 ? part : part.replaceAll('__', '\\_\\_')))
        .join('')}
    </Words>
  </div>
)
