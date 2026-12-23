import { GUIDE } from '../shell/guide'
import type { Mode, ProviderKind } from './ModelsPage'

const SESSION = [
  'Works with KOLONİ’s tools; the CLI’s own are off.',
  'Full auto: KOLONİ’s judge, while it is on, looks at risky steps.',
  'Full access: no judge; KOLONİ’s own limits still hold.',
]

// Each line is what the code does: `app.llm.own_check`, `app.llm.codex_own`, `app.llm.copilot_own`, `app.llm.agy_own`,
// `AgentRunner._approve`.
const NATIVE: Partial<Record<ProviderKind, string[]>> = {
  claude_cli: [
    'Works with its own tools.',
    'Full auto: Claude Code’s own check decides (its auto mode: a check by a model of Claude’s, no wall), not KOLONİ’s judge. KOLONİ sees each step first and refuses only its own limits, or what the role may not do.',
    'Full access: no check but those limits.',
  ],
  codex_cli: [
    'Works with its own tools.',
    'Full auto: Codex’s own sandbox and review decide, not KOLONİ’s judge (the sandbox is no wall: a write outside got past it once here, on Windows). On Windows its commands reach the internet unreviewed in Codex’s older sandbox, not in Windows’ own, which “Sign-in: Its own for KOLONİ” uses on an up-to-date Windows 11. KOLONİ sees a step only after it ran: its own limits (its data, its code, stopping it, web you switched off) are told to Codex, not enforced.',
    'Full access: no sandbox and no review, but Codex asks KOLONİ before its commands and patches (a plain read it counts as safe may run unasked), and KOLONİ refuses only its own limits, or what the role may not do.',
  ],
  copilot_cli: [
    'Works with its own tools.',
    'Full auto: Copilot’s own check decides (its assisted mode: a look at each step by a model, no wall), not KOLONİ’s judge. A command can read any file and reach the internet unless that check refuses it. KOLONİ sees each step first and refuses only its own limits, or what the role may not do.',
    'Full access: no check but those limits.',
  ],
  agy_cli: [
    'Works with its own tools.',
    'Full auto: agy’s own check decides (its auto mode: commands run in its sandbox and a model of its own looks at one that asks to leave it; its file tools are outside the sandbox), not KOLONİ’s judge. KOLONİ sees each step first and refuses only its own limits, or what the role may not do.',
    'Full access: no check but those limits.',
    'Of its other tools (MCP servers’, sub-agents, workflows) KOLONİ reads a command line and its own address, not a path or a sentence they are handed.',
  ],
}

/** Under How it runs: a session and Native side by side, so they are compared before one is chosen. Nothing for a
 *  kind that does not offer both. */
export function WaysCompared({ id, kind, runs }: { id: string; kind: ProviderKind; runs: Mode | null }) {
  const native = NATIVE[kind]
  if (!native) return null
  const ways: [string, string[], boolean][] = [
    [
      kind === 'claude_cli' ? 'One session per agent, or one run per model step' : 'One session per agent',
      SESSION,
      runs !== 'native' && runs !== 'reads', // (an agy saved to read only runs in neither)
    ],
    ['Native', native, runs === 'native'],
  ]
  return (
    <div id={id} role="group" aria-label="What each way does" className="ways provider-note">
      <div className="ways-each">
        {ways.map(([name, lines, chosen]) => (
          <div key={name} className="way" data-chosen={chosen || undefined}>
            <b>{chosen ? `${name} (chosen)` : name}</b>
            {lines.map(line => (
              <p key={line}>{line}</p>
            ))}
          </div>
        ))}
      </div>
      <p>
        A chat’s level is changed in its own menu; a new chat starts as Settings › How agents work › “A new chat starts
        with” says. Once saved as Native, a provider can have its own. The guide lists{' '}
        <a href={`/guide/${GUIDE.neverRuns}`} target="_blank" rel="noreferrer">
          what KOLONİ’s own limits refuse
        </a>
        .
      </p>
    </div>
  )
}
