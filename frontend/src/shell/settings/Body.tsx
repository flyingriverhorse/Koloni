import { type ReactNode, useState } from 'react'
import { OwnCommands } from '../OwnCommands'
import { APP_SECTIONS, type AppSection, nameOf } from '../sectionNames'
import { VoiceModels, WHERE } from '../../voice/Models'
import { Fold } from './Fold'
import { SETTINGS } from './list'
import type { Elsewhere, Thing } from './search'
import { type RowProps, SettingRow } from './SettingRow'
import { useSaves, wrongOf } from './saves'
import { type Setting, wordOf } from './setting'
import { times } from '../sections/said'
import { isYours } from './values'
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

/** What is no setting here, each with where it is and the way there. */
const Elsewheres = ({ those, onGo }: { those: Elsewhere[]; onGo: (to: Elsewhere['to']) => void }) => (
  <div className="st-card">
    {those.map(({ name, on, says, to }) => {
      const go = `Go to ${to === 'theme' ? 'the button' : on}`
      return (
        <div key={name} className="st-row st-row-line">
          <div>
            <div className="st-name">{name}</div>
            <p>{says}</p>
          </div>
          <div className="st-control">
            <button type="button" className="btn btn-small" aria-label={`${go}: ${name}`} onClick={() => onGo(to)}>
              {go}
            </button>
          </div>
        </div>
      )
    })}
  </div>
)

type Going = { onGo: (to: Elsewhere['to']) => void }

/** What is found, a card for each section: first the one with the best of it. */
function Things({ things, onGo, ...rest }: BodyProps & Going & { things: Thing[] }) {
  const groups = [...new Set(things.map(one => one.setting?.section))]
  return groups.map(group =>
    group ? (
      <Card
        key={group}
        title={nameOf(group)}
        settings={things.flatMap(({ setting }) => (setting?.section === group ? [setting] : []))}
        {...rest}
      />
    ) : (
      <Elsewheres key="elsewhere" those={things.flatMap(({ elsewhere }) => elsewhere ?? [])} onGo={onGo} />
    ),
  )
}

/** The sections, each with what it is about: where nothing is found. */
const Sections = ({ onGo }: Going) => (
  <Elsewheres
    those={APP_SECTIONS.map(([to, name]) => ({ name, on: name, says: SENTENCES[to], find: '', to }))}
    onGo={onGo}
  />
)

/** What is found - settings, changed right here, and the way to what is elsewhere - or the settings that are not their
 *  defaults. */
export function Found({
  best,
  rest: fewer,
  words,
  mine,
  ...rest
}: BodyProps & Going & { best: Thing[]; rest: Thing[]; words: string; mine: boolean }) {
  const [all, setAll] = useState(false)
  const settings = best.filter(one => one.setting).length
  return (
    <section aria-label={mine ? 'What I changed' : 'Found settings'}>
      <Title name={mine ? mineOf(settings) : titleOf(best.length, settings, words)}>
        {mine ? mineSaid(settings, words) : foundSaid(best.length, settings)}
      </Title>
      <Things things={best} {...rest} />
      {fewer.length > 0 && (
        <Fold label={`With fewer of the words (${fewer.length})`} open={all} onOpen={setAll}>
          <Things things={fewer} {...rest} />
        </Fold>
      )}
      {!mine && !best.length && <Sections onGo={rest.onGo} />}
    </section>
  )
}

const mineOf = (count: number) => (count ? `${times(count, 'setting')} you changed` : 'You changed nothing here')

function mineSaid(count: number, words: string) {
  if (count) return 'The rest is as KOLONİ comes. “Back to” puts one as it was.'
  return words ? 'No setting of yours has this word.' : 'Every setting is as KOLONİ comes.'
}

function titleOf(found: number, settings: number, words: string) {
  if (settings) return times(settings, 'setting')
  return found ? 'It is not a setting here' : `Nothing is found for “${words}”`
}

function foundSaid(found: number, settings: number) {
  if (settings) return 'You can change them here.'
  return found ? 'Here is where it is.' : 'Try another word, or look in a section.'
}
