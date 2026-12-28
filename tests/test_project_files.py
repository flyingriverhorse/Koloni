"""Slice 42c beyond its acceptance set: a link in the tree is neither listed nor followed, a
secret's other spellings are secrets too, and a page of the project is previewed by slice 39's
policy - only a kind a page is drawn with."""

import os
import sys
from pathlib import Path

import pytest

from app.workspace import Workspace, is_secret, project_files, views


def _project(client, project_dir):
    return client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]


def test_a_link_is_neither_listed_nor_followed(client, project_dir, tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "x.txt").write_text("outside", encoding="utf-8")
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(outside), str(project_dir / "door"))
    else:
        os.symlink(outside, project_dir / "door", target_is_directory=True)
    pid = _project(client, project_dir)
    names = {e["name"] for e in client.get(f"/api/projects/{pid}/files").json()}
    assert "door" not in names and "hello.py" in names
    assert client.get(f"/api/projects/{pid}/files", params={"path": "door"}).status_code == 404
    read = client.get(f"/api/projects/{pid}/file", params={"path": "door/x.txt"})
    assert read.status_code == 404 and "outside" not in read.text


def test_a_secret_by_any_spelling_windows_opens_it_by():
    for name in (
        ".env",
        ".ENV.",
        ".env.local",
        "prod.env",
        "sub/id_rsa",
        "a/server.PEM",
        ".ssh/known",
        ".git/config",
        ".GIT\\config",
        ".git-credentials",
        "prod.tfvars",
    ):
        assert is_secret(name), name
    for name in (
        "hello.py",
        "environment.md",
        "id_rsa.pub",
        "keys.py",
        "tokenizer.py",
        ".git",
        "config",
        "src/config",
    ):
        assert not is_secret(name), name


def test_a_page_is_previewed_by_the_view_policy_and_only_what_a_page_draws_with(
    client, project_dir
):
    (project_dir / "page.html").write_text("<p>hi</p>", encoding="utf-8")
    (project_dir / ".env").write_text("TOKEN=s3cr3t-value", encoding="utf-8")
    pid = _project(client, project_dir)
    page = client.get(f"/api/projects/{pid}/raw/page.html")
    assert page.status_code == 200 and page.text == "<p>hi</p>"
    assert page.headers["content-security-policy"] == views.POLICY
    assert client.get(f"/api/projects/{pid}/raw/hello.py").status_code == 404
    for path in (".env", "../proj/page.html", "C:/Windows/win.ini"):
        answer = client.get(f"/api/projects/{pid}/raw/{path}")
        assert answer.status_code >= 400 and "s3cr3t" not in answer.text


def test_a_place_koloni_never_opens_inside_the_project_is_neither_listed_nor_read(
    client, tmp_path, monkeypatch
):
    # (KOLONİ's own record, put in the project: the project around it is opened, it is not.
    # Not tmp_path itself: it holds the test's home folder, which is no project - slice 86a.)
    around = tmp_path / "around"
    monkeypatch.setenv("KOLONI_RUNTIME_ROOT", str(around / "runtime"))
    (around / "runtime").mkdir(parents=True)
    (around / "runtime" / "koloni.txt").write_text("record", encoding="utf-8")
    (around / "a.txt").write_text("a", encoding="utf-8")
    pid = _project(client, around)
    names = {e["name"] for e in client.get(f"/api/projects/{pid}/files").json()}
    assert "runtime" not in names and "a.txt" in names
    assert client.get(f"/api/projects/{pid}/files", params={"path": "runtime"}).status_code == 404
    read = client.get(f"/api/projects/{pid}/file", params={"path": "runtime/koloni.txt"})
    assert read.status_code == 404 and "record" not in read.text


def _short(path: Path) -> str | None:
    """Its 8.3 short name, as Windows makes one (`ENV~1` for `.env`); None where none is made."""
    if sys.platform != "win32":
        return None
    import ctypes

    buffer = ctypes.create_unicode_buffer(1024)
    made = ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer))
    name = Path(buffer.value).name if made else ""
    return name if name and name.casefold() != path.name.casefold() else None


