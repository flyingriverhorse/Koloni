import { type ReactNode, useId } from 'react'
import type { AppSettings, AppSettingsPatch, PermissionMode, Provider } from '../../api/types'
import {
  confirmFullAccess,
  ELEVATED_SAID,
  FULL_ACCESS_CONFIRM,
  fullAccessConfirmed,
  LEVELS,
  PLAN_FIRST,
  type PlanFirst,
  RUNS_UNASKED,
} from '../../chat/levels'
import { nowOf, runsOn } from '../../models/ModelPicker'
import { useSettings } from '../../state/settings'
import { useApp } from '../../state/store'
import { useConfirm } from '../Confirm'
import { GUIDE } from '../guide'
import { modelName } from '../modelName'
import { fromOf, Row, useField } from './part'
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
  planFirst: PlanFirst
  /** A Model list value. */
  model: string
}

/** The section sentence's part: "A new chat starts at Full auto, planning first, on Second · big." */
export function newChatSaid(start: { mode: PermissionMode; planFirst: PlanFirst; model: string | null }) {
  const parts = [
    `A new chat starts at ${LEVELS[start.mode].name}`,
    start.planFirst === 'plan' && 'planning first',
    start.planFirst === 'spec' && 'with a spec and a plan first',
    start.model && `on ${start.model}`,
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
  }
}

const MODE_WHY =
  'The level every chat you start begins at; a chat’s own is under its message box, and changing it there changes only that chat. A Native provider’s own level (Models page) goes first for a chat on its model. A chat KOLONİ opens itself - Plan it in a chat, a request from anywhere but this page - starts at Full auto. A chat that was at Auto-edit files, gone in 0.2.1, is at Full auto now.'

/** The level; at Full auto and Full access, that commands run unasked - Full access the first time with its confirm, and
 *  not offered where KOLONİ runs elevated. */
function ModeRow({
  mode,
  saved,
  onChange,
}: {
  mode: PermissionMode
  saved: PermissionMode
  onChange: (mode: PermissionMode) => void
}) {
  const elevated = useSettings(s => s.settings?.elevated ?? false)
  const confirm = useConfirm()
  const pick = (next: PermissionMode) =>
    next === 'full_access' && !fullAccessConfirmed()
      ? confirm.ask(
          FULL_ACCESS_CONFIRM,
          'Use Full access',
          () => {
            confirmFullAccess()
            onChange(next)
          },
          'Keep Full auto',
        )
      : onChange(next)
  return (
    <Row
      label="Permission level"
      htmlFor="new-chat-mode"
      doc={GUIDE.newChat}
      why={MODE_WHY}
      warn={<span className="choice-note level-warn">{RUNS_UNASKED} In every chat you start.</span>}
      from={fromOf(mode, saved, USUAL.new_chat_mode)}
    >
      <select id="new-chat-mode" className="input" value={mode} onChange={e => pick(e.target.value as PermissionMode)}>
        {(Object.keys(LEVELS) as PermissionMode[]).map(key => (
          <option key={key} value={key} disabled={elevated && key === 'full_access' && key !== mode}>
            {LEVELS[key].name}
          </option>
        ))}
      </select>
      <span className="choice-note">{elevated ? `Full access: ${ELEVATED_SAID}` : LEVELS[mode].says}</span>
      {confirm.shown()}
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
        <option value="">Models page’s first (now: {nowOf(providers, null, null).rest})</option>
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
 * Settings › How agents work's group (Settings in one place, slice 4): the level, Plan first and model every chat
 * you start begins with (`app.db.models.new_chat`) - its fields (`part.useField`, so the
 * event every chat is told moves an untouched one), what its Save sends, its rows, its sentence.
 */
export function useNewChatStart(settings: AppSettings): { patch: AppSettingsPatch; view: ReactNode; said: string } {
  const providers = useApp(s => s.providers)
  const [mode, setMode] = useField(settings.new_chat_mode)
  const [planFirst, setPlanFirst] = useField(settings.new_chat_plan_first)
  const [model, setModel] = useField(chosenOf(settings))
  const id = useId()
  const view = (
    <>
      <h3 id={id}>A new chat starts with</h3>
      <p className="choice-note">
        Only chats you start from now on. A chat made before keeps its own level, Plan first and model - change those
        under its message box.
      </p>
      <div role="group" aria-labelledby={id} className="set-sub">
        <ModeRow mode={mode} saved={settings.new_chat_mode} onChange={setMode} />
        <Row
          label="Before the work starts"
          htmlFor="new-chat-plan"
          from={fromOf(planFirst, settings.new_chat_plan_first, USUAL.new_chat_plan_first)}
        >
          <select
            id="new-chat-plan"
            className="input"
            value={planFirst}
            onChange={e => setPlanFirst(e.target.value as PlanFirst)}
          >
            {(Object.keys(PLAN_FIRST) as PlanFirst[]).map(key => (
              <option key={key} value={key}>
                {PLAN_FIRST[key].name}
              </option>
            ))}
          </select>
          <span className="choice-note">{PLAN_FIRST[planFirst].says}</span>
        </Row>
        <ModelRow value={model} saved={chosenOf(settings)} onChange={setModel} />
      </div>
    </>
  )
  const said = newChatSaid({ mode, planFirst, model: modelSaid(providers, model) })
  return { patch: patchOf(settings, { mode, planFirst, model }), view, said }
}
