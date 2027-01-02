"""KOLONİ installed as a wheel (`uv tool install`): where it finds its files, where it keeps its
data, and that the wheel is given files that are there (scripts/hatch_build.py)."""

import re
import sys
import tomllib
from types import SimpleNamespace

import app.config as config
from app.config import REPO_ROOT


def test_a_checkout_keeps_its_own_folder():
    assert not config.INSTALLED and config.RUNTIME == REPO_ROOT / "runtime"
    assert config.load_settings({}).runtime_root == REPO_ROOT / "runtime"


def test_an_installed_one_keeps_its_data_outside_its_environment(monkeypatch, tmp_path):
    env = tmp_path / "tools" / "koloni-agent"
    code = env / "lib" / "site-packages"
    code.mkdir(parents=True)
    for name in ("LOCALAPPDATA", "XDG_DATA_HOME"):  # (Windows' own; Linux's and a Mac's)
        monkeypatch.setenv(name, str(tmp_path / "share"))
    assert config.root_of(code, str(env)) == env.resolve()
    runtime = config.runtime_of(code)
    assert runtime == tmp_path / "share" / "KOLONI" / "runtime"
    monkeypatch.setattr(config, "RUNTIME", runtime)
    assert config.load_settings({}).db_path == runtime / "data" / "koloni.db"


def test_the_wheel_is_given_every_file_and_none_without_the_page(monkeypatch, tmp_path):
    plugin = SimpleNamespace(BuildHookInterface=object)  # (hatchling is the build's alone)
    monkeypatch.setitem(sys.modules, "hatchling.builders.hooks.plugin.interface", plugin)
    for name in ("hatchling", "hatchling.builders", "hatchling.builders.hooks"):
        monkeypatch.setitem(sys.modules, name, SimpleNamespace())
    monkeypatch.setitem(sys.modules, "hatchling.builders.hooks.plugin", SimpleNamespace())
    monkeypatch.syspath_prepend(str(REPO_ROOT / "scripts"))
    import hatch_build

    hook, given = hatch_build.CustomBuildHook(), {"shared_data": {}}
    hook.root = str(tmp_path)
    hook.initialize("editable", given)
    assert given == {"shared_data": {}}
    try:
        hook.initialize("standard", given)
        raise AssertionError("a wheel with no page")
    except FileNotFoundError as error:
        assert "page is not built" in str(error)
    for pattern in hatch_build.SHIPPED:
        if not pattern.startswith("frontend/dist"):  # (built, not in the repository)
            assert any(REPO_ROOT.glob(pattern)), pattern


def test_the_guides_install_line_names_no_older_version():
    guide = REPO_ROOT / "docs/getting-started"
    site = REPO_ROOT / "pages/index.html"
    pages = [REPO_ROOT / "README.md", site, guide / "install.md", guide / "quick-start.md"]
    text = "".join(page.read_text(encoding="utf-8") for page in pages)
    found = set(re.findall(r"/v([\d.]+)/koloni_agent-([\d.]+)-py3", text))
    ours = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert len(found) == 1
    ((tag, wheel),) = found
    number = [int(part) for part in wheel.split(".")]
    assert tag == wheel
    assert number >= [int(part) for part in ours["project"]["version"].split(".")]
