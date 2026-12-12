"""The second lock on tests against real things (`live`): a `-m` on the command line replaces the
default `-m 'not live …'` of pyproject.toml, and a live test calls the owner's own CLIs and models
(12 Dec 2026: a family run with `-m "rehearsal or not rehearsal"` spent a plan's 5 hours). So a test
marked `live` also needs KOLONI_LIVE=1 in its environment, or it is skipped before any fixture."""

import os

import pytest

LIVE_ENV = "KOLONI_LIVE"
SKIPPED = f"a live test: set {LIVE_ENV}=1 to run it (it calls real CLIs and models)"


def pytest_collection_modifyitems(config, items) -> None:
    if os.environ.get(LIVE_ENV) == "1":
        return
    for item in items:
        if item.get_closest_marker("live") is not None:
            item.add_marker(pytest.mark.skip(reason=SKIPPED))
