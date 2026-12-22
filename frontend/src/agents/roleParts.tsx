/** `cannotOf`'s lines (chart.ts), as one warning. */
export function Cannot({ said }: { said: string[] }) {
  if (said.length === 0) return null
  return (
    <ul className="role-cannot" aria-label="Will not run">
      {said.map(line => (
        <li key={line}>⚠ {line}</li>
      ))}
    </ul>
  )
}
