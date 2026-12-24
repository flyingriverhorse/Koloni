# Attachments

Give agents a file with your message: press the attach button and choose **Files from this computer…**, **A screenshot
from the clipboard** (Ctrl+V) or **A file of the project…**. You can also drop files on the message box.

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

**Save these to the project too** also puts them into the project's `docs/attachments/`, without asking. **Revert** on a
file's row takes it back. A program and a file named like a secret are not saved. A file whose name steers agents
(`AGENTS.md`) waits for your **Approve** on a card.

Agents read attachments with the **Read attached files** tool. You can switch it off on the Tools page.
