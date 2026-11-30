"""What a project's end check runs now, as the project is served (`ProjectOut.test_runs`) - beside
`app.schemas`, which is at its size limit."""

import logging
from typing import Any, TypedDict, cast

from pydantic import BaseModel, Field, computed_field

log = logging.getLogger(__name__)


class RunNow(TypedDict):
    """One of the project's test runs (`proof.TestRun`): its command, its folder ("." the root),
    and whose it is - the user's own (`yours`; `ci`: a CI line they approved), else kept with the
    project: the Orchestrator's (`named`), or KOLONİ's of before 0.1.11."""

    command: str
    cwd: str
    yours: bool
    ci: bool
    named: bool


class RunsNowOut(BaseModel):
    """Slice 3b: the project's one list of test runs (`proof.test_runs`), read as it is served - the
    page says what runs by it, never by a list of its own - with the user's map commands it is
    read from, and the CI lines they approved (not shown). No turn: a workflow changed in one is
    not seen; no map: a kept command's folder as it is kept."""

    # K-buyuk-proje: the user's own test command by part of the project map ("./" the root part,
    # "sub/" another; "" their "no test" there) - run before what the Orchestrator named there.
    test_commands: dict[str, str]
    ci_commands: dict | None = Field(None, exclude=True)

    @computed_field
    @property
    def test_runs(self) -> list[RunNow]:
        from app.checked import proof  # (here: proof imports what imports `app.schemas`)

        try:
            runs = proof.test_runs(cast(Any, self))
        except Exception as exc:  # (the project is served all the same; the page says none known)
            log.warning("a project's test runs were not read: %r", exc)
            return []
        return [
            RunNow(command=one.command, cwd=one.cwd, yours=one.yours, ci=one.ci, named=one.named)
            for one in runs
        ]
