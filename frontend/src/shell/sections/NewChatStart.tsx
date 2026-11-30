import { type ReactNode, useId } from 'react'
import type { AppSettings, AppSettingsPatch, PermissionMode, Provider } from '../../api/types'
import { LEVELS, NO_CHECKS_AT_FULL_AUTO, PLAN_FIRST, RUNS_UNASKED } from '../../chat/levels'
import { AUTO_COSTS, AUTO_OVERRIDES, AUTO_REST, nowOf, runsOn } from '../../models/ModelPicker'
import { useApp } from '../../state/store'
import { GUIDE } from '../guide'
import { Hint } from '../Hint'
import { modelName } from '../modelName'
import { fromOf, Marked, Row, useField } from './part'
import { USUAL } from './usual'

/** A choice's value in the Model list: its provider and its model ('': the provider's default). */
export const keyOf = (provider: string, model: string | null) => `${provider}\n${model ?? ''}`

/** A Model list value as (provider, model); '' is the Models page's first: neither. */
function split(value: string): [provider: string | null, model: string | null] {
  if (!value) return [null, null]
  const [provider, model] = value.split('\n')
  return [provider, model || null]
}

/** What is saved, as a Model list value. */
const chosenOf = (settings: AppSettings) =>
  settings.new_chat_provider_id ? keyOf(settings.new_chat_provider_id, settings.new_chat_model_id) : ''

/** Switched on, and of a kind KOLONİ still runs (`off_why`). */
const on = (p: Provider) => p.enabled !== false && !p.off_why

/** Whether a new chat may start on it now - as the server's `app.llm.providers.allowed` holds the model its first
 *  message names (`runsOn`): the provider there and on; that model not a row switched off, and with "Only these models"
 *  one of the list; with no model at all, not every row switched off, nor an Anthropic provider (`new_chat`). */
export function usable(providers: Provider[], providerId: string, modelId: string | null): boolean {
  const p = providers.find(one => one.id === providerId)
  if (!p || !on(p)) return false
  const model = modelId || runsOn(p)
  if (!model)
    return p.kind !== 'anthropic' && !p.only_listed && (!p.models.length || p.models.some(m => m.enabled !== false))
  const row = p.models.find(m => m.name === model)
  return row ? row.enabled !== false : !p.only_listed
}

/** Each switched-on provider in the Models page's order: its default, then each model of its list that is on. */
export function newChatModels(providers: Provider[]): [value: string, label: string][] {
  return providers.filter(on).flatMap(p => {
    const runs = runsOn(p)
    const own: [string, string][] = usable(providers, p.id, null)
      ? [[keyOf(p.id, null), runs ? `${p.name} · ${modelName(runs)}` : `${p.name}’s own default`]]
      : []
    const listed = p.models.filter(m => m.enabled !== false && m.name !== p.default_model)
    return [...own, ...listed.map((m): [string, string] => [keyOf(p.id, m.name), `${p.name} · ${modelName(m.name)}`])]
  })
}

/** The name a choice goes by where the list does not hold it: its model, else its provider's default. */
function nameOf(providers: Provider[], providerId: string, modelId: string | null) {
  return modelId ?? `${providers.find(p => p.id === providerId)?.name ?? 'A provider gone since'}’s own default`
}

/** The model a new chat starts on, in words - null where that is the Models page's first (nothing chosen, or a choice
 *  that cannot be used now). */
function modelSaid(providers: Provider[], value: string): string | null {
  const [providerId, modelId] = split(value)
  if (!providerId || !usable(providers, providerId, modelId)) return null
  return newChatModels(providers).find(([key]) => key === value)?.[1] ?? nameOf(providers, providerId, modelId)
}

interface Start {
  mode: PermissionMode
  planFirst: boolean
  /** A Model list value. */
  model: string
  auto: boolean
}

/** The section sentence's part: "A new chat starts at Auto-edit files, planning first, on Second · big, its
 *  Orchestrator’s model chosen for each message." */
export function newChatSaid(start: { mode: PermissionMode; planFirst: boolean; model: string | null; auto: boolean }) {
  const parts = [
    `A new chat starts at ${LEVELS[start.mode].name}`,
    start.planFirst && 'planning first',
    start.model && `on ${start.model}`,
    start.auto && 'its Orchestrator’s model chosen for each message',
  ]
  return `${parts.filter(Boolean).join(', ')}.`
}

/** What the group's Save sends: each that is not what is saved; the model as its provider and name together. */
function patchOf(settings: AppSettings, now: Start): AppSettingsPatch {
  const [provider, model] = split(now.model)
  return {
    ...(now.mode !== settings.new_chat_mode && { new_chat_mode: now.mode }),
    ...(now.planFirst !== settings.new_chat_plan_first && { new_chat_plan_first: now.planFirst }),
    ...(now.model !== chosenOf(settings) && { new_chat_provider_id: provider, new_chat_model_id: model }),
    ...(now.auto !== settings.new_chat_lead_auto && { new_chat_lead_auto: now.auto }),
  }
}

const MODE_WHY =
  'The level every chat you start begins at; a chat’s own is under its message box, and changing it there changes only that chat. A chat KOLONİ opens itself - To-do’s Do in chat and Plan it in a chat - starts at Ask before changes; a job while you’re away takes the level of the chat you went away from. Chats made before keep theirs.'

