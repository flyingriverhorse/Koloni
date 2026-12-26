import type { ReactNode } from 'react'
import { OwnCommands } from '../OwnCommands'
import { APP_SECTIONS, type AppSection, nameOf } from '../sectionNames'
import { VoiceModels, WHERE } from '../../voice/Models'
import { Fold } from './Fold'
import { SETTINGS } from './list'
import { type RowProps, SettingRow } from './SettingRow'
import { useSaves, wrongOf } from './saves'
import { type Setting, wordOf } from './setting'
import { times } from '../sections/said'
import { hasWords, isYours } from './values'
import { SENTENCES } from './words'

export interface BodyProps extends Omit<RowProps, 'setting' | 'lit'> {
  /** The setting gone to: lit for a moment. */
  lit: string | null
}

export const Title = ({ name, children }: { name: string; children: ReactNode }) => (
  <>
    <h2 tabIndex={-1}>{name}</h2>
    <p className="st-sentence">{children}</p>
  </>
)

function Card({ title, settings, lit, ...rest }: BodyProps & { title?: string; settings: Setting[] }) {
  if (!settings.length) return null
  return (
    <div className="st-card">
      {title && <h3>{title}</h3>}
      {settings.map(one => (
        <SettingRow key={one.key} setting={one} lit={lit === one.key} {...rest} />
      ))}
    </div>
  )
}

/** What a section holds, not yet its rarely needed ones, card by card. */
function Cards({ settings, ...rest }: BodyProps & { settings: Setting[] }) {
  const groups = [...new Set(settings.map(one => one.group))]
  return groups.map(group => (
    <Card key={group} title={group} settings={settings.filter(one => one.group === group)} {...rest} />
  ))
}

const Needs = () => (
  <section className="st-card" aria-label="What it needs">
    <h3>What it needs</h3>
    <p>{WHERE}</p>
    <VoiceModels />
  </section>
)

/** The settings of a section few need: folded, what of them is yours said on its button - and open while something in
 *  one is not saved. */
function Rare({
  settings,
  open,
  onOpen,
  projectId,
  ...rest
}: BodyProps & { settings: Setting[]; open: boolean; onOpen: (open: boolean) => void; projectId: string | null }) {
  const wrong = useSaves(s => settings.some(one => s.failed[one.key] || wrongOf(one, s.typed[one.key]) !== null))
  const yours = settings
    .filter(one => isYours(one, rest.values))
    .map(one => `${one.name}, ${wordOf(one, rest.values[one.key], rest.now)}`)
  return (
    <Fold
      label={`Rarely needed (${settings.length + (projectId ? 1 : 0)})`}
      yours={yours.join('; ')}
      open={open || wrong}
      onOpen={onOpen}
    >
      <Card settings={settings} {...rest} />
      {projectId && (
        <section className="st-card st-commands" aria-label="Slash commands">
          <OwnCommands projectId={projectId} />
        </section>
      )}
    </Fold>
  )
}

/** A section: its settings in cards, then those few need. */
export function SectionBody({
  section,
  open,
  onOpen,
  projectId,
  ...rest
}: BodyProps & {
  section: AppSection
  open: boolean
  onOpen: (open: boolean) => void
  /** The open chat's folder: its slash commands; none for a plain chat. */
  projectId: string | null
}) {
  const settings = SETTINGS.filter(one => one.section === section && !one.hidden?.(rest.now))
  const rare = settings.filter(one => !one.group)
  return (
    <section aria-label={nameOf(section)}>
      <Title name={nameOf(section)}>{SENTENCES[section]}</Title>
      {section === 'voice' && <Needs />}
      <Cards settings={settings.filter(one => one.group)} {...rest} />
      {rare.length > 0 && (
        <Rare
          settings={rare}
          open={open}
          onOpen={onOpen}
          projectId={section === 'agents' ? projectId : null}
          {...rest}
        />
      )}
    </section>
  )
}

/** What of Settings is no single setting, and where it is: found by its name and these words. */
const PARTS: { section: AppSection; name: string; words: string; rare?: boolean }[] = [
  { section: 'data', name: 'Export everything', words: 'backup zip save secrets keys' },
  { section: 'data', name: 'Restore from a file', words: 'backup import zip' },
  { section: 'data', name: 'The link to KOLONİ', words: 'key browser copy new address' },
  { section: 'data', name: 'Work kept for your word', words: 'copies discard' },
  { section: 'data', name: 'Always blocked', words: 'places never open secret folders', rare: true },
  { section: 'agents', name: 'Slash commands', words: 'own / menu', rare: true },
  { section: 'voice', name: 'What it needs', words: 'download model reads aloud writes down' },
]

const ELSEWHERE =
  'A provider’s own settings are on Models, a role’s on Agents, a project’s on its Project page (the cell at the end of the list, or ⚙ beside the folder button).'

/** The settings with these words, by section - or those that are not their defaults. They are changed right here. */
export function Found({
  found,
  words,
  mine,
  project,
  onOpenPart,
  ...rest
}: BodyProps & {
  found: Setting[]
  words: string
  mine: boolean
  project: boolean
  onOpenPart: (section: AppSection, rare: boolean) => void
}) {
  const parts = mine
    ? []
    : PARTS.filter(
        one =>
          hasWords(`${one.name} ${one.words} ${nameOf(one.section)}`, words) &&
          (project || one.name !== 'Slash commands'),
      )
  const count = found.length + parts.length
  return (
    <section aria-label={mine ? 'What I changed' : 'Found settings'}>
      <Title name={titleOf(count, words, mine)}>{sentenceOf(count, words, mine)}</Title>
      {APP_SECTIONS.map(([key, name]) => (
        <Card key={key} title={name} settings={found.filter(one => one.section === key)} {...rest} />
      ))}
      {parts.length > 0 && (
        <div className="st-card">
          {parts.map(one => (
            <div key={one.name} className="st-row st-row-line">
              <div>
                <div className="st-name">{one.name}</div>
                <p>In {nameOf(one.section)}</p>
              </div>
              <div className="st-control">
                <button
                  type="button"
                  className="btn btn-small"
                  aria-label={`Open ${one.name}`}
                  onClick={() => onOpenPart(one.section, !!one.rare)}
                >
                  Open
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}

function titleOf(count: number, words: string, mine: boolean) {
  if (mine) return count ? `${times(count, 'setting')} you changed` : 'You changed nothing here'
  return count ? times(count, 'setting') : `Nothing is called “${words}”`
}

function sentenceOf(count: number, words: string, mine: boolean) {
  if (!mine) return `${count ? 'You can change them here.' : 'Try another word.'} ${ELSEWHERE}`
  if (count) return 'The rest is as KOLONİ comes. “Back to” puts one as it was.'
  return words ? 'No setting of yours has this word.' : 'Every setting is as KOLONİ comes.'
}
