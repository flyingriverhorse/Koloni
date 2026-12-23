import { useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { ComputerWay as Kept } from '../api/types'

type Way = Kept['way']

const WAYS: { way: Way; label: string; line: string }[] = [
  {
    way: 'own',
    label: 'Its choice',
    line: 'The agent says which: behind your windows while you use the computer, in front while you are away or ask to watch',
  },
  {
    way: 'behind',
    label: 'Behind you',
    line: 'Your window stays in front. What needs the real mouse or keyboard waits till you pause',
  },
  {
    way: 'front',
    label: 'In front',
    line: 'Its window comes to the front and stays there: quicker, and you can watch',
  },
]

/** Under the Computer tools: where agents work, behind your windows or in front. Your own touch takes the front back in each. */
export function ComputerWay() {
  const [way, setWay] = useState<Way | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    api.get<Kept>('/builtin-tools/computer/way').then(
      kept => setWay(kept.way),
      err => setError(errorText(err)),
    )
  }, [])
  const pick = (next: Way) => {
    setError(null)
    api.put<Kept>('/builtin-tools/computer/way', { way: next }).then(
      kept => setWay(kept.way),
      err => setError(errorText(err)),
    )
  }
  return (
    <div className="tools-way">
      <span id="computer-way">Where it works</span>
      <div role="radiogroup" aria-labelledby="computer-way" aria-describedby="computer-way-line" className="role-seg">
        {WAYS.map(one => (
          <label key={one.way} className="role-seg-one">
            <input
              type="radio"
              name="computer-way"
              checked={way === one.way}
              disabled={way === null}
              onChange={() => pick(one.way)}
            />
            {one.label}
          </label>
        ))}
      </div>
      <span id="computer-way-line" className="choice-note">
        {way && `${WAYS.find(one => one.way === way)?.line}. `}
        Touch the mouse or keyboard and your own window is in front again.
      </span>
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
    </div>
  )
}
