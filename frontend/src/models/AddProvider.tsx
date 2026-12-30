import type { Provider } from '../api/types'
import type { ProviderKind } from './ModelsPage'

/** What a new provider starts as. */
export interface Way {
  kind: ProviderKind
  name: string
  address: string
}

type Choice = Way & { title: string; says: string }
const way = (title: string, says: string, kind: ProviderKind, name = title, address = ''): Choice => ({
  title,
  says,
  kind,
  name,
  address,
})

/** What the user has: the first steps ask it, and open its own part alone. */
export type Have = 'plan' | 'key' | 'local'
const GROUPS: [Have, string, Choice[]][] = [
  [
    'plan',
    'A plan you already pay for',
    [
      way('Claude Code', 'Runs on your Claude plan', 'claude_cli'),
      way('Codex', 'Runs on your ChatGPT plan', 'codex_cli'),
      way('GitHub Copilot', 'Runs on your GitHub plan', 'copilot_cli'),
    ],
  ],
  [
    'key',
    'An API key, paid per token',
    [
      way('Anthropic', 'Claude models with a key', 'anthropic', 'Anthropic API'),
      way('Another service', 'Any service with the OpenAI API', 'openai_compat', ''),
    ],
  ],
  [
    'local',
    'A model on this computer',
    [
      way(
        'Your own model server',
        'llama.cpp, or any server with the OpenAI API',
        'openai_compat',
        'My server',
        'http://127.0.0.1:8080/v1',
      ),
    ],
  ],
]
const AGY = way('agy (Google Antigravity)', 'Google’s terms forbid it: your account may be suspended', 'agy_cli', 'agy')

/** A name no provider has yet: "Codex", else "Codex 2". */
function freeName(name: string, providers: Provider[]): string {
  const taken = (one: string) => providers.some(p => p.name.toLowerCase() === one.toLowerCase())
  let at = 2
  while (name && taken(at === 2 ? name : `${name} ${at - 1}`)) at += 1
  return at === 2 ? name : `${name} ${at - 1}`
}

/** What the user has - a plan, a key, a model here -, before any field is asked; `only`: said already, its part alone. */
export function AddProvider({
  providers,
  only,
  onWay,
}: {
  providers: Provider[]
  only?: Have
  onWay: (way: Way) => void
}) {
  const button = ({ title, says, kind, name, address }: Choice) => (
    <button
      key={title}
      type="button"
      className="mp-way"
      onClick={() => onWay({ kind, name: freeName(name, providers), address })}
    >
      <b>{title}</b>
      <span>{says}</span>
    </button>
  )
  return (
    <>
      {!only && <p className="muted">What do you have?</p>}
      {GROUPS.filter(([have]) => !only || have === only).map(([, title, ways]) => (
        <section key={title}>
          <h3>{title}</h3>
          {ways.map(button)}
        </section>
      ))}
      {(!only || only === 'plan') && (
        <details className="mp-more">
          <summary>Experimental</summary>
          {button(AGY)}
        </details>
      )}
    </>
  )
}
