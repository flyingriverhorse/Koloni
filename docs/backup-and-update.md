# Backup and update

How to bring KOLONİ to the newest version, and how to keep a copy of your data or put one back.

[![The update script's steps in order: it refuses or backs up the database, pulls, updates the Python packages, builds the page and the guide, and you start KOLONİ again; below, what the export holds, what it leaves out, and what a restore does](diagrams/install-update.svg)](diagrams/install-update.svg)

## Updating

Installed [in two lines](getting-started/install.md#in-two-lines)? The way to update is there. The steps below are for the
source folder.

1. Stop KOLONİ: press Ctrl+C in its window.
2. In KOLONİ's folder, run the update script:

    === "Windows (PowerShell)"

        ```powershell
        ./scripts/update.ps1
        ```

    === "macOS and Linux"

        ```bash
        ./scripts/update.sh
        ```

3. Start KOLONİ again. The database is upgraded as it starts.
4. Read the [Upgrade notes](reference/upgrade-notes.md) of the new version: what needs your attention.

The script changes nothing if you have uncommitted changes in KOLONİ's files, if something answers on KOLONİ's port, or if
the folder is not the main git checkout. Then it backs up the database, pulls the new version (`git pull --ff-only`),
updates the Python packages, updates the page's packages and builds the page, and rebuilds
[this guide](getting-started/install.md#this-guide-inside-koloni) where Zensical is installed.

It stops at the first step that fails, and nothing after it runs. Only the guide's rebuild just warns. `-DryRun`
(Windows) or `--dry-run` prints the steps and runs nothing. If it stops, see
[Troubleshooting](troubleshooting.md#updating). In Docker, see [Install](getting-started/install.md#docker).

## Backups KOLONİ makes by itself

They are whole copies of the database, in `runtime/data/backups/`:

| Copy | When | Kept |
|---|---|---|
| Before an upgrade | The update script makes one, and KOLONİ makes one before a new version changes the database | The last five of both together |
| `daily-koloni-<date and time>.db` | At KOLONİ's first start of a day (by the date in UTC); none while it is left running | The last three |

To free the space sooner, press **Delete old backups** in Settings › **Your data**: the newest stays, the others are
deleted for good. It first checks that the newest is whole and can be read by this KOLONİ, and deletes nothing if not. It
touches only the copies in this table, never another file you put in the folder. A copy dated later than now, from a clock that was wrong, is left
alone.

**The newest is not always the one you want.** After an update, the copies from before it go too: keep
[a copy of your own](reference/upgrade-notes.md#a-copy-of-your-own) first if you may want to go back. If KOLONİ lost its
database and began a new one, the newest copy may be nearly empty and the older ones the only copies of your chats. The
question gives the newest one's size, and says so when it is less than half of the largest one that would go.

**They hold your API keys in plain text**, as the database does. Keep `runtime/` private.

## Export everything

Settings › **Your data** › **Export everything** (press **Export**) downloads one `.zip`: chats, agents, providers, memory, skills and
attachments.

Not in it: your project folders (with their `.koloni/` folders and Knowledge), working copies, logs, previews, the speech
models, the CLIs' own sign-ins, and the database's own backups.

**Include API keys and secrets (keep this file safe)** is off at first. The keys KOLONİ stores in its settings are then
left out, and so are secret files you attached to a chat (a `.env`, a key file: the chat keeps their name). **A key that
was ever written in a chat, in another file you attached, in a text file an agent wrote or put into the project, in an
agent's output or in a command is in the file either way.**

## Restore

"Restore only a file you exported yourself: it decides which programs KOLONİ may start."

1. Settings › **Your data** › **Restore from a file**: press **Choose a file**, and choose the `.zip`. Nothing changes yet, and you can still
   **Cancel** it.
2. Close KOLONİ and start it again. The restore happens now. Your data as it was is set aside in
   `runtime/before-restore/`, not deleted.
3. KOLONİ starts held: "What starts by itself waits until you press Resume." Press **Resume** in the top bar.

If the file had no keys, the page lists what needs its key again.

A restore is refused while an answer or an agent is at work, while a working copy holds changes that never reached the
project, or if the file is not a KOLONİ export, comes from a newer KOLONİ, or is damaged. If it fails at the start, your
old data is put back, and the page says so. A file from an older KOLONİ is upgraded at that start.
