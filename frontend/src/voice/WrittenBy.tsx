import { useEffect, useState } from 'react'
import type { VoiceModels } from '../api/types'
import { ModelPart } from './Models'
import { chooseWriter, loadModels, useVoice } from './voice'

type Writer = VoiceModels['writer']

/** What writes down as things stand, and why it is the processor where that was not chosen. */
function now({ by, card, why }: Writer) {
  if (by === 'processor') return why ? `The processor writes: ${why}.` : 'The processor writes.'
  return card ? `The graphics card writes: ${card}.` : 'The graphics card writes, from the next time you talk.'
}

/** Settings › Voice: what writes down what the user says, one choice for every browser, and what the card needs. */
export function WrittenBy() {
  const models = useVoice(s => s.models)
  const [error, setError] = useState<string | null>(null)
  // (Which card it is, and whether it failed, shows only once something was heard.)
  useEffect(() => void loadModels(), [])
  // (An older KOLONİ, not started again since its update, does not say what writes.)
  if (!models?.writer) return null
  const { writer } = models
  const card = models.parts.find(part => part.name === 'card')
  const act = async (what: Promise<string | null>) => setError(await what)
  const choose = (choice: Writer['choice']) => act(chooseWriter(choice))
  return (
    <div role="group" aria-label="Written down by" className="voice-models">
      <label className="voice-style" htmlFor="voice-writer">
        Written down by
        <select
          id="voice-writer"
          className="input"
          value={card ? writer.choice : 'processor'}
          disabled={!card}
          onChange={e => void choose(e.target.value as Writer['choice'])}
        >
          <option value="auto">Automatic</option>
          <option value="card">Graphics card</option>
          <option value="processor">Processor</option>
        </select>
        <span className="choice-note">
          For every browser. The graphics card is much faster. Automatic takes an NVIDIA card, or the one of a Mac with
          Apple silicon, once what it needs is downloaded.
        </span>
      </label>
      <div className="voice-model-act">
        <span role="status">{now(writer)}</span>
        {writer.failed && (
          <button type="button" className="btn btn-small" onClick={() => void choose(writer.choice)}>
            Try the graphics card again
          </button>
        )}
      </div>
      {card && <ModelPart part={card} act={act} />}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}
