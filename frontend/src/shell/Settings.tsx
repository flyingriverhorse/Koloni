import { MagnifyingGlass, X } from '@phosphor-icons/react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { api, errorText } from '../api/client'
import type { Budget, Folders, Project, Storage } from '../api/types'
import { loadSettings } from '../state/settings'
import { useApp } from '../state/store'
import { loadModels } from '../voice/voice'
import { isPagePlace, PAGE_PLACES, type PagePlace } from './ProjectPage'
import type { View } from './Rail'
import { APP_OLD_NAMES, APP_SECTIONS, type AppPlace, type AppSection, nameOf } from './sectionNames'
import { Found, SectionBody, Title } from './settings/Body'
import { DataBody } from './settings/DataBody'
import { SETTINGS } from './settings/list'
import { Nav } from './settings/Nav'
import { type OwnPath, readOwn } from './settings/now'
import { Picture } from './settings/pictures'
import { forget, undo, useSaves } from './settings/saves'
import { goTo, type Read, search, type Thing } from './settings/search'
import type { Setting } from './settings/setting'
import { focusRow, rowId } from './settings/SettingRow'
import { useValues, yoursOf } from './settings/values'
import { shortOf } from './settings/words'

/** Where Settings may be asked to open (Ctrl+K, a link): a place in it, or one of the Project page - which opens in its
 *  own window over the chat (`ProjectWindow`), not in Settings. */
export type SettingsPlace = AppPlace | PagePlace

/** Ctrl+K's, before anything is typed: each section by its name, found by a name it had before too; and the Project
 *  page, with what moved onto it. What is in them it finds as Find a setting does (`foundPlaces`). */
export const settingsPlaces = (project: boolean): { place: SettingsPlace; name: string; also?: string[] }[] => [
  ...(project ? PAGE_PLACES : []),
  ...APP_SECTIONS.map(([place, name]) => ({ place, name, also: APP_OLD_NAMES[place] })),
]

const isSection = (place: string): place is AppSection => APP_SECTIONS.some(([key]) => key === place)

interface Props {
  /** The open chat's folder; none for a plain chat. */
  project: Project | null
  /** Whether this system can show a desktop notification at all. */
  desktopAvailable: boolean
  /** This month's spend against the budget, as last read. */
  spend?: Budget | null
  /** A place asked for, each time with a new count: Settings shows it. */
  picked?: { section: SettingsPlace; n: number }
  /** To another page: what is looked for here and is there. */
  onPage: (page: View) => void
  onClose: () => void
}

/** Each of the settings kept by endpoints of their own, once. */
const OWN: OwnPath[] = [...new Set(SETTINGS.flatMap(one => one.path ?? []))]

/** What is shown: a section or what a search finds, what of them is unfolded, and the row gone to. */
function useWhere(picked: Props['picked']) {
  // (It opens on its first section, as ⚙ and Ctrl+K's Settings do.)
  const [section, setSection] = useState<AppSection>('agents')
  const [words, setWords] = useState('')
  const [mine, setMine] = useState(false)
  const [open, setOpen] = useState<Partial<Record<AppSection, boolean>>>({})
  const [lit, setLit] = useState<{ key: string; n: number } | null>(null)
  const show = (at: AppSection) => {
    setSection(at)
    setWords('')
    setMine(false)
    setLit(null)
  }
  const unfold = (at: AppSection, on = true) => setOpen(was => ({ ...was, [at]: on }))
  const go = (key: string) => {
    const setting = SETTINGS.find(one => one.key === key)!
    show(setting.section)
    if (!setting.group) unfold(setting.section)
    setLit(was => ({ key, n: (was?.n ?? 0) + 1 }))
  }
  const place = (at: SettingsPlace) => {
    if (isPagePlace(at)) return
    const key = at.replace(/^set-/, '')
    if (key !== at && SETTINGS.some(one => one.key === key)) return go(key)
    const rare = at.replace(/^more-/, '')
    // (A place no longer there - "checks", gone in 0.2.0 - opens Settings at its top.)
    if (!isSection(rare)) return show('agents')
    show(rare)
    if (rare !== at) unfold(rare)
  }
  const [asked, setAsked] = useState<number | undefined>(undefined)
  if (picked && picked.n !== asked) {
    setAsked(picked.n)
    place(picked.section)
  }
  return { section, words, setWords, mine, setMine, open, unfold, lit, show, go, place, asked }
}

