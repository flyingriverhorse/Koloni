# Attachments

Give agents a file with your message: press the attach button and choose **Files from this computer…**, **A screenshot
from the clipboard** (Ctrl+V) or **A file of the project…**. You can also drop files on the message box.
To attach a `.env` or a key file, choose **Files from this computer…**. **A file of the project…** leaves those files out.

## Limits

- At most 10 files per message, 25 MB each.
- A video is sent as at most 8 frames. A video larger than 25 MB can be attached too: it goes as its frames only.

## What the agents get

KOLONİ looks at each file's content, not only its name:

| Kind | What is sent |
|---|---|
| Text and code | The text |
| PDF | Its text, up to 500 pages. A locked PDF gives no text |
| Word | Its text |
| Image | The picture, to OpenAI-compatible servers, the Anthropic API, Claude Code and Codex. GitHub Copilot and agy are told of it, never shown it |
| Program or script | Only its name and size |
| A file named like a secret (`.env`, a key) | **Its text**, since you attached it. Secrets KOLONİ knows are masked; any other goes to the model as it is |

KOLONİ never fetches a link in your message by itself.

Tick **Save these to the project too** to save a dated copy of each file in `docs/attachments/` before the Orchestrator
starts. This includes files named `AGENTS.md` or `CLAUDE.md`. KOLONİ records each change without asking again.
**Revert** on the file's row removes the saved copy. Removing a queued message cancels its save request.
KOLONİ skips programs, files named like secrets and copies that a link would put in a folder such as `.github/workflows/`.

Agents read attachments with the **Read attached files** tool. You can switch it off on the Tools page.
