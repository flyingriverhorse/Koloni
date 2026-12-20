import { useApp } from '../state/store'

/** This project / All projects, as on Usage: "This project" only where one is open; the pick is the store's `everyProject`. */
export function ProjectsChoice() {
  const here = useApp(s => s.projectId !== null)
  const every = useApp(s => s.everyProject)
  return (
    <select
      className="input"
      aria-label="Projects"
      value={every || !here ? 'all' : 'this'}
      onChange={e => useApp.setState({ everyProject: e.target.value === 'all' })}
    >
      {here && <option value="this">This project</option>}
      <option value="all">All projects</option>
    </select>
  )
}