/** What KOLONİ's data takes, and the places its file tools never open; the first counted again as Your data is shown. */
function useData(shown: boolean) {
  const [storage, setStorage] = useState<Storage | null>(null)
  const [shared, setShared] = useState<Folders | null>(null)
  const [sharedError, setSharedError] = useState<string | null>(null)
  const count = useCallback(
    () =>
      void api.get<Storage>('/storage').then(
        read => setStorage(read),
        () => setStorage(null),
      ),
    [],
  )
  useEffect(count, [count, shown])
  useEffect(() => {
    api.get<Folders>('/folders').then(setShared, err => setSharedError(errorText(err)))
  }, [])
  return { storage, count, shared, sharedError }
}

/** The app's settings, read again where they were not: why they could not be. */
function useRead(there: boolean) {
  const [error, setError] = useState<string | null>(null)
  const read = useCallback(() => {
    setError(null)
    loadSettings().catch((err: unknown) => setError(errorText(err)))
  }, [])
  useEffect(() => {
    if (!there) read()
  }, [there, read])
  useEffect(() => {
    OWN.forEach(path => void readOwn(path))
    void loadModels()
  }, [])
  return { error, read }
}

/** What was just saved, with its Undo - until that is used, it is closed or the next one comes. */
function Toast() {
  const said = useSaves(s => s.said)
  // (Changed again since - here or on another page: there is nothing to take back.)
  const { values } = useValues()
  const back = said?.undo && values[said.undo.setting.key] === said.undo.left ? said.undo : undefined
  // (What the press began on: a field it leaves is saved, and said here, before the click comes.)
  const aimed = useRef(back)
  return (
    <div className={said ? 'memory-toast st-toast' : undefined}>
      {/* (An alert is heard as it comes: a note in the other's place would not be.) */}
      <span>
        <span role="status">{!said?.bad && said?.text}</span>
        {said?.bad && <span role="alert">{said.text}</span>}
      </span>
      {said && (
        <>
          {back && (
            <button
              type="button"
              onPointerDown={() => (aimed.current = back)}
              onClick={e => undo((e.detail && aimed.current) || back)}
            >
              Undo
            </button>
          )}
          <button type="button" aria-label="Close this note" onClick={() => useSaves.setState({ said: null })}>
            ×
          </button>
        </>
      )}
    </div>
  )
}

/** Not read: what is wrong, and another try. */
const Unread = ({ section, error, read }: { section: AppSection; error: string | null; read: () => void }) => (
  <section aria-label={nameOf(section)}>
    <Title name={nameOf(section)}>{error ? 'Nothing of it can be changed until it is read.' : 'Reading it…'}</Title>
    {error && (
      <div className="st-unread" role="alert">
        <span>The settings could not be read: {error}</span>
        <button type="button" className="btn" onClick={read}>
          Try again
        </button>
      </div>
    )}
  </section>
)

interface TopProps {
  where: ReturnType<typeof useWhere>
  /** How many are not their defaults. */
  yours: number
  onClose: () => void
}

const Top = ({ where: { words, setWords, mine, setMine }, yours, onClose }: TopProps) => (
  <div className="st-top">
    <h1>Settings</h1>
    <small>The same in every project and chat</small>
    <label className="st-find">
      <MagnifyingGlass size={16} aria-hidden />
      <input
        className="input"
        type="search"
        aria-label="Find a setting"
        placeholder="Find a setting"
        value={words}
        onChange={e => setWords(e.target.value)}
        onKeyDown={e => e.key === 'Escape' && setWords('')}
      />
    </label>
    <button type="button" className="btn" aria-pressed={mine} onClick={() => setMine(!mine)}>
      What I changed ({yours})
    </button>
    <button type="button" className="icon-btn" aria-label="Close settings" onClick={onClose}>
      <X size={14} />
    </button>
  </div>
)

/**
 * Settings (26 Dec 2026): the sections on the left, each with how it stands; its settings in the middle, each saved as
 * it is changed, with Undo; on the right a picture of what they do. The same in every project and chat: a chat keeps
 * only its own level, Before the work starts and model, and what belongs to one project is its Project page, in a
 * window of its own (`ProjectWindow`).
 */
