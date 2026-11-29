import { X } from '@phosphor-icons/react'
import { type ComponentProps, useEffect, useRef, useState } from 'react'
import { api, errorText } from '../api/client'
import type { Budget, Folders, Project, Storage } from '../api/types'
import {
  APP_MOVED,
  APP_OLD_NAMES,
  APP_SECTIONS,
  type AppPlace,
  type AppSection,
  AppSections,
  type Saved,
} from './AppSections'
import { Backup } from './Backup'
import { FoldersSection } from './Folders'
import { KeptCopies } from './KeptCopies'
import { isPagePlace, PAGE_PLACES, type PagePlace, ProjectPage } from './ProjectPage'
import { Said } from './sections/part'
import { dataSaid } from './sections/said'
import { VoiceSettings } from '../voice/VoiceControls'

export { APP_SECTIONS }

/** Where Settings may be asked to open (Ctrl+K, a link): a section, a place in one (its More), or a place of the
 *  Project page, which opens in Settings' frame. */
export type SettingsPlace = AppSection | AppPlace | PagePlace

/** Ctrl+K's settings: each section by its name, found by a name it had before too; each section folded into another,
 *  by its old name after the one it is in now, opening it where it is (its More); and the Project page, with what moved
 *  onto it. */
export const settingsPlaces = (project: boolean): { place: SettingsPlace; name: string; also?: string[] }[] => [
  ...Object.entries(APP_MOVED).map(([place, [section, old]]) => ({
    place: place as AppPlace,
    name: `${APP_SECTIONS.find(([key]) => key === section)?.[1]} › ${old}`,
  })),
  ...(project ? PAGE_PLACES : []),
  ...APP_SECTIONS.map(([place, name]) => ({ place, name, also: APP_OLD_NAMES[place] })),
]

const isSection = (place: SettingsPlace): place is AppSection => APP_SECTIONS.some(([key]) => key === place)

type Props = Omit<ComponentProps<typeof ProjectPage>, 'project' | 'asked' | 'onClose' | 'hidden'> & {
  /** The open chat's folder; none for a plain chat: then no Project page. */
  project: Project | null
  /** Whether this system can show a desktop notification at all. */
  desktopAvailable: boolean
  /** This month's spend against the budget, as last read: its currency, and whether the budget is enforced. */
  spend?: Budget | null
  /** A place asked for, each time with a new count: Settings shows it. */
  picked?: { section: SettingsPlace; n: number }
  onClose: () => void
}

/**
 * Settings (0.1.11, "Settings in one place"): one list of sections, the same in every project and chat - no levels. A
 * chat keeps only its own level, Plan first and model (under the message box); what belongs to one project is its
 * Project page, which opens in the same frame, in place of the list, and is kept as the sections are: hidden while
 * Settings is shown (`usePage`), so what is typed on either stays.
 */
