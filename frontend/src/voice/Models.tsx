import { DownloadSimple } from '@phosphor-icons/react'
import { useId, useState } from 'react'
import type { VoiceModels as Models, VoicePart } from '../api/types'
import { Modal } from '../shell/Modal'
import { download, loadModels, remove, useVoice } from './voice'

const WHAT: Record<VoicePart['name'], { label: string; model: string }> = {
  reading: { label: 'Reads aloud', model: 'Supertonic 3, licence OpenRAIL-M' },
  listening: { label: 'Writes down what you say', model: 'Whisper turbo, licence MIT, with the Silero voice detector' },
  card: {
    label: 'Writes down on the graphics card',
    model:
      'Whisper turbo, licence MIT, from Hugging Face (ggerganov/whisper.cpp), with KOLONİ’s own library from GitHub. ' +
      'It needs “Writes down what you say” too, which goes on where the card cannot',
  },
}
/** Where they come from, and that nothing goes out after. */
export const WHERE = 'They come from GitHub (k2-fsa/sherpa-onnx); after that everything stays on this computer.'

export const amount = (bytes: number) =>
  bytes >= 1e9 / 2 ? `${(bytes / 1e9).toFixed(1)} GB` : `${Math.round(bytes / 1e6)} MB`

/** The two parts that talking needs; the graphics card's is offered in Settings alone (WrittenBy.tsx). */
const two = (models: Models) => models.parts.filter(part => part.name !== 'card')

type Act = (what: Promise<string | null>) => void

/** One part of the speech models: downloaded, stopped, tried again or removed by itself. */
export function ModelPart({ part, act }: { part: VoicePart; act: Act }) {
  const { label, model } = WHAT[part.name]
  return (
    <div className="voice-model" role="group" aria-label={label}>
      <div>
        {label}
        <span className="choice-note">
          {model} · {amount(part.size)} to download, {amount(part.disk)} on disk
        </span>
      </div>
      <PartAct part={part} act={act} />
      {part.state === 'failed' && (
        <div role="alert" className="alert">
          The download did not work: {part.error}.
        </div>
      )}
    </div>
  )
}

/** The two parts of the speech models. */
export function VoiceModels() {
  const models = useVoice(s => s.models)
  const [error, setError] = useState<string | null>(null)
  if (!models)
    return (
      <div className="muted cmd-approval-note">
        KOLONİ did not say yet which voice models are here.{' '}
        <button type="button" className="link-btn" onClick={() => void loadModels()}>
          Ask again
        </button>
      </div>
    )
  const act = async (what: Promise<string | null>) => setError(await what)
  return (
    <div className="voice-models">
      {!models.package && (
        <div role="note" className="composer-warning">
          What runs the voice models (sherpa-onnx) is not installed with KOLONİ: run its update, then open this page
          again.
        </div>
      )}
      {two(models).map(part => (
        <ModelPart key={part.name} part={part} act={act} />
      ))}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}

/** A part's one button, and how far its download is. */
function PartAct({ part, act }: { part: VoicePart; act: Act }) {
  const { label } = WHAT[part.name]
  if (part.state === 'downloading' || part.state === 'unpacking')
    return (
      <div className="voice-model-act">
        <progress
          aria-label={`Download: ${label}`}
          max={part.size}
          value={part.state === 'unpacking' ? undefined : part.got}
        />
        <span className="muted">
          {part.state === 'unpacking' ? 'Unpacking and checking' : `${Math.floor((100 * part.got) / part.size)}%`}
        </span>
        <button type="button" className="btn btn-small" onClick={() => act(remove(part.name))}>
          Cancel
        </button>
      </div>
    )
  const here = part.state === 'here'
  return (
    <div className="voice-model-act">
      {here && <span className="muted">Here</span>}
      <button
        type="button"
        className="btn btn-small"
        aria-label={`${here ? 'Remove' : part.state === 'failed' ? 'Try again' : 'Download'}: ${label}`}
        onClick={() => act(here ? remove(part.name) : download([part.name]))}
      >
        {here ? 'Remove' : part.state === 'failed' ? 'Try again' : 'Download'}
      </button>
    </div>
  )
}

/** The window that Talk, Dictate and Read aloud open where their models are not here yet. */
export function VoiceWindow() {
  const open = useVoice(s => s.asks)
  const models = useVoice(s => s.models)
  const title = useId()
  if (!open) return null
  const close = () => useVoice.setState({ asks: false })
  const parts = models ? two(models) : []
  const missing = parts.filter(part => part.state === 'none' || part.state === 'failed')
  const sum = (of: 'size' | 'disk') => amount(missing.reduce((all, part) => all + part[of], 0))
  return (
    <Modal labelledBy={title} className="voice-window" onDismiss={close}>
      <h2 id={title}>Talk with KOLONİ</h2>
      <p>
        You talk, and the Orchestrator’s answer is read to you. Two models on this computer do it, in Turkish and
        English: no sound and no word goes to a speech service. {WHERE}
      </p>
      <VoiceModels />
      {parts.length > 0 && parts.every(part => part.state === 'here') && (
        <p role="status">Both are here: press Talk beside the message box.</p>
      )}
      <div className="voice-window-act">
        {missing.length > 1 && (
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void download(missing.map(part => part.name))}
          >
            <DownloadSimple size={14} /> Download both ({sum('size')}, {sum('disk')} on disk)
          </button>
        )}
        <button type="button" className="btn" onClick={close}>
          Close
        </button>
      </div>
    </Modal>
  )
}
