import { X } from '@phosphor-icons/react'
import { type ComponentProps, Fragment, type ReactNode, useEffect, useRef, useState } from 'react'
import { api, errorText } from '../api/client'
import type { Folders, Project, Storage } from '../api/types'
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
import { MergedBox } from './MergedNote'
import { FoldersSection } from './Folders'
import { KeptCopies } from './KeptCopies'
import { isPagePlace, PAGE_PLACES, type PagePlace, ProjectPage } from './ProjectPage'
import { MOVED_PLACES, OLD_NAMES, ProjectSettings, type ProjectPlace, SECTIONS } from './ProjectSettings'
import { AppAgents } from './sections/AppAgents'
import { Said } from './sections/part'
import { dataSaid } from './sections/said'
import { VoiceSettings } from '../voice/VoiceControls'
import { ChatSheet } from '../chat/ChatSheet'
import { useApp } from '../state/store'

type Level = 'chat' | 'project' | 'app'

export { APP_SECTIONS }

/** Where Settings may be asked to open (Ctrl+K, a link): This chat, a place of This project's, a section of the app's
 *  or a place in one, or a place of the Project page (0.1.11), which opens in Settings' frame. */
export type SettingsPlace = 'chat' | ProjectPlace | AppSection | AppPlace | PagePlace

/** Ctrl+K's settings: each section by its name - the app's with "(the app)" after it - found by the name it had
 *  before 0.1.10 too; each section folded into another then, by its old name after the one it is in now, opening
 *  it where it is (its More); and the Project page, with what moved onto it. */
export const settingsPlaces = (project: boolean): { place: SettingsPlace; name: string; also?: string[] }[] => {
  const moved = new Set(MOVED_PLACES.map(([, , name]) => name))
  const named = (section: string) => SECTIONS.find(([key]) => key === section)?.[1]
  return [
    ...(project
      ? [
          ...SECTIONS.map(([place, name]) => ({
            place,
            name,
            also: OLD_NAMES[place]?.filter(old => !moved.has(old)),
          })),
          ...MOVED_PLACES.map(([place, section, old]) => ({ place, name: `${named(section)} › ${old}` })),
        ]
      : []),
    // (0.1.11: what of the old names is The app's now - listed before what moved onto the Project page)
    ...Object.entries(APP_MOVED).map(([place, [section, old]]) => ({
      place: place as AppPlace,
      name: `${APP_SECTIONS.find(([key]) => key === section)?.[1]} › ${old} (the app)`,
    })),
    ...(project ? PAGE_PLACES : []),
    ...APP_SECTIONS.map(([place, name]) => ({ place, name: `${name} (the app)`, also: APP_OLD_NAMES[place] })),
  ]
}

const isApp = (place: SettingsPlace): place is AppSection => APP_SECTIONS.some(([key]) => key === place)
const isAppPlace = (place: SettingsPlace): place is AppPlace => place in APP_MOVED

type Props = Omit<ComponentProps<typeof ProjectSettings>, 'project' | 'picked' | 'levels' | 'toApp' | 'taken'> &
  Omit<ComponentProps<typeof ProjectPage>, 'project' | 'asked' | 'onClose' | 'onTaken' | 'hidden'> & {
    /** The open chat's folder; none for a plain chat: then only The app, and no Project page. */
    project: Project | null
    /** A place asked for, each time with a new count: Settings shows it. */
    picked?: { section: SettingsPlace; n: number }
    onClose: () => void
  }

/**
 * Settings (sample A): one place, its levels in a fixed order - This chat › This project › The app - listed on the
 * left with their sections. Each setting is set at one level; a chat shows what it takes from above, read only. Every
 * level is kept while another is shown: what was typed in one is still there.
 * The Project page (0.1.11) opens in the same frame, in place of the levels, and is kept as they are: hidden while
 * Settings is shown (`usePage`).
 */