def test_a_secret_by_its_short_name_is_read_for_no_model_nor_served(client, project_dir):
    (project_dir / ".env").write_text("TOKEN=s3cr3t-value", encoding="utf-8")
    (project_dir / ".ssh").mkdir()
    (project_dir / ".ssh" / "config").write_text("s3cr3t-value", encoding="utf-8")
    (project_dir / ".env.html").write_text("<p>s3cr3t-value</p>", encoding="utf-8")
    short = {name: _short(project_dir / name) for name in (".env", ".ssh", ".env.html")}
    if None in short.values():
        pytest.skip("this volume makes no 8.3 short names")
    pid = _project(client, project_dir)
    for path in (short[".env"], f"{short['.ssh']}/config", short[".env.html"]):
        for read in (project_files.text_of, lambda *of: project_files.bytes_of(*of, 1000)):
            with pytest.raises(views.Refused):
                read(str(project_dir), path)
    with pytest.raises(views.Refused):
        project_files.listing(str(project_dir), short[".ssh"])
    for path in (short[".env.html"], short[".env"], f"{short['.ssh']}/config"):
        answer = client.get(f"/api/projects/{pid}/raw/{path}")
        assert answer.status_code == 404 and "s3cr3t" not in answer.text, path
    # slice 39's pages too: a name beside a page is read by the same rule
    with pytest.raises(views.Refused):
        views.read_file(Workspace(project_dir), short[".env.html"])


def test_a_folder_lists_its_first_2000_entries(tmp_path):
    for n in range(2100):
        (tmp_path / f"f{n:04}.txt").touch()
    assert len(project_files.listing(str(tmp_path), "")) == 2000


def test_a_file_is_found_by_its_name_in_any_folder_by_the_trees_own_rules(client, project_dir):
    for path in ("src/Cart.py", "src/deep/cart_test.py", "node_modules/cart/cart.js", ".ssh/cart"):
        (project_dir / path).parent.mkdir(parents=True, exist_ok=True)
        (project_dir / path).write_text("x")
    (project_dir / ".env.cart").write_text("TOKEN=s3cr3t")
    pid = client.post("/api/projects", json={"name": "p", "root_path": str(project_dir)}).json()[
        "id"
    ]

    def found(name):
        return client.get(f"/api/projects/{pid}/files/find", params={"name": name}).json()

    assert found("cart") == {
        "paths": [".env.cart", ".ssh/cart", "src/Cart.py", "src/deep/cart_test.py"],
        "more": False,
    }
    assert found("deep\\CART")["paths"] == ["src/deep/cart_test.py"]
    assert found(" ") == found("no such name") == {"paths": [], "more": False}


def test_a_search_by_name_ends_and_says_there_may_be_more(tmp_path, monkeypatch):
    (tmp_path / "a").mkdir()
    for n in range(5):
        (tmp_path / f"f{n}.txt").touch()
    monkeypatch.setattr(project_files, "MOST_FOUND", 3)
    assert project_files.find(str(tmp_path), "f") == {
        "paths": ["f0.txt", "f1.txt", "f2.txt"],
        "more": True,
    }
    monkeypatch.setattr(project_files, "FIND_SECONDS", 0)
    assert project_files.find(str(tmp_path), "f") == {"paths": [], "more": True}


def test_a_search_says_there_may_be_more_where_a_folder_was_not_looked_at_whole(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(project_files, "MOST_LISTED", 3)
    for n in range(3):
        (tmp_path / f"f{n}.txt").write_text("x")
    assert project_files.find(str(tmp_path), "f0") == {"paths": ["f0.txt"], "more": False}
    (tmp_path / "f3.txt").write_text("x")
    assert project_files.find(str(tmp_path), "nothing") == {"paths": [], "more": True}


def test_the_places_never_opened_are_reckoned_once_a_search(tmp_path, monkeypatch):
    for name in ("one", "two", "three"):
        (tmp_path / name).mkdir()
    asked, places = [], project_files._inside
    monkeypatch.setattr(project_files, "_inside", lambda root: asked.append(root) or places(root))
    project_files.find(str(tmp_path), "f")
    assert len(asked) == 1
