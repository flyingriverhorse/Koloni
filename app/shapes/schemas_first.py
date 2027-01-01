"""The first steps, from opening the page to the first message - and what /health says, which they
start from (`app.api.first_run`, `app.api.health`)."""

from typing import Literal

from pydantic import BaseModel

# How a provider stands. Only "ready" is ready; "unknown": installed, but whether it is signed in
# could not be read; "down": its server does not answer, or it cannot run as it is set.
State = Literal["ready", "signed_out", "not_installed", "unknown", "down"]


class HealthOut(BaseModel):
    model_reachable: bool
    model_id: str | None
    tools_supported: bool | None
    model_base_url: str
    # The provider asked: the one given, else the default (the one a conversation uses when
    # nothing else is chosen). None: there is none.
    provider_id: str | None
    provider_name: str | None
    state: State
    error: str | None
    # The provider is there, but may not run with its default model ("Only these models").
    not_listed: bool
    # Whether a desktop notification can be shown on this system at all.
    desktop_available: bool
    # A hash of the API this server's code has; a page built from other code has another.
    # None: not known (the typed API is not where it is looked for).
    api_hash: str | None
    # The shell commands on this machine run in ("PowerShell 7" where it is found).
    shell: str | None
    # Why a PowerShell 7 that is there is not used (the Store's); None otherwise.
    shell_note: str | None


class SignInCommand(BaseModel):
    """A CLI's own sign-in, for the user's terminal."""

    command: str
    # The same for cmd.exe, where it differs.
    cmd: str | None = None
    # Whether KOLONİ can open a terminal with it here.
    terminal: bool


class ProviderStands(BaseModel):
    id: str
    name: str
    kind: str
    state: State
    # Its own sign-in, where that is what is missing.
    sign_in: SignInCommand | None


class FirstStepsOut(BaseModel):
    # Every provider that is switched on, in the user's order: the first is the default.
    providers: list[ProviderStands]
    # The default is still the local server KOLONİ put there itself, and nothing answers there.
    only_seeded: bool
    # The folder a new, empty one is made in.
    make_in: str


class NewFolderIn(BaseModel):
    name: str