export function Settings({ project, onClose, picked, desktopAvailable, spend, ...rest }: Props) {
  // (It opens on its first section, How agents work, as ⚙ and Ctrl+K's Settings do.)
  const [section, setSection] = useState<AppSection>('agents')
  // A section's More, asked open (Ctrl+K's old names, a link): each time with a new count.
  const [more, setMore] = useState<{ section: Saved; n: number } | undefined>(undefined)
  const page = usePage(project)
  const go = (place: SettingsPlace) => {
    page.show(isPagePlace(place))
    if (isPagePlace(place)) page.ask(place)
    else if (isSection(place)) setSection(place)
    else {
      const [at] = APP_MOVED[place]
      setSection(at)
      setMore(was => ({ section: at, n: (was?.n ?? 0) + 1 }))
    }
  }
  const [asked, setAsked] = useState<number | undefined>(undefined)
  if (picked && picked.n !== asked) {
    setAsked(picked.n)
    go(picked.section)
  }
  const body = useRef<HTMLDivElement>(null)
  useEffect(() => {
    // A place asked for (a link, Ctrl+K): the focus goes to its section's heading - the Project page's title is its own.
    if (asked === undefined || page.shown) return
    const heading = Array.from(body.current?.querySelectorAll<HTMLElement>('h2') ?? []).find(
      one => !one.closest('[hidden]'),
    )
    heading?.focus({ preventScroll: true })
  }, [asked, page.shown])

  return (
    <>
      {page.of && (
        <ProjectPage
          key={page.of.id}
          project={page.of}
          hidden={!page.shown}
          asked={page.asked}
          onClose={onClose}
          {...rest}
        />
      )}
      <section className="settings-page" aria-label="Settings" hidden={page.shown}>
        <div className="settings-head">
          <h2>Settings</h2>
          <span className="muted settings-order">
            The same in every project and chat. A chat keeps only its own level, Plan first and model.
          </span>
          <button type="button" className="icon-btn" aria-label="Close settings" onClick={onClose}>
            <X size={14} />
          </button>
        </div>
        <div className="settings-panel" ref={body}>
          <AppSections
            section={section}
            onSection={setSection}
            foot={
              project && (
                <p className="muted settings-page-link">
                  {project.name} has its own page:{' '}
                  <button type="button" className="link-btn" onClick={() => go('project')}>
                    Project page →
                  </button>
                </p>
              )
            }
            project={project}
            spend={spend}
            desktopAvailable={desktopAvailable}
            more={more}
          >
            {/* (Made when shown: it keeps nothing typed, each choice is kept as it is made.) */}
            {section === 'voice' && <VoiceSettings />}
            <div hidden={section !== 'data'}>
              <YourData shown={section === 'data'} />
            </div>
          </AppSections>
        </div>
      </section>
    </>
  )
}

/**
 * The Project page in Settings' frame (0.1.11): made the first time it is asked for, then kept as the sections are -
 * hidden while Settings is shown, so what is typed on either stays. The open chat's project's: another's is not kept.
 */
function usePage(project: Project | null) {
  const [ofId, setOfId] = useState<string | null>(null)
  const [shown, setShown] = useState(false)
  const [asked, setAsked] = useState<{ place: PagePlace; n: number } | undefined>(undefined)
  const of = project && ofId === project.id ? project : null
  // (Its project gone - another chat's open, or it was deleted: Settings, and so it stays when that project is back.)
  if (shown && !of) setShown(false)
  return {
    of,
    shown: !!of && shown,
    asked,
    show: setShown,
    ask: (place: PagePlace) => {
      setOfId(project?.id ?? null)
      setAsked(was => ({ place, n: (was?.n ?? 0) + 1 }))
    },
  }
}

/** Settings › Your data: a backup, what KOLONİ's data takes on this machine, and the places no agent opens - read once shown. */
function YourData({ shown }: { shown: boolean }) {
  // What KOLONİ's own data takes on this machine (0.1.0-hijyen): counted each time it is shown.
  const [storage, setStorage] = useState<Storage | null>(null)
  const [shared, setShared] = useState<Folders | null>(null)
  const [sharedError, setSharedError] = useState<string | null>(null)
  const count = () => api.get<Storage>('/storage').then(setStorage, () => setStorage(null))
  useEffect(() => {
    if (!shown) return
    count()
    api.get<Folders>('/folders').then(setShared, err => setSharedError(errorText(err)))
  }, [shown])
  return (
    <>
      <Said title="Your data">{dataSaid(storage, shared ? shared.never.length : null)}</Said>
      <Backup />
      {storage && (
        <p className="choice-note">
          KOLONİ’s data: db {mb(storage.db_mb)} · backups {mb(storage.backups_mb)} · copies {mb(storage.copies_mb)} ·
          logs {mb(storage.logs_mb)}
        </p>
      )}
      {storage && <KeptCopies storage={storage} onChanged={count} />}
      <FoldersSection shared={shared} sharedError={sharedError} />
    </>
  )
}

/** A size the server counted; "–" where it did not count it in time. */
const mb = (value: number | null) => (value === null ? '–' : `${value} MB`)
