import type { AppSettings, AppSettingsPatch } from '../../api/types'
import { useApp } from '../../state/store'
import { OwnCommands } from '../OwnCommands'
import { useAdvisorModel } from './AdvisorModel'
import { type AppRows, useExperimental, WholeRow } from './AppRows'
import { useCheckKinds } from './CheckKinds'
import { useFromWords } from './FromWords'
import { useNewChatStart } from './NewChatStart'
import { Legend, More, noSubmit, part, Said } from './part'
import { agentsSaid, times } from './said'

/** While you're away (K-vekil-karar): whether a sub-agent to open waits for you, or the Orchestrator may answer it
 *  (an agent's question it answers at once either way, an Orchestrator on a CLI only with the second). */
export const WHEN_AWAY: [value: AppSettings['when_away'], label: string][] = [
  ['waits', 'A sub-agent to open waits for you'],
  ['lead', 'The Orchestrator answers what it safely can'],
]

export const OPENING: [value: AppSettings['spawn_approval'], label: string][] = [
  ['auto', 'Ask when it matters'],
  ['always', 'Always ask'],
  ['never', 'Never ask'],
]

/**
 * Settings › How agents work (0.1.11: every project's and chat's; This project's in 0.1.10, Answer in and the rest of
 * its More The app's Agents): the language agents write in, what a new chat starts with
 * (`useNewChatStart`);
 * under More, when a long context is summarised, which kinds of work run_checks checks (When the work is done › More
 * before 0.2.0), the Advisor model, preferences from your words, experimental features and your slash commands - where the open chat has a folder (a command is kept for it, or for every project). `rows`:
 * the page's rows kept by their own endpoints (`useAppRows`). `more`: asked open (Ctrl+K's "Slash commands"), each time
 * with a new count.
 */
export function useAgents(settings: AppSettings, rows: AppRows, projectId: string | null, more?: number) {
  const { answerIn, compaction, advisorAsks } = rows
  const advisor = useAdvisorModel()
  const fromWords = useFromWords()
  const experimental = useExperimental()
  const start = useNewChatStart(settings)
  const kinds = useCheckKinds(settings)
  // (Yours: what is saved - this project's own commands, not every project's.)
  const commands = useApp(s => s.ownCommands).filter(one => one.project_id === projectId).length
  const patch: AppSettingsPatch = {
    ...start.patch,
    ...kinds.patch,
  }
  const now = { answer_in: answerIn.now }
  const yours = [
    compaction.set,
    kinds.set ? 'Check by kind of work' : null,
    advisor.set,
    advisorAsks.set,
    fromWords.set,
    experimental.set,
  ]
  if (projectId && commands) yours.push(times(commands, 'slash command'))
  return part(
    patch,
    true,
    <>
      <Said title="How agents work">
        {agentsSaid(now)} {start.said}
      </Said>
      <p className="choice-note">
        Every chat follows these, the ones made before too - except A new chat starts with, below.
      </p>
      <p className="choice-note">
        Whether the Orchestrator changes files is its Tools tiles, as for any role (Agents page): as it comes it does
        small jobs itself and hands the rest on; untick its write tiles to have it hand every change on (with Run
        commands still on, a command of its own can change files).
      </p>
      {answerIn.row}
      {start.view}
      <More
        count={projectId ? 7 : 6}
        set={yours.filter((one): one is string => one !== null)}
        bad={compaction.bad}
        asked={more}
      >
        <WholeRow setting={compaction} />
        {kinds.view}
        {/* (Each kept as it is changed, or saved command by command: Enter in their fields sends nothing of the
            section's Save. shortcut: a slash command half written there is dropped when another section is chosen (no
            "not saved" mark); keep it mounted if that bites.) */}
        <div role="presentation" onKeyDown={noSubmit}>
          {advisor.view}
        </div>
        <WholeRow setting={advisorAsks} />
        <div role="presentation" onKeyDown={noSubmit}>
          {fromWords.view}
          {experimental.view}
          {projectId && <OwnCommands projectId={projectId} />}
        </div>
      </More>
      <Legend />
    </>,
    { others: [answerIn.other, compaction.other, advisorAsks.other] },
  )
}
