"""KOLONİ's browser keeps its profile - cookies, saved logins, `Local State`'s key - in its own
folder in the project (`AgentRunner._own_folder`: `.koloni/browser/profile-<agent>`), its
screenshots beside it in `shots/` (G36, G37: a search read it, a refusal named its `Login
Data`). No tool of an agent's opens it (`Workspace.koloni_s`); a command naming it is asked as a
secret's (`secret_in_project`, `commands._secret_path`), and so is a CLI's own search or listing
that reaches it (`reached`). Imports nothing of `app.workspace`, which imports it."""

import fnmatch

BROWSER_OWN = "it is KOLONİ's browser profile: its cookies and saved logins"
# Its files with no extension that hold what is secret, casefolded: a search kept to a glob that
# names one reaches it (`commands._reaches`). shortcut: its `*.log`, `*.json`, `*.ldb` (binary site
# storage, component manifests) are not named - a search scoped into the folder by path is held.
PROFILE_FILES = ("local state", "cookies", "login data", "preferences", "web data", "history")
# ...where they lie in a profile (Chromium's `Default/`, `Local State` beside it).
_AT = ("local state", *(f"default/{name}" for name in PROFILE_FILES[1:]))


def reached(folder: str, profile: str, glob: object = None) -> bool:
    """Whether a CLI's own search or listing of `folder` (the project's path, `/` between parts, "."
    its root) reads the profile at `profile` (one of `secret_files`): the profile lies below it past
    no hidden folder - the CLIs' own tools pass one by (measured on Claude Code's Grep: a search of
    the project's root reads none of it; `.koloni/tmp`, where it was then, read all) - or its `glob`
    names into it (`.koloni/**`, `**/Cookies`: ripgrep's glob may take a hidden file). A glob that
    names neither `.koloni` nor one of its files (`**/*.py`, `*`) is none."""
    folder, profile = folder.casefold().strip("/"), profile.casefold()
    below = profile if folder in ("", ".") else profile.removeprefix(f"{folder}/")
    under = below != profile or folder in ("", ".")
    if under and not any(part.startswith(".") for part in below.split("/")):
        return True
    if not isinstance(glob, str) or not any(
        word in glob.casefold()
        for word in (".koloni", *(name.split()[0] for name in PROFILE_FILES))
    ):
        return False
    glob = glob.casefold()
    return any(
        fnmatch.fnmatchcase(one, glob)
        for name in _AT
        for one in (f"{profile}/{name}", f"{below}/{name}", name.rsplit("/", 1)[-1])
    )


def browser_own(parts: list[str]) -> bool:
    """Whether a path's parts (`_name`d) lead into KOLONİ's browser profile - in a worktree's own
    `.koloni/` too: anything of `.koloni/browser/` but its screenshots (`toolbox.browser`'s).
    shortcut: and of `.koloni/tmp/browser/`, where a KOLONİ before 0.2.1 kept it - a profile left
    by a killed KOLONİ sits in users' projects still, its cookies with it; drop it once none is
    likely."""
    return any(
        part == ".koloni"
        and parts[at + 1 : at + 1 + len(place)] == place
        and parts[at + 1 + len(place) :][:1] not in ([], ["shots"])
        for at, part in enumerate(parts)
        for place in (["browser"], ["tmp", "browser"])
    )
