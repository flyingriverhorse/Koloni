"""Whether a line that writes a text to a file runs nothing that may be that file: what lets
`app.shell.own_data` leave the text out of its looks for a stop and for a path."""

import re

from app.shell.commands import only_reads
from app.shell.quoting import followed, hidden, shown

# What only writes to a file the text it is handed by a pipe.
KEEPERS = r"(?:set-content|add-content|out-file|sc|ac)(?![\w-])"
# The statements beside which a text that is written stays one (`only_writes`), their quoted texts
# and calls that only give a value made `''`: a value set, the write, a program handed a file by its
# name (never one by a path a script may have, nor with code or an option not known), a tidy-up.
_VALUE = r"(?:''|\$[\w:]+(?:\.\w+)*|[\w.:\\/~=-]+)"
_GIVES = re.compile(
    rf"(?i)\((?:join-path(?:\s+{_VALUE})+|new-object\s+(?:system\.)?text\.utf8encoding(?:\s+\$\w+)?)\)"
    r"|\[(?:system\.)?io\.path\]::gettemppath\(\)|\[(?:system\.)?text\.encoding\]::\w+(?!\()"
)
_STAYS_TEXT = re.compile(
    rf"(?i)(?:\$[\w:]+\s*=\s*(?:''|\$[\w:]+(?:\.\w+)*|\d+|join-path(?:\s+{_VALUE})+)"
    rf"|(?:(?:''|\$\w+)?\s*\|\s*)?(?:{KEEPERS}|tee(?:-object)?)(?:\s+{_VALUE})*"
    rf"|''\s*>>?\s*{_VALUE}"
    rf"|\[(?:system\.)?io\.file\]::(?:write|append)alltext\(\s*{_VALUE}(?:\s*,\s*{_VALUE})*\s*\)"
    r"|(?:python[\d.]*|node|[\w.:\\/~-]+[\\/](?:python|node)\.exe)"
    rf"(?:\s+(?:-[uBI]+|-m|--test|--check))*\s+(?!-){_VALUE}(?:\s+{_VALUE})*(?:\s+2>&1)?"
    rf"|(?:remove-item|rm|mkdir|start-sleep|cd|set-location|echo|write-output)(?:\s+{_VALUE})*)"
)
# A written text that runs by its name or by where it is put: a shell's script, git's own files, a
# profile, a function, an alias, one found on a PATH set here.
_RUNS_BY_PLACE = re.compile(
    r"(?i)hooks|\.git(?!\w)|\.gitconfig|git~|profile|function|alias|env:path"
    r"|\.(?:ps1|psm1|psd1|sh|bash|zsh|cmd|bat|vbs)(?!\w)"
)
# A PowerShell text in double quotes that begins with one variable, or has none.
_PLAIN_TEXT = re.compile(r"'[^']*'|\"(?:\$[\w:]+(?=[\\/\"]))?[^\"$`]*\"")


def only_writes(line: str) -> bool:
    """Whether a line that writes a text runs nothing that may be it: each statement only reads, or
    is one KOLONİ can name (`_STAYS_TEXT`). Any other - a call, a block, a job, a module, a value
    put together - may run the file, whatever its name (the review of 30 Dec 2026)."""
    line = re.sub(r"(?s)@(['\"])\r?\n.*?\n\1@", "''", line)
    line = re.sub(
        r"\\(?=[\w.])", "/", line
    )  # (a Windows path's; `followed` takes it for sh's escape)
    if not followed(line) or _RUNS_BY_PLACE.search(line):
        return False
    sets = re.search(r"(?i)env:", line)  # (a pager or a config of what else only reads)
    for part in map(shown, re.split(r"&&|\|\||[;\n]", hidden(line))):
        said = _PLAIN_TEXT.sub("''", part.strip())
        while (less := _GIVES.sub("''", said)) != said:
            said = less
        if said and not _STAYS_TEXT.fullmatch(said) and (sets or not only_reads(part)):
            return False
    return True
