import { EFFORTS, type Effort, type Provider, type Tier } from '../api/types'

/**
 * A short display name for a model id. llama.cpp reports the full path of the
 * weights file as the id; show the file name without its extension. Nothing is made
 * up: where a CLI did not say which model it used, that is what is shown.
 */
export function modelName(id: string | null): string {
  if (!id) return 'model unknown'
  // A CLI run without a model name uses its own default and does not always say which. (qodercli: a chat of
  // before 0.1.8's.)
  if (/^(claude|codex|qodercli|copilot) default$/.test(id)) return 'CLI default (model not reported)'
  if (!/\.gguf$/i.test(id)) return id
  const file = id.split(/[\\/]/).pop() ?? id
  return file.replace(/\.gguf$/i, '')
}

/**
 * Said before the reason of a lead from before 0.1.14 whose model followed the message ("Orchestrator model:
 * automatic"): nobody picked it, and how hard the message was is a model's guess - shown as that.
 */
export const AUTO_MODEL = 'automatic, by a fast model’s guess'

/** Before a model Copilot's auto or fusion picked for an agent asked for it (`model_from` "auto", "fusion"); nothing before any other. */
export const autoPicked = (modelFrom?: string | null) =>
  modelFrom === 'auto' || modelFrom === 'fusion' ? `${modelFrom} → ` : ''

/**
 * Why Copilot's auto or fusion (`from`) picked `modelId`, in Copilot's own words, as KOLONİ's own sentence on the agent's note
 * keeps it (app/agent/tiers_mixin.py `AUTO_PICKED`). Null where the note holds none for that model and routing: a reason is
 * never shown under a model it was not given for.
 */
export function pickedWhy(
  note: string | null | undefined,
  from: string | null | undefined,
  modelId: string | null,
): string | null {
  if (!note || !autoPicked(from)) return null
  // shortcut: matched by the id as given; one the server wrote cut or joined (over 200 characters, a newline) shows no reason.
  const head = `Copilot's ${from} picked ${modelId}: “`
  const at = note.indexOf(head)
  const end = at < 0 ? -1 : note.indexOf('”', at + head.length)
  return end < 0 ? null : note.slice(at + head.length, end)
}

/**
 * Where an agent runs: its provider, its model, the tier of that model and the reasoning level its steps were
 * sent ("Claude Code · Opus 4.8 · strongest · high"). A model nobody knows is left out, and so is a tier it has
 * not and a level none was sent; a name read from the CLI's own settings, rather than reported by it, says so, and
 * one Copilot's auto or fusion picked says that ("auto → gpt-6-luna").
 */
export function ranOn(
  provider: string | null,
  modelId: string | null,
  modelFrom?: string | null,
  effort?: Effort | null,
  tier?: Tier | null,
): string {
  const model = modelId
    ? autoPicked(modelFrom) + modelName(modelId) + (modelFrom === 'settings' ? " (from Codex's settings)" : '')
    : null
  return [provider, model, tier, effort && EFFORTS[effort]].filter(Boolean).join(' · ')
}

/** The models something may be learned with: each provider's default and those it lists ("<provider id> <model>").
 *  One switched off (or on a provider switched off) is `off`: shown, so a choice saved on it reads as it is, not picked. */
export const modelChoices = (providers: Provider[]) =>
  providers.flatMap(p =>
    [...new Set([p.default_model, ...p.models.map(m => m.name)].filter((m): m is string => !!m))].map(model => {
      const off = p.enabled === false || p.models.some(m => m.name === model && m.enabled === false)
      return { value: `${p.id} ${model}`, label: `${p.name} · ${modelName(model)}${off ? ' — off' : ''}`, off }
    }),
  )
