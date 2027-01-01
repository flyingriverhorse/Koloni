# Subscription rules

When you use a CLI through KOLONİ, you use your own subscription, and your vendor's terms apply. This page says what each
vendor's official page said when it was read: Anthropic's on **1 January 2027**, the others on **5 November 2026**. It is not legal
advice: read the terms yourself, and decide.

## What each vendor's page says

| Vendor | Its page | What it says |
|---|---|---|
| Anthropic (Claude Code) | [Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance) | An end user may sign in to the unmodified Claude Code program with their own Claude subscription. Developers may not offer a Claude.ai sign-in in their own apps, route requests through plan credentials on behalf of their users, or collect, store or pass on credentials. Developers whose products use Claude, those with the Agent SDK too, should use an API key. Its [sign-in page](https://support.claude.com/en/articles/13189465-log-in-to-your-claude-account) says an API key is the preferred way for third-party tools, open-source ones too, and that it may charge such use to usage credits in place of the plan's limits. |
| OpenAI (Codex) | [Authentication](https://developers.openai.com/codex/auth) | The page could not be read in full. For apps, the official way is "Sign in with ChatGPT" ([preview](https://developers.openai.com/siwc)). No text was found that allows or forbids another program using Codex's own ChatGPT sign-in. |
| GitHub (Copilot CLI) | [Use Copilot CLI](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/use-copilot-cli) | It documents running the CLI from scripts and with `-p`. It says nothing against another tool running it. Requests count as premium requests ([Copilot requests](https://docs.github.com/en/copilot/concepts/billing/copilot-requests)). Copilot's own terms were not read. |
| Google (Antigravity, `agy`) | [Terms](https://antigravity.google/terms), section 6 | "Using third party software, tools, or services to access the Service (e.g. using OpenClaw with Antigravity OAuth) is a breach of this Agreement." It warns that Antigravity and Gemini CLI accounts can be suspended. |

!!! warning "agy: your choice, and your risk"

    Whether KOLONİ starting `agy` counts as "third party software … to access the Service" is not settled, but it is
    close to the example Google gives. So KOLONİ never adds agy by itself and offers it only under
    [Experimental](setup-cli.md#experimental-clis). The Models page says why when you pick it, and on its frame. Using it
    is your choice, and your risk with your Google account.

!!! note "Claude Code: what its page leaves open"

    The same page lets a product run Claude Code under conditions: the program unmodified, each person signed in as
    themselves, and its maker under Anthropic's Commercial Terms. Neither page speaks of a free program that you run on your
    own computer and that starts the Claude Code you installed. KOLONİ starts that program only, by its documented `claude -p`,
    which [counts against your plan](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan)
    when you are signed in with it. Anthropic may see that otherwise, charge it otherwise or change its rules. If you want the way the page names for developers, use an
    [Anthropic API key](providers.md).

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
