import type { Mode, ProviderKind } from './ModelsPage'

/** What is listed under Experimental and tagged so: agy (0.1.8) and GitHub Copilot CLI run Native (0.1.10). Claude
 *  Code's and Codex's Native are usual ways to run (0.2.1). */
export const isExperimental = (kind: ProviderKind, mode?: Mode | null) =>
  kind === 'agy_cli' || (kind === 'copilot_cli' && mode === 'native')

/** A select's options, those `apart` says are under Experimental in a group of their own. */
export function Choices<T extends string>({
  options,
  apart,
}: {
  options: [T, string][]
  apart: (value: T) => boolean
}) {
  const option = ([value, label]: [T, string]) => (
    <option key={value} value={value}>
      {label}
    </option>
  )
  const tried = options.filter(([value]) => apart(value))
  return (
    <>
      {options.filter(([value]) => !apart(value)).map(option)}
      {tried.length > 0 && <optgroup label="Experimental">{tried.map(option)}</optgroup>}
    </>
  )
}
