import { Coins, FolderOpen, Globe, HandPalm, HardDrives, type Icon, Microphone, Robot } from '@phosphor-icons/react'
import { useApp } from '../../state/store'
import { APP_SECTIONS, type AppSection } from '../sectionNames'
import { Hex } from './Hex'
import { SETTINGS } from './list'
import { useSaves, wrongOf } from './saves'

const ICONS: Record<AppSection, Icon> = {
  agents: Robot,
  asking: HandPalm,
  limits: Coins,
  memory: Globe,
  voice: Microphone,
  data: HardDrives,
}

/** The sections, a strand of comb, each with how it stands now; at its end the open project's own page. */
export function Nav({
  section,
  onSection,
  short,
  project,
}: {
  /** null: none is shown (a search, What I changed). */
  section: AppSection | null
  onSection: (section: AppSection) => void
  short: (section: AppSection) => string
  project: string | null
}) {
  const saves = useSaves()
  const wrong = (at: AppSection) =>
    SETTINGS.some(one => one.section === at && (saves.failed[one.key] || wrongOf(one, saves.typed[one.key]) !== null))
  return (
    <nav className="st-nav" aria-label="Settings sections">
      <ul>
        {APP_SECTIONS.map(([key, name]) => (
          <li key={key}>
            <button
              type="button"
              aria-current={section === key ? 'true' : undefined}
              aria-labelledby={`st-nav-${key}`}
              aria-describedby={`st-short-${key}`}
              onClick={() => onSection(key)}
            >
              <Hex icon={ICONS[key]} />
              <span>
                <b id={`st-nav-${key}`}>{name}</b>
                <small id={`st-short-${key}`} className={wrong(key) ? 'st-bad' : undefined}>
                  {wrong(key) ? 'Something is not saved' : short(key)}
                </small>
              </span>
            </button>
          </li>
        ))}
        {project !== null && (
          <li className="st-nav-project">
            <button
              type="button"
              aria-label={`Project page of ${project}`}
              onClick={() => useApp.getState().askSettings('project')}
            >
              <Hex icon={FolderOpen} />
              <span>
                <b>{project}</b>
                <small>What is this project’s own</small>
              </span>
            </button>
          </li>
        )}
      </ul>
    </nav>
  )
}
