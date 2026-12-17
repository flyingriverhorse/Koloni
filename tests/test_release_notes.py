"""The release notes script (.github/scripts/release_notes.py): one version's changelog section."""

import importlib.util
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "release_notes.py"
spec = importlib.util.spec_from_file_location("release_notes", SCRIPT)
assert spec and spec.loader
release_notes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release_notes)

CHANGELOG = """# Changelog

<!-- One version heading: `## [X.Y.Z] - YYYY-MM-DD` -->

## [Unreleased]

### Added

- **Chat**: next.

## [0.2.0] - 2026-12-01

### Fixed

- **Canvas**: a fix.

## [0.1.0] - 2026-11-20

### Added

- **Chat**: first.
"""


def test_a_versions_section_stops_at_the_next_version():
    assert release_notes.section(CHANGELOG, "0.2.0") == "### Fixed\n\n- **Canvas**: a fix."
    assert release_notes.section(CHANGELOG, "0.1.0") == "### Added\n\n- **Chat**: first."
    assert release_notes.section(CHANGELOG.replace("\n", "\r\n"), "Unreleased") == (
        "### Added\n\n- **Chat**: next."
    )


def test_a_missing_version_has_no_notes():
    assert release_notes.section(CHANGELOG, "0.3.0") == ""
    assert release_notes.section(CHANGELOG, "0.1") == ""
    assert (
        release_notes.section("## [Unreleased]\n\n## [0.1.0] - 2026-11-20\n- x\n", "Unreleased")
        == ""
    )


def test_a_section_stops_at_link_definitions_and_a_top_heading_but_not_inside_a_fence():
    text = (
        "## [0.1.0] - 2026-11-20\n\n- **Install**: run\n\n```text\n## not a heading\n```\n\n"
        "[0.1.0]: https://example.com/compare\n"
    )
    assert release_notes.section(text, "0.1.0") == (
        "- **Install**: run\n\n```text\n## not a heading\n```"
    )
    assert release_notes.section("## [0.1.0] - d\n- a\n# Older\n- b\n", "0.1.0") == "- a"


def test_relative_links_point_at_the_tag_and_images_stay():
    notes = "[docs](docs/a.md) [web](https://x.org) [here](#a) ![shot](docs/s.png)"
    assert release_notes.absolute_links(notes, "o/r", "v0.1.0") == (
        "[docs](https://github.com/o/r/blob/v0.1.0/docs/a.md) [web](https://x.org) [here](#a) "
        "![shot](docs/s.png)"
    )


def test_only_a_dated_heading_is_release_ready():
    assert release_notes.dated(CHANGELOG, "0.2.0")
    assert release_notes.dated(CHANGELOG.replace("\n", "\r\n"), "0.1.0")
    assert not release_notes.dated(CHANGELOG, "Unreleased")
    assert not release_notes.dated(CHANGELOG, "0.3.0")
    assert not release_notes.dated("## [0.1.0]\n\n- x\n", "0.1.0")
    assert not release_notes.dated("## [0.1.0] - TBD\n\n- x\n", "0.1.0")
    assert not release_notes.dated("## [0.1.0.1] - 2026-11-20\n", "0.1.0")


def entries(name: str, count: int) -> str:
    return "".join(
        f"- **{name}**: entry {i} {'x' * 100}\n  - a line under it\n" for i in range(count)
    )


NOTES = (
    f"### Added\n\n{entries('Added', 2)}\n### Changed\n\n{entries('Changed', 3)}\n"
    f"### Fixed\n\n{entries('Fixed', 5)}\n### Security\n\n{entries('Security', 1)}"
).strip()


def test_notes_that_fit_are_left_as_they_are():
    assert release_notes.shortened(NOTES, "L", len(NOTES)) == NOTES
    assert release_notes.shortened("", "L", 0) == ""


