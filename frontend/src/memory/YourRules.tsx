import { type ReactNode, useState } from 'react'
import type { MemoryRecord, ProjectMemory } from '../api/types'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { KEPT_IN_FOLDER } from '../shell/ProjectSettings'
import { FolderRules, RulesBox } from './forms'
import { KeptFromWords } from './KeptFromWords'
import { rowId, type Scope } from './memoryText'
import { RecordCard } from './RecordCard'
import { ScopeButtons } from './ScopeButtons'

const TOLD_MORE =
  'The Orchestrator can keep a wish from your chat by itself, for every project or for this one. Agents follow what you said yourself; words you only pasted or quoted reach them marked as not confirmed by you. Keep as mine confirms a line. Saving a suggested project rule always takes your approval. Full auto’s judge gets saved project rules and only the preferences you confirm.'

/** One of your texts, under its heading. `name`: what the rest of KOLONİ calls it. */
function Part({ title, name, why, children }: { title: string; name: string; why: ReactNode; children: ReactNode }) {
  return (
    <section className="memory-section" aria-label={name}>
      <h3>{title}</h3>
      <p className="muted memory-hint">{why}</p>
      {children}
    </section>
  )
}

/** The rules in the box: the folder's where it is read - but the saved ones where they differ, which Full auto's judge reads. */
const boxRules = (memory: ProjectMemory) => (memory.rules_differ ? (memory.rules_saved ?? null) : memory.rules)

interface Props {
  memory: ProjectMemory
  onSavePreferences: (text: string) => Promise<void>
  onAddPreference: (id: string, where: Scope) => Promise<void>
  onReject: (id: string) => Promise<void>
  onSaveRules: (rules: string) => Promise<void>
  onSaveProjectNotes: (text: string) => Promise<void>
}

/** What you told KOLONİ yourself: your preferences, this project's rules and notes, and what it kept from your chats. */
export function YourRules({ memory, ...on }: Props) {
  // Whether .koloni/rules.md was there before the last save of the rules: the save that put it there says so, once.
  const [keptBefore, setKeptBefore] = useState(true)
  return (
    <div className="memory-rules">
      {/* (Each box is keyed by what is saved, so its text follows a save made here or elsewhere.) */}
      <Part
        title="In every project"
        name="Your preferences"
        why={
          <>
            Your preferences. Every agent reads them first. <Hint doc={GUIDE.memoryKinds}>{TOLD_MORE}</Hint>
          </>
        }
      >
        <RulesBox
          key={memory.preferences ?? ''}
          rules={memory.preferences ?? null}
          what="preferences"
          onSave={on.onSavePreferences}
        />
      </Part>
      <Part
        title="In this project"
        name="This project’s rules"
        why="Every agent here reads them too. Kept in the folder’s .koloni/rules.md as well, so they go into git."
      >
        <RulesBox
          key={boxRules(memory) ?? ''}
          rules={boxRules(memory)}
          onSave={rules => {
            setKeptBefore(memory.rules_kept ?? true)
            return on.onSaveRules(rules)
          }}
        />
        {memory.rules_differ && <FolderRules rules={memory.rules} onUse={on.onSaveRules} />}
        {!keptBefore && memory.rules_kept && (
          <p role="status" className="muted">
            {KEPT_IN_FOLDER}
          </p>
        )}
        {memory.rules_not_read && <p className="alert">{memory.rules_not_read}</p>}
      </Part>
      <FromChats memory={memory} onAdd={on.onAddPreference} onReject={on.onReject} />
      <Part
        title="Project notes"
        name="Project notes"
        why="What is worth knowing about this project, a line each. The Orchestrator is given them each time it answers, as notes: not as your instructions, and never in the folder’s rules.md."
      >
        <RulesBox
          key={memory.project_notes ?? ''}
          rules={memory.project_notes ?? null}
          what="notes"
          onSave={on.onSaveProjectNotes}
        />
      </Part>
    </div>
  )
}

/** What you said in a chat: a line that waits for your word, and those kept by themselves. */
function FromChats({
  memory,
  onAdd,
  onReject,
}: {
  memory: ProjectMemory
  onAdd: (id: string, where: Scope) => Promise<void>
  onReject: (id: string) => Promise<void>
}) {
  const waiting = memory.suggestions ?? []
  if (!waiting.length && !memory.from_words?.length && !memory.unconfirmed?.length) return null
  return (
    <Part
      title="You said it in a chat"
      name="You said it in a chat"
      why="Kept from your own words. Keep a line as your rule, or remove it."
    >
      {waiting.length > 0 && <Suggested records={waiting} onAdd={onAdd} onReject={onReject} />}
      <KeptFromWords memory={memory} where="all" />
      <KeptFromWords memory={memory} where="project" />
    </Part>
  )
}

/** What is suggested for your preferences (22b) or this project's rules: kept by you, or not. Never by itself. */
function Suggested({
  records,
  onAdd,
  onReject,
}: {
  records: MemoryRecord[]
  onAdd: (id: string, where: Scope) => Promise<void>
  onReject: (id: string) => Promise<void>
}) {
  return (
    <div role="group" aria-label="Suggested for your preferences" className="memory-section">
      <div className="muted memory-hint">
        {/* (What a button does is read before it is clicked: in sight, the rest behind the "?".) */}
        <span className="tag">suggested</span> Every project: told to every agent in every project as your instruction.
        This project: into this project’s rules.{' '}
        <Hint doc={GUIDE.memoryKinds}>
          A suggestion is kept only when you choose where to save it. Every project adds it to your preferences. This
          project, when offered, adds it to this project’s rules. If the Orchestrator keeps a wish by itself, you can
          undo it in the chat.
        </Hint>
      </div>
      {records.map(record => (
        <RecordCard
          key={record.id}
          record={record}
          id={rowId(record.id)}
          actions={
            <div className="memory-actions">
              <ScopeButtons record={record} onAdd={onAdd} onReject={onReject} />
            </div>
          }
        />
      ))}
    </div>
  )
}
