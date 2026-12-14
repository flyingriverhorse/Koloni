"""KOLONİ's browser keeps its profile - cookies, saved logins, `Local State`'s key - in the agents'
scratch (`AgentRunner._scratch_folder`: `.koloni/tmp/browser/profile-<agent>`), its screenshots
beside it in `shots/` (G36, G37: a search read it, a refusal named its `Login Data`). No tool of an
agent's opens it (`Workspace.koloni_s`); a command naming it is asked as a secret's
(`secret_in_project`, `is_secret`). Imports nothing of `app.workspace`, which imports it."""

BROWSER_OWN = "it is KOLONİ's browser profile: its cookies and saved logins"
# Its files with no extension that hold what is secret, casefolded: a search kept to a glob that
# names one reaches it (`commands._reaches`). shortcut: its `*.log`, `*.json`, `*.ldb` (binary site
# storage, component manifests) are not named - a search scoped into the folder by path is held.
PROFILE_FILES = ("local state", "cookies", "login data", "preferences", "web data", "history")


def browser_own(parts: list[str]) -> bool:
    """Whether a path's parts (`_name`d) lead into KOLONİ's browser profile - in a worktree's own
    scratch too: anything of `.koloni/tmp/browser/` but its screenshots (`toolbox.browser`'s)
    and the diagram tool's folder (`browser/diagram`: a drawing's page, from the project alone)."""
    return any(
        parts[at : at + 3] == [".koloni", "tmp", "browser"]
        and parts[at + 3] not in ("shots", "diagram")
        for at in range(len(parts) - 3)
    )
