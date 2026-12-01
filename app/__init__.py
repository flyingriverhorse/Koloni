"""The `app` package; importing it makes macOS temp folders be made by their real path.
macOS's temp folder (/var/folders/...) is a link into /private/var: a CLI started in a folder of
KOLONİ's there reports its cwd by the real path, so `tempfile.tempdir` is set to the real path and
every temp folder is made by it (`CLI_TEMP` finds it in what the CLI says). Not done on Windows:
there realpath would turn a short name (RUNNER~1) long, and a child's cwd is as it was given.
shortcut: macOS only - a Linux TMPDIR that is a link is met as before; widen it to all but
Windows if one is seen."""

import os
import sys
import tempfile

# macOS's temp folder (/var/folders/...) is a link into /private/var: a CLI started in a folder
# of KOLONİ's there says its cwd by the real path, so every temp folder is made by that one
# (and `CLI_TEMP` finds it in what the CLI says). Not on Windows: there realpath would turn a
# short name (RUNNER~1) long, and a child's cwd is as it was given.
# shortcut: macOS only - a Linux TMPDIR that is a link is met as before; widen it to all but
# Windows if one is seen.
if sys.platform == "darwin":
    tempfile.tempdir = os.path.realpath(tempfile.gettempdir())
