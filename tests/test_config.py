import subprocess
import sys

import pytest

import app.main as main
from app.computer import worker
from app.config import REPO_ROOT, load_settings
from app.executors.host import command_env


def test_defaults(tmp_path):
    s = load_settings({"KOLONI_RUNTIME_ROOT": str(tmp_path)})
    assert s.db_path == tmp_path / "data" / "koloni.db"
    assert s.model_base_url == "http://127.0.0.1:8080/v1"
    assert s.model_id is None and s.model_api_key is None
    assert s.host == "127.0.0.1"  # this machine only; 0.0.0.0 is the Docker image's alone
    assert "http://127.0.0.1:8790" in s.allowed_origins
    # Vite's dev page (5173) only in development: an agent's own Vite page can be on it too
    assert not any(":5173" in origin for origin in s.allowed_origins)
    dev = load_settings({"KOLONI_RUNTIME_ROOT": str(tmp_path), "KOLONI_DEV": "1"})
    assert {"http://127.0.0.1:5173", "http://localhost:5173"} <= set(dev.allowed_origins)


def test_overrides(tmp_path):
    s = load_settings(
        {
            "KOLONI_RUNTIME_ROOT": str(tmp_path),
            "KOLONI_MODEL_BASE_URL": "http://127.0.0.1:9999/v1/",
            "KOLONI_MODEL_ID": "m",
            "KOLONI_HOST": "0.0.0.0",
        }
    )
    assert s.model_base_url == "http://127.0.0.1:9999/v1"
    assert s.model_id == "m"
    assert s.host == "0.0.0.0"


def test_port_override_is_an_allowed_origin(tmp_path):
    s = load_settings({"KOLONI_RUNTIME_ROOT": str(tmp_path), "KOLONI_PORT": "8791"})
    assert s.port == 8791
    assert "http://127.0.0.1:8791" in s.allowed_origins
    assert "http://localhost:8791" in s.allowed_origins
    assert load_settings({"KOLONI_RUNTIME_ROOT": str(tmp_path)}).port == 8790


def test_only_this_machine_unless_in_the_image():
    for host in ("127.0.0.1", "localhost"):
        assert main.bind_allowed(host, {})
    for host in ("0.0.0.0", "::", "::1", "192.168.1.5"):
        assert not main.bind_allowed(host, {}), host
        assert main.bind_allowed(host, {"KOLONI_IN_CONTAINER": "1"}), host


# (::1: this machine too, but the page's address, its Origin and its Host are none KOLONİ knows there)
@pytest.mark.parametrize("host, why", [("0.0.0.0", "no TLS"), ("::1", "does not open at ::1")])
def test_run_refuses_an_address_before_it_starts(monkeypatch, tmp_path, host, why):
    monkeypatch.setenv("KOLONI_HOST", host)
    monkeypatch.setenv("KOLONI_RUNTIME_ROOT", str(tmp_path))
    monkeypatch.delenv("KOLONI_IN_CONTAINER", raising=False)
    monkeypatch.setattr(main, "not_dumpable", lambda: None)
    monkeypatch.setattr(main, "create_app", lambda _: pytest.fail("started"))
    with pytest.raises(SystemExit, match=why):
        main.run()
    assert not (tmp_path / "logs").exists()  # refused before anything was set up


UVS = "UV_INTERNAL__PYTHONHOME"  # (beside PYTHONHOME, by uv's python.exe on Windows)


def test_no_agents_process_gets_the_pythonhome_uvs_launcher_set(monkeypatch, tmp_path):
    monkeypatch.setenv("KOLONI_RUNTIME_ROOT", str(tmp_path))
    monkeypatch.setenv("PYTHONHOME", str(tmp_path / "python"))
    monkeypatch.setenv(UVS, str(tmp_path / "python"))
    load_settings({"KOLONI_RUNTIME_ROOT": str(tmp_path)})
    assert {"PYTHONHOME", UVS} <= set(command_env())  # an `env` given: the process's stays
    load_settings()
    env = command_env()
    assert not {"PYTHONHOME", UVS} & set(env)
    if sys.platform == "win32":  # KOLONİ's own Python starts without it (its launcher sets it)
        code = "import re, sys; sys.exit(sys.prefix != sys.argv[1])"
        subprocess.run([sys.executable, "-c", code, sys.prefix], env=env, check=True, timeout=60)


def test_nor_a_program_the_computer_helper_opens(monkeypatch):
    # (28 Dec 2026: `py -3 notepad.py` showed no window, its Python 3.14 ended with KOLONİ's 3.12)
    monkeypatch.setenv("PYTHONHOME", "uvs-python")
    monkeypatch.setenv(UVS, "uvs-python")
    monkeypatch.setattr(worker, "serve", lambda _make: sys.exit())
    with pytest.raises(SystemExit):
        worker.main()
    assert not {"PYTHONHOME", UVS} & set(command_env())


@pytest.mark.parametrize("uvs", [None, "uvs-python"])
def test_a_pythonhome_the_user_set_stays(monkeypatch, tmp_path, uvs):
    monkeypatch.setenv("KOLONI_RUNTIME_ROOT", str(tmp_path))
    monkeypatch.setenv("PYTHONHOME", "my-python")
    monkeypatch.delenv(UVS, raising=False)
    if uvs:
        monkeypatch.setenv(UVS, uvs)
    load_settings()
    assert command_env()["PYTHONHOME"] == "my-python"


def test_no_agents_process_gets_kolonis_own_virtual_env(monkeypatch, tmp_path):
    # (an agent's `uv pip install` in a project would change KOLONİ's own packages)
    monkeypatch.setenv("KOLONI_RUNTIME_ROOT", str(tmp_path))
    for own, stays in ((REPO_ROOT / ".venv", False), (tmp_path / ".venv", True)):
        monkeypatch.setenv("VIRTUAL_ENV", str(own))
        load_settings()
        assert ("VIRTUAL_ENV" in command_env()) is stays
    monkeypatch.delenv("VIRTUAL_ENV")
    load_settings()  # (none set: nothing to take out)