export function Settings({ project, onClose, onPage, picked, desktopAvailable, spend = null }: Props) {
  const where = useWhere(picked)
  const { section, words, mine, lit, show, go, place, open, unfold } = where
  const { values, now } = useValues()
  const { error, read } = useRead(now.settings !== null)
  const { storage, count, shared, sharedError } = useData(section === 'data')
  const [hot, setHot] = useState<string | null>(null)
  const [secrets, setSecrets] = useState(false)
  const busy = useSaves(s => Object.values(s.going).some(Boolean))
  const page = useRef<HTMLElement>(null)
  const around = { desktop: desktopAvailable, spend }
  const query = words.trim()
  const looking = query !== '' || mine
  useFocus(page, where, picked)
  useAsked(go)
  useEffect(() => {
    forget()
    return forget
  }, [])

  const rows = { values, now, around, lit: lit?.key ?? null }
  // (Voice is this browser's, and Your data is read on its own: both are there without the server's settings.)
  const there = now.settings !== null || (!looking && (section === 'voice' || section === 'data'))
  const yours = yoursOf(values, now)
  const found = foundOf(query, mine, yours, rows, project !== null)
  const look = (target: EventTarget) =>
    setHot((target as HTMLElement).closest<HTMLElement>('[data-setting]')?.dataset.setting ?? null)

  function middle() {
    if (!there) return <Unread section={section} error={error} read={read} />
    if (looking)
      return (
        <Found
          {...rows}
          {...found}
          words={query}
          mine={mine}
          onGo={to => goTo(to, onPage, at => (isPagePlace(at) ? useApp.getState().askSettings(at) : place(at)))}
        />
      )
    const folded = { open: !!open[section], onOpen: (on: boolean) => unfold(section, on) }
    return section === 'data' ? (
      <DataBody
        storage={storage}
        onStorage={count}
        shared={shared}
        sharedError={sharedError}
        secrets={secrets}
        onSecrets={setSecrets}
        {...folded}
      />
    ) : (
      <SectionBody key={section} {...rows} section={section} projectId={project?.id ?? null} {...folded} />
    )
  }

  return (
    <section className="st-page" aria-label="Settings" aria-busy={busy} ref={page}>
      {/* (The honey of every full cell of the page.) */}
      <svg width="0" height="0" className="st-defs" aria-hidden="true">
        <linearGradient id="st-honey" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" />
          <stop offset="1" />
        </linearGradient>
      </svg>
      <Top where={where} yours={yours.length} onClose={onClose} />
      <div className="st-grid">
        <Nav
          section={looking ? null : section}
          onSection={at => {
            show(at)
            page.current?.scrollTo?.(0, 0)
          }}
          short={at => shortOf(at, { values, now, around, storage })}
          project={project?.name ?? null}
        />
        <div className="st-middle" onPointerOver={e => look(e.target)} onFocus={e => look(e.target)}>
          {middle()}
          {/* (Here, not after the picture: from the last row it is the next Tab.) */}
          <Toast />
        </div>
        {there && (
          <Picture
            section={found.best.find(one => one.setting)?.setting?.section ?? section}
            {...rows}
            go={go}
            hot={hot}
            storage={storage}
            secrets={secrets}
          />
        )}
      </div>
    </section>
  )
}

/** What a search finds, or What I changed lists - of it, what has the words. */
function foundOf(query: string, mine: boolean, yours: Setting[], rows: Read, project: boolean) {
  const all: { best: Thing[]; rest: Thing[] } = { best: mine ? yours.map(setting => ({ setting })) : [], rest: [] }
  return query ? search(query, rows, { project, among: mine ? yours : undefined }) : all
}

/** A place asked for (a link, Ctrl+K): the focus goes to its heading - not under the Project page's window; a setting
 *  gone to: to its control. */
function useFocus(
  page: { current: HTMLElement | null },
  { asked, lit }: ReturnType<typeof useWhere>,
  picked: Props['picked'],
) {
  const ofPage = picked !== undefined && isPagePlace(picked.section)
  useEffect(() => {
    if (asked === undefined || ofPage) return
    page.current?.querySelector<HTMLElement>('.st-middle h2')?.focus({ preventScroll: true })
  }, [asked, ofPage, page])
  useEffect(() => {
    if (lit) focusRow(lit.key)
  }, [lit])
}

/** Full access asked for from where its row is not shown (an Undo): the page goes to it, where it is asked. */
function useAsked(go: (key: string) => void) {
  const asking = useSaves(s => s.asking)
  const seen = useRef(asking)
  useEffect(() => {
    if (asking && asking !== seen.current && !document.getElementById(rowId(asking.setting.key))) go(asking.setting.key)
    seen.current = asking
  })
}