export function Settings({ project, onClose, picked, ...rest }: Props) {
  const [level, setLevel] = useState<Level>(project ? 'project' : 'app')
  // (The app opens on its first section, How agents work, as Ctrl+K's Settings and the say-once note's Show do)
  const [appSection, setAppSection] = useState<AppSection>('agents')
  // How agents work's or When you're asked's More, asked open (Ctrl+K's old names): each time with a new count.
  const [appAsk, setAppAsk] = useState<{ section: Saved; n: number } | undefined>(undefined)
  // This project's place asked for, each time with a new count.
  const [projectAsk, setProjectAsk] = useState<{ section: ProjectPlace; n: number } | undefined>(undefined)
  // The app's More limits, asked open by the link from Continue's steps: each time with a new count.
  const [appMore, setAppMore] = useState<number | undefined>(undefined)
  const page = usePage(project)
  // (Where the focus goes once the say-once box is put away with its OK.)
  const heading = useRef<HTMLHeadingElement>(null)
  const go = (place: SettingsPlace) => {
    page.show(isPagePlace(place))
    if (isPagePlace(place)) page.ask(place)
    else if (place === 'chat') setLevel('chat')
    else if (isApp(place)) {
      setLevel('app')
      setAppSection(place)
    } else if (isAppPlace(place)) {
      const section = APP_MOVED[place][0]
      setLevel('app')
      setAppSection(section)
      setAppAsk(asked => ({ section, n: (asked?.n ?? 0) + 1 }))
    } else {
      setLevel('project')
      setProjectAsk(asked => ({ section: place, n: (asked?.n ?? 0) + 1 }))
    }
  }
  const [asked, setAsked] = useState<number | undefined>(undefined)
  if (picked && picked.n !== asked) {
    setAsked(picked.n)
    go(picked.section)
  }
  const levels = useLevels(project)
  const shown = shownOf(levels, level, project)
  useEffect(() => {
    // Shown from a button or link of another level's panel, now hidden: the focus goes to this level's own button,
    // where it would be lost with that panel.
    const at = document.activeElement
    if (at && at !== document.body && !at.closest('[hidden]')) return
    document.getElementById(`${shown}-level-button-${shown}`)?.focus()
  }, [shown, page.shown])
  const list = (at: Level, sections: ReactNode) => (
    <Levels at={at} levels={levels} onLevel={setLevel} project={project?.name} onPage={() => go('project')}>
      {sections}
    </Levels>
  )

  return (
    <>
      {page.of && (
        <ProjectPage
          key={page.of.id}
          project={page.of}
          hidden={!page.shown}
          asked={page.asked}
          onTaken={page.take}
          onClose={onClose}
          {...rest}
        />
      )}
      <section className="settings-page" aria-label="Settings" hidden={page.shown}>
        <div className="settings-head">
          <h2 ref={heading} tabIndex={-1}>
            Settings
          </h2>
          <span className="muted settings-order">
            A chat takes what it does not set from its project, and the project from the app. How agents work and When
            you’re asked are the app’s: the same in every project and chat.
          </span>
          <button type="button" className="icon-btn" aria-label="Close settings" onClick={onClose}>
            <X size={14} />
          </button>
        </div>
        <MergedBox onSeen={() => heading.current?.focus()} />
        {levels[0][0] === 'chat' && (
          <div className="settings-panel" hidden={shown !== 'chat'}>
            <div className="agents-page">
              {list('chat', null)}
              <div className="role-editor">
                <h2>This chat</h2>
                <ChatSheet />
              </div>
            </div>
          </div>
        )}
        {project && (
          <div className="settings-panel settings-project" hidden={shown !== 'project'}>
            <ProjectSettings
              key={project.id}
              project={project}
              picked={projectAsk}
              taken={page.taken}
              levels={sections => list('project', sections)}
              toApp={() => {
                setAppMore(n => (n ?? 0) + 1)
                go('app-agents')
              }}
              {...rest}
            />
          </div>
        )}
        <div className="settings-panel" hidden={shown !== 'app'}>
          <AppSections
            section={appSection}
            onSection={setAppSection}
            levels={sections => list('app', sections)}
            projectId={project?.id ?? null}
            more={appAsk}
          >
            <div hidden={appSection !== 'app-agents'}>
              <AppAgents toLimits={project ? () => go('more-limits') : undefined} moreAsked={appMore} />
            </div>
            {/* (Made when shown: it keeps nothing typed, each choice is kept as it is made.) */}
            {appSection === 'voice' && <VoiceSettings />}
            <div hidden={appSection !== 'data'}>
              <YourData shown={shown === 'app' && appSection === 'data'} />
            </div>
          </AppSections>
        </div>
      </section>
    </>
  )
}

