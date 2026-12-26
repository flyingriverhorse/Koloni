# Contributing

From a clone to a pull request.

## Your first change

1. **Install** KOLONİ from your fork as in [Install](../getting-started/install.md), then start it with live reload:
   [Run from source](from-source.md).
2. **Find the place**: [Architecture](architecture.md#where-to-start-reading).
3. **Work on a branch** of its own. Keep the change small, and deliver a behaviour from end to end: backend and page
   together.
4. **Test what you changed** ([which command](verify.md#test-what-you-changed)). The full check runs on GitHub.
5. **Write the changelog line** and the guide's page if a user will notice the change.
6. **Sign off every commit**: `git commit -s` (Developer Certificate of Origin).
7. **Open a pull request to `main`.** Its [checks](verify.md#on-github) must be green.

## The rules

- **License**: with a pull request you agree to `CLA.md`, the short contributor agreement in the repository. It lets the
  project relicense your contribution. KOLONİ is AGPL-3.0-or-later.
- **Look at the staged diff** before you commit. Never add secrets, caches or files of `runtime/`.
- **Check the licence** of any code, picture or font before you take it.
- **No invented agents, progress or numbers**: a value KOLONİ does not know stays unknown.
- **A security problem** goes the private way: [Reporting a problem](../security/reporting.md).

## The changelog

A change a user will notice gets one line in `CHANGELOG.md`, under `## [Unreleased]`:

`- **Area**: what the user can now do or will notice, in plain words.`

- The area is a page or part the user knows: Canvas, Chat, Chats, Work, To-do, Agents, Models, Tools, Memory, Knowledge,
  Usage, Settings, Permissions, CLIs, Workspace, API, Install, Docs.
- Use only these sections, in this order: Added, Changed, Fixed, Security, Removed, Deprecated.
- Say what changed for the user, not how it was built. No commit hashes or internal names. Link to the guide where the
  feature is explained.
- A change that breaks something starts with **Breaking:**. A migration that changes saved data says so.
- Run `scripts/check_docs.py` after it: it writes the guide's changelog page (`docs/changelog.md`) anew. Commit both.

At a release the lines move under `## [X.Y.Z] - YYYY-MM-DD`.
