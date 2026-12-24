# Security policy

## Reporting a vulnerability

Please do **not** open a public issue for a security problem: until it is fixed, anyone could use it. Report it
privately on GitHub:

1. Open the repository's **Security** tab.
2. Choose **Report a vulnerability**.
3. Say what you found, how to reproduce it, and what an attacker could do with it.

Only the maintainers see the report. The fix is prepared there in private. Once a release carries it, the advisory is
published and you are credited, unless you ask not to be.

## Supported versions

Fixes go into the newest release. Older ones get none: update to it.

| Version | Fixes |
|---|---|
| 0.2.x, the newest release | Yes |
| 0.1.x | No |

## What counts

KOLONİ runs on your own machine and starts agents that read, write and run commands in your projects. Examples of what
to report:

- an agent doing what [never runs](docs/use/permissions.md#what-never-runs);
- a command or step that should have gone to Full auto's judge and ran without it, though the judge could look;
- a push that went without your click or your words asking for it, at Full auto;
- another site or program driving KOLONİ: answering a card, reading a chat, changing a setting;
- KOLONİ's own data, keys or CLI sign-ins reachable from inside a project;
- a provider's key shown in the page, a log, or an export made without keys.

What KOLONİ does and does not protect against is in the guide's [Security model](docs/security/model.md). A limit
written there is known and not a vulnerability: for example, Full auto's judge is a model and can be wrong. A way around
a check that the page says holds is one.

Ordinary bugs go to the public issues.
