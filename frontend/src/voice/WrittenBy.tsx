import { useState } from 'react'
import type { VoiceModels } from '../api/types'
import { ModelPart } from './Models'
import { chooseWriter, useVoice } from './voice'

type Writer = VoiceModels['writer']

/** What writes down as things stand, and why it is the processor where that was not chosen. */
function now({ by, card, why }: Writer) {
  if (by === 'processor') return why ? `The processor writes: ${why}.` : 'The processor writes.'
  return card ? `The graphics card writes: ${card}.` : 'The graphics card writes, from the next time you talk.'
}

/** Settings › Voice, under Written down by: what writes now, the card tried again where it failed, and what it needs. */
export function WriterCard() {
  const models = useVoice(s => s.models)
  const [error, setError] = useState<string | null>(null)
  if (!models?.writer) return null
  const { writer } = models
  const card = models.parts.find(part => part.name === 'card')
  const act = async (what: Promise<string | null>) => setError(await what)
  return (
    <div className="voice-models">
      <div className="voice-model-act">
        <span role="status">{now(writer)}</span>
        {writer.failed && (
          <button type="button" className="btn btn-small" onClick={() => void act(chooseWriter(writer.choice))}>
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
