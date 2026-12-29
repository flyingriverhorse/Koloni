import { titleOf } from './agentStatus'
import type { RoleValues } from './roleValues'

export type Words = Pick<RoleValues, 'name' | 'description' | 'instructions'>

/** A role's name, line and instructions, typed: a new one's, or one that is there (KOLONİ's own keep their name). */
export function RoleWords({
  words,
  fixedName = false,
  isLead = false,
  onType,
}: {
  words: Words
  fixedName?: boolean
  /** The Orchestrator's: left empty, only one that another agent opens is told its line instead. */
  isLead?: boolean
  onType: (change: Partial<Words>) => void
}) {
  return (
    <>
      <div className="field">
        <label htmlFor="role-name">Name</label>
        <input
          id="role-name"
          className="input"
          value={fixedName ? titleOf(words.name) : words.name}
          readOnly={fixedName}
          title={fixedName ? 'KOLONİ’s own roles keep their name' : undefined}
          onChange={e => onType({ name: e.target.value })}
        />
      </div>
      <div className="field">
        <label htmlFor="role-description">What it does</label>
        <input
          id="role-description"
          className="input"
          value={words.description}
          placeholder="One line"
          aria-describedby="role-description-note"
          onChange={e => onType({ description: e.target.value })}
        />
        <span id="role-description-note" className="choice-note">
          The Orchestrator reads it to pick the role.
        </span>
      </div>
      <div className="field">
        <label htmlFor="role-instructions">Instructions</label>
        <textarea
          id="role-instructions"
          className="input role-instructions"
          rows={9}
          value={words.instructions}
          placeholder="How an agent in this role should work"
          aria-describedby="role-instructions-note role-instructions-empty role-instructions-example"
          onChange={e => onType({ instructions: e.target.value })}
        />
        <span id="role-instructions-note" className="choice-note">
          Say what this role must do that a good model would not do by itself: how it tries what it reports, what to
          hand back, what it must not touch, how it knows it is done. Two or three sentences are enough. Leave out
          today’s files: each task names them.
        </span>
        {!words.instructions.trim() && (
          <span id="role-instructions-empty" className="choice-note" role="note">
            {isLead
              ? 'No instructions: the one you talk to is told none. One that another agent opens is told What it does.'
              : 'No instructions: it is told What it does.'}
          </span>
        )}
        <span id="role-instructions-example" className="choice-note">
          For example: Before a release, compare CHANGELOG.md with the commits since the last tag. List what is missing.
          Change no file.
        </span>
      </div>
    </>
  )
}
