import type { RoleValues } from './roleValues'

export type Words = Pick<RoleValues, 'name' | 'description' | 'instructions'>

/** A role's name, line and instructions, typed: a new one's, or one that is there (KOLONİ's own keep their name). */
export function RoleWords({
  words,
  fixedName = false,
  onType,
}: {
  words: Words
  fixedName?: boolean
  onType: (change: Partial<Words>) => void
}) {
  return (
    <>
      <div className="field">
        <label htmlFor="role-name">Name</label>
        <input
          id="role-name"
          className="input"
          value={words.name}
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
          onChange={e => onType({ instructions: e.target.value })}
        />
      </div>
    </>
  )
}