def test_notes_over_the_limit_lose_whole_sections_fixed_first_and_only_as_many_as_needed():
    fixed = release_notes.shortened(NOTES, "L", len(NOTES) - 1)
    assert len(fixed) <= len(NOTES) - 1
    assert fixed.startswith(
        "> These notes are cut to fit GitHub's limit for a release's notes (125,000 characters): "
        "the 5 entries under **Fixed** are left out here. The whole list is in [CHANGELOG.md](L)."
        "\n\n### Added\n\n"
    )
    assert "### Fixed\n\n- 5 fixes: see [CHANGELOG.md](L).\n\n### Security\n\n" in fixed
    assert "**Fixed**: entry" not in fixed
    for kept, count in (("Added", 2), ("Changed", 3), ("Security", 1)):  # untouched, to the byte
        assert entries(kept, count).strip() in fixed

    both = release_notes.shortened(NOTES, "L", len(fixed) - 1)
    assert len(both) <= len(fixed) - 1
    assert "the 5 entries under **Fixed** and the 3 entries under **Changed** are left out" in both
    assert "### Changed\n\n- 3 changes: see [CHANGELOG.md](L).\n\n### Fixed\n\n- 5 fixes:" in both
    assert entries("Added", 2).strip() in both and entries("Security", 1).strip() in both

    # (Removed has no section here: Added is next, then Security - one entry, said in the singular.)
    last = release_notes.shortened(NOTES, "L", 1)
    assert "### Added\n\n- 2 additions: see" in last
    assert last.endswith("### Security\n\n- 1 security fix: see [CHANGELOG.md](L).")
    assert "the 1 entry under **Security**" in last


def run(monkeypatch, tmp_path, version: str, long: str, *args: str) -> int:
    """main() for a repository o/r and a limit of 400, both sections of the changelog `long`."""
    (tmp_path / "pyproject.toml").write_text(f'[project]\nversion = "{version}"\n', "utf-8")
    (tmp_path / "CHANGELOG.md").write_text(
        f"# Changelog\n\n## [Unreleased]\n\n{long}\n## [0.2.0] - 2026-12-01\n\n{long}", "utf-8"
    )
    monkeypatch.setattr(release_notes, "ROOT", tmp_path)
    monkeypatch.setattr(release_notes, "LIMIT", 400)
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    monkeypatch.setattr(sys, "argv", ["release_notes.py", *args])
    return release_notes.main()


def released(monkeypatch, tmp_path, capsys, version: str, *args: str) -> str:
    """main()'s notes of a changelog too long for a limit of 400, in a section it cuts."""
    assert run(monkeypatch, tmp_path, version, f"### Fixed\n\n{entries('Fixed', 5)}", *args) == 0
    notes = capsys.readouterr().out
    assert len(notes.strip()) <= 400 and "- 5 fixes: see" in notes, notes
    return notes


def test_the_whole_list_is_the_changelog_at_the_tag_or_on_main_for_a_draft(
    monkeypatch, tmp_path, capsys
):
    tagged = released(monkeypatch, tmp_path, capsys, "0.2.0", "--ready", "--tag", "v0.2.0")
    assert "(https://github.com/o/r/blob/v0.2.0/CHANGELOG.md#020---2026-12-01)" in tagged
    draft = released(monkeypatch, tmp_path, capsys, "0.3.0", "--draft")
    assert "(https://github.com/o/r/blob/main/CHANGELOG.md#unreleased)" in draft


def test_notes_still_too_long_after_shortening_fail_before_anything_is_tagged(
    monkeypatch, tmp_path, capsys
):
    # (A section the script does not know - `### Deprecated`, `### Fixed (backend)` - is not cut.)
    for heading in ("Deprecated", "Fixed (backend)"):
        long = f"### {heading}\n\n{entries('Old', 5)}"
        assert run(monkeypatch, tmp_path, "0.2.0", long, "--ready", "--tag", "v0.2.0") == 1
        said = capsys.readouterr().err
        assert "error: the notes are" in said and "over the limit of 400" in said, said
        assert "a section this script does not know" in said, said


def test_the_real_0_1_11_notes_fit_as_they_are():
    # (123,864 characters: under GitHub's 125,000, so not one of its 28 fixes is left out.)
    changelog = (release_notes.ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    notes = release_notes.absolute_links(
        release_notes.section(changelog, "0.1.11"), "flyingriverhorse/Koloni", "v0.1.11"
    )
    assert release_notes.shortened(notes, "L", release_notes.LIMIT) == notes


def test_the_real_0_2_0_notes_fit_on_github():
    # (Published by hand on 17 Dec 2026: these notes were 147,527 characters, and GitHub said 422.)
    changelog = (release_notes.ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    notes = release_notes.absolute_links(
        release_notes.section(changelog, "0.2.0"), "flyingriverhorse/Koloni", "v0.2.0"
    )
    assert len(notes) > release_notes.LIMIT  # still the case this guards
    link = release_notes.changelog_link(changelog, "0.2.0", "flyingriverhorse/Koloni", "v0.2.0")
    assert link.endswith("/blob/v0.2.0/CHANGELOG.md#020---2026-12-17")
    assert len(release_notes.shortened(notes, link, release_notes.LIMIT)) <= release_notes.LIMIT
