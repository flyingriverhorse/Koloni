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
| Script (`.sh`, `.ps1`, `.bat`) | Its text, as code. KOLONİ does not run it |
| Program (`.exe`) | Only its name and size |
| A file named like a secret (`.env`, a key) | **Its text**, since you attached it. Secrets KOLONİ knows are masked; any other goes to the model as it is |

KOLONİ never fetches a link in your message by itself.

## Put one into the project

An attached file stays out of your project, and nothing asks about it. To have it there, say so: "put this logo on the
site", "use this picture as the banner". The agent puts the file where it belongs, byte for byte: a picture, a PDF, a
font, any file. An agent may also do so without a word of yours, where the work you asked for needs the file.

- It is a change like any other: **Revert**, on the line under the answer that says where the work is, takes the file
  away again, or puts back the one that stood there. For that, KOLONİ keeps the replaced file in `runtime/attachments/`
  until you revert or delete the chat. A replaced text file is kept in the database, as for any change.
- The rules for writing a file hold: which places are [judged](permissions.md#a-file-step-outside-the-ordinary), and which
  roles may write at all.
- A file with a password or a key that KOLONİ hides from the agent goes to the judge first at Full auto: once it is in the
  project, agents can read it. Say plainly that you want that file there.
- KOLONİ keeps only the name and size of a program (`.exe`) and of a script that is not UTF-8 text, and only the frames of a
  video over 25 MB. It cannot put those into the project: copy them there yourself.

Agents read attachments with the **Read attached files** tool, and put them into the project with **Write files**. You can
switch each off on the [Tools page](../tools/built-in.md#the-switches).