/**
 * The Project page in Settings' frame (0.1.11): made the first time it is asked for, then kept as the levels are -
 * hidden while Settings is shown, so what is typed on either stays. The open chat's project's: another's is not kept.
 * What its "Use them" took is handed on (each time with a new count): Settings' fields it set show it.
 */
function usePage(project: Project | null) {
  const [ofId, setOfId] = useState<string | null>(null)
  const [shown, setShown] = useState(false)
  const [asked, setAsked] = useState<{ place: PagePlace; n: number } | undefined>(undefined)
  const [taken, setTaken] = useState<{ now: Project; n: number } | undefined>(undefined)
  const of = project && ofId === project.id ? project : null
  // (Its project gone - another chat's open, or it was deleted: Settings, and so it stays when that project is back.)
  if (shown && !of) setShown(false)
  return {
    of,
    shown: !!of && shown,
    asked,
    taken,
    show: setShown,
    ask: (place: PagePlace) => {
      setOfId(project?.id ?? null)
      setAsked(was => ({ place, n: (was?.n ?? 0) + 1 }))
    },
    take: (now: Project) => setTaken(was => ({ now, n: (was?.n ?? 0) + 1 })),
  }
}

/** The level shown: the one chosen - where it is not there (no chat open, no folder), the project's, else the app's. */
const shownOf = (levels: [Level, string, string][], level: Level, project: Project | null): Level =>
  levels.some(([one]) => one === level) ? level : project ? 'project' : 'app'

/** The levels there are, in their order, each with its name and what it covers. */
function useLevels(project: Project | null): [Level, string, string][] {
  const chat = useApp(s => s.conv?.conversation.title)
  return [
    ...(chat === undefined ? [] : [['chat', 'This chat', chat] as [Level, string, string]]),
    ...(project ? [['project', 'This project', `${project.name} · every chat of it`] as [Level, string, string]] : []),
    ['app', 'The app', 'every project'],
  ]
}

/** The levels, in their order, with the sections of the one shown under it - and, below them where the open chat has a
 *  folder, the way to its project's own page. */
function Levels({
  at,
  levels,
  onLevel,
  project,
  onPage,
  children,
}: {
  at: Level
  levels: [Level, string, string][]
  onLevel: (level: Level) => void
  /** The open chat's project's name; none for a plain chat. */
  project?: string
  onPage: () => void
  children: ReactNode
}) {
  return (
    <nav className="agents-list settings-levels" aria-label="Settings levels">
      {levels.map(([level, name, note]) => (
        <Fragment key={level}>
          <button
            type="button"
            id={`${at}-level-button-${level}`}
            className="settings-level"
            aria-current={level === at ? 'true' : undefined}
            aria-describedby={`${at}-level-${level}`}
            onClick={() => onLevel(level)}
          >
            {name}
          </button>
          <span id={`${at}-level-${level}`} className="muted settings-level-note">
            {note}
          </span>
          {level === at && children}
        </Fragment>
      ))}
      {project && (
        <p className="muted settings-page-link">
          {project} has its own page:{' '}
          <button type="button" className="link-btn" onClick={onPage}>
            Project page →
          </button>
        </p>
      )}
    </nav>
  )
}

/** Settings › The app › Your data: a backup, what KOLONİ's data takes on this machine, and the places no agent opens - read once shown. */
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
