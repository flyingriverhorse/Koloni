# Subscription rules

When you use a CLI through KOLONİ, you use your own subscription, and your vendor's terms apply. This page says what each
vendor's official page said when it was **read on 5 November 2026**. It is not legal advice: read the terms yourself, and
decide.

## What each vendor's page says

| Vendor | Its page | What it says |
|---|---|---|
| Anthropic (Claude Code) | [Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance) | Third-party developers may not offer a Claude.ai sign-in in their own apps, or collect, store or route users' credentials or session tokens. The exception is an end user signing in to the unchanged Claude Code program with their own subscription. The page does not speak of another app starting the CLI. |
| OpenAI (Codex) | [Authentication](https://developers.openai.com/codex/auth) | The page could not be read in full. For apps, the official way is "Sign in with ChatGPT" ([preview](https://developers.openai.com/siwc)). No text was found that allows or forbids another program using Codex's own ChatGPT sign-in. |
| GitHub (Copilot CLI) | [Use Copilot CLI](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/use-copilot-cli) | It documents running the CLI from scripts and with `-p`. It says nothing against another tool running it. Requests count as premium requests ([Copilot requests](https://docs.github.com/en/copilot/concepts/billing/copilot-requests)). Copilot's own terms were not read. |
| Google (Antigravity, `agy`) | [Terms](https://antigravity.google/terms), section 6 | "Using third party software, tools, or services to access the Service (e.g. using OpenClaw with Antigravity OAuth) is a breach of this Agreement." It warns that Antigravity and Gemini CLI accounts can be suspended. |

!!! warning "agy: your choice, and your risk"

    Whether KOLONİ starting `agy` counts as "third party software … to access the Service" is not settled, but it is
    close to the example Google gives. So KOLONİ never adds agy by itself and offers it only under
    [Experimental](setup-cli.md#experimental-clis). The Models page says why when you pick it, and on its frame. Using it
    is your choice, and your risk with your Google account.

For Codex, no rule either way was found.

## What KOLONİ does

- It starts the CLI that you installed and signed in to yourself, unchanged, and sends it prompts.
- It does not read the CLI's sign-in token.
- It does not talk to the vendor's service for the CLI.
- For Claude Code and Codex, you can have it keep a separate
  [sign-in folder](setup-cli.md#sign-in-for-claude-code-and-codex). You still sign in through the vendor's own sign-in.
- When one account reaches its plan's limit, it never moves the work to another account of the same CLI. New sub-agents
  may open on the account you put the chat on yourself.

What a CLI's use costs you is set by your plan. See [Usage and budgets](../money/usage.md).
