"""Puts into the wheel what KOLONİ reads beside `app/` in a checkout: the built page, the database's
migrations, the guide's text. They land at the top of the environment it is installed in, where
`app.config.root_of` looks. pyproject.toml names this file; an editable install (`-e .`: a checkout,
the Docker image) has them already and gets nothing. Build the page first:

  npm --prefix frontend run build
  uv build --wheel
"""

from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

SHIPPED = (
    "alembic.ini",
    "alembic/env.py",
    "alembic/versions/*.py",
    "pyproject.toml",
    "zensical.toml",
    "docs/**/*.md",
    "scripts/koloni_statusline.py",
    "frontend/dist/**/*",
    "frontend/public/drawio/*",
    "frontend/src/api/generated.ts",
    "THIRD-PARTY-NOTICES.md",
    "frontend/THIRD-PARTY-NOTICES.md",
)


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        if version == "editable":
            return
        root = Path(self.root)
        if not (root / "frontend/dist/index.html").is_file():
            raise FileNotFoundError(
                "the page is not built: run npm --prefix frontend run build, then uv build --wheel"
            )
        # (File by file: hatchling leaves a gitignored file of a folder out, the page's with it.)
        for path in (path for pattern in SHIPPED for path in root.glob(pattern) if path.is_file()):
            name = path.relative_to(root).as_posix()
            build_data["shared_data"][name] = name
