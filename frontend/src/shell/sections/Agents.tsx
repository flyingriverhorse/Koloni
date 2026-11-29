
import type { AppSettings, AppSettingsPatch } from '../../api/types'
import { useApp } from '../../state/store'
import { GUIDE } from '../guide'
import { Hint } from '../Hint'
import { OwnCommands } from '../OwnCommands'
import { fromOf, Legend, Marked, More, noSubmit, part, Row, Said, useField } from './part'
import { agentsSaid, times } from './said'
import { USUAL } from './usual'

/** Who changes the files (K-devret): every chat's, the app's (0.1.11). */
export const LEAD_WORK: [value: AppSettings['lead_work'], label: string, note: string][] = [
  [
    'delegates',
    'Orchestrator delegates the work',
    'The Orchestrator plans, asks and checks; sub-agents change the files.',
  ],
  [
    'decides',
    'Orchestrator decides',
    'A small change (one or two files, a few lines) it makes itself, asking as usual; bigger work goes to a sub-agent.',
  ],
  ['itself', 'Orchestrator does it itself', 'It changes the files itself, and may still hand a part to a sub-agent.'],
]

/** While you're away (K-vekil-karar): what waits for you, and what the Orchestrator may answer. */
export const WHEN_AWAY: [value: AppSettings['when_away'], label: string][] = [
  ['waits', 'Everything waits for you'],
  ['lead', 'The Orchestrator answers what it safely can'],
]

export const OPENING: [value: AppSettings['spawn_approval'], label: string][] = [
  ['auto', 'Ask when it matters'],
  ['always', 'Always ask'],
  ['never', 'Never ask'],
]

/** The Scout at a turn's end (6 Nov): who it is and what it costs, in sight; the rest behind ⓘ. */
const SUGGEST_SHOWN =
  'The Scout looks for what is left after each turn that did something (changed a file, ran a command, handed work on or had a step fail): one small model request, on your plan or your bill; Usage shows it under that model. At Full auto the Orchestrator’s model decides them with one more.'
const SUGGEST_REST =
  'The first model of the tier you choose is sent what was said in the turn, the files it changed and the steps that failed, with the secrets KOLONİ knows masked, and the open tasks’ titles. It proposes at most three follow-up tasks, each from words of the turn; they wait on the To-do list for your Add, Edit or Reject. An added task runs once you tick it and give it to a chat (Do in chat). After a turn of a To-do story - one of its tasks’ or yours in its topic - they go into that story while it is open, one from a step that failed as a bug. Proposals made while you’re away always wait for you; discussions get none.'
const SUGGEST_TIERS: [value: AppSettings['suggest_tier'], label: string][] = [
  ['fast', 'Fast tier'],
  ['balanced', 'Balanced tier'],
  ['strongest', 'Strongest tier'],
]

/**
 * The app › How agents work (0.1.11: every project's and chat's; This project's in 0.1.10): who changes the files and
 * the follow-up tasks after a turn; under More, your slash commands - where the open chat has a folder (a command is kept
 * for it, or for every project). `more`: asked open (Ctrl+K's "Slash commands"), each time with a new count.
 */
export function useAgents(settings: AppSettings, projectId: string | null, more?: number) {
  const [leadWork, setLeadWork] = useField(settings.lead_work)
  const [suggest, setSuggest] = useField(settings.suggest_tasks)
  const [suggestTier, setSuggestTier] = useField(settings.suggest_tier)
  // (Set here: what is saved - this project's own commands, not every project's.)
  const commands = useApp(s => s.ownCommands).filter(one => one.project_id === projectId).length
  const patch: AppSettingsPatch = {
    ...(leadWork !== settings.lead_work && { lead_work: leadWork }),
    ...(suggest !== settings.suggest_tasks && { suggest_tasks: suggest }),
    ...(suggestTier !== settings.suggest_tier && { suggest_tier: suggestTier }),
  }
  const now = { lead_work: leadWork, suggest_tasks: suggest, suggest_tier: suggestTier }
  return part(
    patch,
    true,
    <>
      <Said title="How agents work">{agentsSaid(now)}</Said>
      <p className="choice-note">Every chat follows these, in every project, the ones made before too.</p>
      <Row
        label="Who changes the files"
        htmlFor="lead-work"
        doc={GUIDE.settingsAgents}
        why={LEAD_WORK.map(([, label, note]) => `${label}: ${note}`).join(' ')}
        from={fromOf(leadWork, settings.lead_work, USUAL.lead_work)}
      >
        <select
          id="lead-work"
          className="input"
          value={leadWork}
          onChange={e => setLeadWork(e.target.value as AppSettings['lead_work'])}
        >
          {LEAD_WORK.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </Row>
      <Marked from={fromOf(suggest, settings.suggest_tasks, USUAL.suggest_tasks)}>
        <label className="choice">
          <input type="checkbox" checked={suggest} onChange={e => setSuggest(e.target.checked)} />
          <span>
            Suggest follow-up tasks after each turn
            <span className="choice-note">
              {SUGGEST_SHOWN} <Hint doc={GUIDE.todoProposals}>{SUGGEST_REST}</Hint>
            </span>
          </span>
        </label>
      </Marked>
      {suggest && (
        <Row
          label="Follow-up tasks from"
          htmlFor="suggest-tier"
          from={fromOf(suggestTier, settings.suggest_tier, USUAL.suggest_tier)}
        >
          <select
            id="suggest-tier"
            className="input"
            value={suggestTier}
            onChange={e => setSuggestTier(e.target.value as AppSettings['suggest_tier'])}
          >
            {SUGGEST_TIERS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Row>
      )}
      {projectId && (
        <More count={1} set={commands ? [times(commands, 'slash command')] : []} asked={more}>
          {/* (Saved command by command: Enter in its fields sends nothing of the section's Save.
              shortcut: a command half written there is dropped when another section is chosen (no "not saved" mark);
              keep it mounted if that bites.) */}
          <div role="presentation" onKeyDown={noSubmit}>
            <OwnCommands projectId={projectId} />
          </div>
        </More>
      )}
      <Legend />
    </>,
  )
}
