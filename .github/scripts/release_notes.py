"""Release notes for the version in pyproject.toml, cut from CHANGELOG.md.

    python .github/scripts/release_notes.py [--tag vX.Y.Z] [--draft | --ready] > notes.md

Prints the version's section (`## [X.Y.Z] - date`, without the heading) and, in Actions, writes
`version=X.Y.Z` to $GITHUB_OUTPUT and points its relative links at the tag on GitHub.
Fails, so that no release goes out without notes:
- with --tag, unless the tag is v<pyproject version> (release.yml);
- with exit code 3 when the section is missing or empty. With --draft (release-drafter.yml, before
  the version is cut) the `## [Unreleased]` section stands in for a missing one. With --ready
  (release.yml on a push to main) the heading must also be dated: `## [X.Y.Z] - YYYY-MM-DD`.
A section ends at the next `# ` or `## ` heading outside a code fence, or at the reference-link
definitions (`[x]: https://...`) that close a changelog.
Notes longer than GitHub takes (0.2.0's were 147,527 characters) lose whole sections' entries, Fixed
first, each section kept as its heading and a line pointing at the full changelog; exit code 1 when
they still do not fit (a long section the script does not know), before anything is tagged.
"""

import argparse
import os
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# GitHub refuses a release body over 125,000 characters (HTTP 422); counted here in code points.
# Other counts of this changelog add at most +1 (UTF-16 units), ~+470 (UTF-8 bytes), ~+180 (CRLF).
LIMIT = 124_000
# The sections whose entries go first when the notes are too long, and how their line counts them.
CUT = {
    "Fixed": ("fix", "fixes"),
    "Changed": ("change", "changes"),
    "Removed": ("removal", "removals"),
    "Added": ("addition", "additions"),
    "Security": ("security fix", "security fixes"),
}


def section(changelog: str, name: str) -> str:
    """The body of `## [name]...`, without its heading; '' when there is none."""
    body: list[str] = []
    inside = fenced = False
    for line in changelog.replace("\r\n", "\n").split("\n"):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced:
            ends = line.startswith(("# ", "## ")) or re.match(r"\[[^\]]+\]:\s", line)
            if inside and ends:
                break
            if line.startswith(f"## [{name}]"):
                inside = True
                continue
        if inside:
            body.append(line)
    return "\n".join(body).strip()


def dated(changelog: str, name: str) -> bool:
    """Whether the heading of `name` reads `## [name] - YYYY-MM-DD`, i.e. the version is cut."""
    return re.search(rf"^## \[{re.escape(name)}\] - \d{{4}}-\d{{2}}-\d{{2}}\s*$", changelog,
                     re.MULTILINE) is not None


def absolute_links(notes: str, repo: str, tag: str) -> str:
    """Relative links pointed at the tag on GitHub; images, anchors and URLs left as they are."""
    return re.sub(r"(?<!!)(\[[^\]]*\])\((?![a-z]+:|#)",
                  lambda m: f"{m.group(1)}(https://github.com/{repo}/blob/{tag}/", notes)


def changelog_link(changelog: str, name: str, repo: str | None, ref: str) -> str:
    """Where `## [name]...` is read whole: CHANGELOG.md at `ref` on GitHub, at its heading."""
    heading = re.search(rf"^## (\[{re.escape(name)}\].*?)\s*$", changelog, re.MULTILINE)
    anchor = re.sub(r"[^\w\- ]", "", heading[1].lower()).replace(" ", "-") if heading else ""
    link = f"CHANGELOG.md#{anchor}"
    return f"https://github.com/{repo}/blob/{ref}/{link}" if repo else link


def shortened(notes: str, link: str, limit: int) -> str:
    """The notes as they are, or - over `limit` characters - with the entries of whole sections
    (`CUT`'s order) left out until they fit: each keeps its heading and one line with the count
    and `link`, and a note at the top says so."""
    if len(notes) <= limit:
        return notes
    blocks = re.split(r"(?m)^(?=### )", notes)
    left_out: list[str] = []
    text = notes
    for name, (one, many) in CUT.items():
        if len(text) <= limit:
            break
        for i, block in enumerate(blocks):
            if block.split("\n", 1)[0].rstrip() == f"### {name}":
                count = len(re.findall(r"(?m)^[-*] ", block))
                tail = block[len(block.rstrip()):]
                blocks[i] = (f"### {name}\n\n- {count} {one if count == 1 else many}: "
                             f"see [CHANGELOG.md]({link}).{tail}")
                left_out.append(f"the {count} {'entry' if count == 1 else 'entries'} "
                                f"under **{name}**")
        if left_out:
            text = ("> These notes are cut to fit GitHub's limit for a release's notes (125,000"
                    f" characters): {' and '.join(left_out)} are left out here. The whole list is"
                    f" in [CHANGELOG.md]({link}).\n\n" + "".join(blocks))
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tag", help="the pushed tag; must be v<pyproject version>")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--draft", action="store_true", help="fall back to [Unreleased]")
    mode.add_argument("--ready", action="store_true", help="require a dated heading")
    args = parser.parse_args()

    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = pyproject["project"]["version"]
    if args.tag is not None and args.tag != f"v{version}":
        print(f"error: tag {args.tag} is not v{version}, the version in pyproject.toml",
              file=sys.stderr)
        return 1
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    name = "Unreleased" if args.draft and not section(changelog, version) else version
    notes = section(changelog, name)
    if not notes or (args.ready and not dated(changelog, version)):
        print(f"error: CHANGELOG.md has no '## [{version}] - YYYY-MM-DD' section with entries"
              + (" (nor an [Unreleased] one)" if args.draft else ""), file=sys.stderr)
        return 3
    if repo := os.environ.get("GITHUB_REPOSITORY"):
        # The changelog's links are relative to the repository; a release page needs them whole.
        notes = absolute_links(notes, repo, f"v{version}")
    # (A draft of [Unreleased] has no tag yet: its whole list is on main.)
    ref = "main" if name == "Unreleased" else f"v{version}"
    notes = shortened(notes, changelog_link(changelog, name, repo, ref), LIMIT)
    if len(notes) > LIMIT:
        print(f"error: the notes are {len(notes):,} characters, over the limit of {LIMIT:,}, after"
              f" shortening: a section this script does not know ({', '.join(CUT)} only) is too"
              " long", file=sys.stderr)
        return 1
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as out:
            out.write(f"version={version}\n")
    sys.stdout.reconfigure(encoding="utf-8")  # KOLONİ's İ on a Windows console
    print(notes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
