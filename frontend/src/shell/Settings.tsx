import { X } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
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
import { PageLink } from './PageLink'
import { isPagePlace, PAGE_PLACES, type PagePlace } from './ProjectPage'
import { Said } from './sections/part'
import { dataSaid } from './sections/said'
import { VoiceSettings } from '../voice/VoiceSettings'

export { APP_SECTIONS }

/** Where Settings may be asked to open (Ctrl+K, a link): a section, a place in one (its More), or a place of the
 *  Project page - which opens in its own window over the chat (`ProjectWindow`, 0.1.11), not in Settings. */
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

interface Props {
  /** The open chat's folder; none for a plain chat. */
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
 * chat keeps only its own permission level, Plan first and model (under the message box); what belongs to one project is its
 * Project page, in a window of its own over the chat (`ProjectWindow`): a link here to it opens that over Settings,
 * which stays as it is under it.
 */
export function Settings({ project, onClose, picked, desktopAvailable, spend }: Props) {
  // (It opens on its first section, How agents work, as ⚙ and Ctrl+K's Settings do.)
  const [section, setSection] = useState<AppSection>('agents')
  // A section's More, asked open (Ctrl+K's old names, a link): each time with a new count.
  const [more, setMore] = useState<{ section: Saved; n: number } | undefined>(undefined)
  const go = (place: SettingsPlace) => {
    if (isSection(place)) setSection(place)
    else if (!isPagePlace(place)) {
      const moved: readonly [Saved, string] | undefined = APP_MOVED[place]
      // (A place no longer there - "checks", When the work is done, gone in 0.2.0 - opens Settings at its top.)
      if (!moved) return setSection('agents')
      const [at] = moved
      setSection(at)
      setMore(was => ({ section: at, n: (was?.n ?? 0) + 1 }))
    }
  }
  const [asked, setAsked] = useState<number | undefined>(undefined)
  if (picked && picked.n !== asked) {
    setAsked(picked.n)
    go(picked.section)
  }
  const ofPage = picked !== undefined && isPagePlace(picked.section)
  const body = useRef<HTMLDivElement>(null)
  useEffect(() => {
    // A place asked for (a link, Ctrl+K): the focus goes to its section's heading - not under the Project page's window.
    if (asked === undefined || ofPage) return
    const heading = Array.from(body.current?.querySelectorAll<HTMLElement>('h2') ?? []).find(
      one => !one.closest('[hidden]'),
    )
    heading?.focus({ preventScroll: true })
  }, [asked, ofPage])

  return (
    <section className="settings-page" aria-label="Settings">
      <div className="settings-head">
        <h2>Settings</h2>
        <span className="muted settings-order">
          The same in every project and chat. A chat keeps only its own permission level, Plan first and model.
        </span>
        <button type="button" className="icon-btn" aria-label="Close settings" onClick={onClose}>
          <X size={14} />
        </button>
      </div>
      <div className="settings-panel" ref={body}>
        <AppSections
          section={section}
          onSection={setSection}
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
  )
}

/** Settings › Your data: a backup, what KOLONİ's data takes on this machine, and the places its own file tools never open - read once shown. */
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
      <PageLink />
      <FoldersSection shared={shared} sharedError={sharedError} />
    </>
  )
}

/** A size the server counted; "–" where it did not count it in time. */
const mb = (value: number | null) => (value === null ? '–' : `${value} MB`)