/** The level; at Full auto, that commands run unasked - and, where After a change is Nothing, what the level menu says
 *  then (`LevelMenu`'s checks row). */
function ModeRow({
  mode,
  saved,
  unchecked,
  onChange,
}: {
  mode: PermissionMode
  saved: PermissionMode
  unchecked: boolean
  onChange: (mode: PermissionMode) => void
}) {
  return (
    <Row
      label="Permission level"
      htmlFor="new-chat-mode"
      doc={GUIDE.newChat}
      why={MODE_WHY}
      warn={
        mode === 'full_auto' && (
          <>
            <span className="choice-note level-warn">{RUNS_UNASKED} In every chat you start.</span>
            {unchecked && <span className="choice-note level-warn">{NO_CHECKS_AT_FULL_AUTO}</span>}
          </>
        )
      }
      from={fromOf(mode, saved, USUAL.new_chat_mode)}
    >
      <select
        id="new-chat-mode"
        className="input"
        value={mode}
        onChange={e => onChange(e.target.value as PermissionMode)}
      >
        {(Object.keys(LEVELS) as PermissionMode[]).map(key => (
          <option key={key} value={key}>
            {LEVELS[key].name}
          </option>
        ))}
      </select>
      <span className="choice-note">{LEVELS[mode].says}</span>
    </Row>
  )
}

/** Model: the Models page's first (as it is now), each choice a new chat may start on - and the one saved where the list
 *  does not hold it, saying so where it cannot be used now. */
function ModelRow({ value, saved, onChange }: { value: string; saved: string; onChange: (value: string) => void }) {
  const providers = useApp(s => s.providers)
  const listed = newChatModels(providers)
  const [providerId, modelId] = split(value)
  const stale = providerId !== null && !usable(providers, providerId, modelId)
  const name = providerId ? nameOf(providers, providerId, modelId) : ''
  return (
    <Row
      label="Model"
      htmlFor="new-chat-model"
      doc={GUIDE.newChat}
      warn={
        stale && (
          <span className="choice-note">
            Your choice, {name}, cannot be used now - its provider is gone or switched off, the model is switched off,
            or the provider does not run with it - so a new chat starts on the Models page’s first.
          </span>
        )
      }
      from={fromOf(value, saved, '')}
    >
      <select id="new-chat-model" className="input" value={value} onChange={e => onChange(e.target.value)}>
        <option value="">Models page’s first (now: {nowOf(providers, null, null, false).rest})</option>
        {listed.map(([key, label]) => (
          <option key={key} value={key}>
            {label}
          </option>
        ))}
        {value && !listed.some(([key]) => key === value) && (
          <option value={value}>{stale ? `${name} (cannot be used now)` : name}</option>
        )}
      </select>
    </Row>
  )
}

/**
 * Settings › How agents work's group (Settings in one place, slice 4): the level, Plan first, model and "Orchestrator
 * model: automatic" every chat you start begins with (`app.db.models.new_chat`) - its fields (`part.useField`, so the
 * event every chat is told moves an untouched one), what its Save sends, its rows, its sentence.
 */
export function useNewChatStart(settings: AppSettings): { patch: AppSettingsPatch; view: ReactNode; said: string } {
  const providers = useApp(s => s.providers)
  const [mode, setMode] = useField(settings.new_chat_mode)
  const [planFirst, setPlanFirst] = useField(settings.new_chat_plan_first)
  const [model, setModel] = useField(chosenOf(settings))
  const [auto, setAuto] = useField(settings.new_chat_lead_auto)
  const id = useId()
  const view = (
    <>
      <h3 id={id}>A new chat starts with</h3>
      <p className="choice-note">
        Only chats you start from now on. A chat made before keeps its own level, Plan first and model - change those
        under its message box.
      </p>
      <div role="group" aria-labelledby={id} className="set-sub">
        <ModeRow
          mode={mode}
          saved={settings.new_chat_mode}
          unchecked={settings.after_change === 'nothing'}
          onChange={setMode}
        />
        <Marked from={fromOf(planFirst, settings.new_chat_plan_first, USUAL.new_chat_plan_first)}>
          <label className="choice">
            <input type="checkbox" checked={planFirst} onChange={e => setPlanFirst(e.target.checked)} />
            <span>
              Plan first<span className="choice-note">{PLAN_FIRST}</span>
            </span>
          </label>
        </Marked>
        <ModelRow value={model} saved={chosenOf(settings)} onChange={setModel} />
        <Marked from={fromOf(auto, settings.new_chat_lead_auto, USUAL.new_chat_lead_auto)}>
          <label className="choice">
            <input
              type="checkbox"
              aria-label={`Orchestrator model: automatic ${AUTO_COSTS} ${AUTO_OVERRIDES} ${AUTO_REST}`}
              checked={auto}
              onChange={e => setAuto(e.target.checked)}
            />
            <span>
              Orchestrator model: automatic
              <span className="choice-note">
                {AUTO_COSTS} {AUTO_OVERRIDES} <Hint doc={GUIDE.autoModel}>{AUTO_REST}</Hint>
              </span>
            </span>
          </label>
        </Marked>
      </div>
    </>
  )
  const said = newChatSaid({ mode, planFirst, model: modelSaid(providers, model), auto })
  return { patch: patchOf(settings, { mode, planFirst, model, auto }), view, said }
}
