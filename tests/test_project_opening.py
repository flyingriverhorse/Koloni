"""The Workspace's Show in folder and Open (0.1.12): a file of the project handed to the system.

`POST /api/projects/{id}/reveal` and `POST /api/projects/{id}/open-file`, `{path}` relative to the
project's folder, from the app's own page only. The path is vetted as the Workspace window reads
it; what the system gets is a list, of characters no program reads as something else; Open only
for a document's suffix (`opening.OPENED`). Nothing is really started: `conftest` stands in
`opening.popen` and `opening.startfile`, and these tests record what they were handed."""

import os
import subprocess
import sys
import uuid
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

from app.workspace import opening
from tests.keyed import NO_ORIGIN, OWN
from tests.test_rules_and_standing_files import junction

REFUSED_SUFFIXES = [
    # macro-enabled and old Office
    ".pptm",
    ".xlsm",
    ".docm",
    ".dotm",
    ".xlsb",
    ".xls",
    ".doc",
    ".ppt",
    # programs, scripts and what runs one
    ".exe",
    ".bat",
    ".cmd",
    ".com",
    ".ps1",
    ".psm1",
    ".vbs",
    ".js",
    ".jse",
    ".wsf",
    ".hta",
    ".msi",
    ".scr",
    ".lnk",
    ".url",
    ".jar",
    ".py",
    ".sh",
    ".app",
    ".command",
    ".desktop",
    ".reg",
    ".cpl",
    ".dll",
    # archives, and pages a browser runs the script of
    ".zip",
    ".7z",
    ".svg",
    ".html",
    ".htm",
    # (on the list before the 0.1.12 review: each can run something, or needs whatever program the
    # user installed, or is shown in the Workspace already)
    ".xml",
    ".odt",
    ".ods",
    ".odp",
    ".csv",
    ".md",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".txt",
    ".log",
]
EXPLORER = "C:\\Windows\\explorer.exe"


@pytest.fixture
def explorer(monkeypatch):
    """Explorer where every system's test finds it (the real one is looked for on Windows only)."""
    monkeypatch.setattr(opening, "explorer_exe", lambda: EXPLORER)


@pytest.fixture
def started(monkeypatch):
    """What would have been started: ("popen", command, kwargs) or ("startfile", path)."""
    calls: list = []
    monkeypatch.setattr(
        opening, "popen", lambda command, **kw: calls.append(("popen", command, kw))
    )
    monkeypatch.setattr(opening, "startfile", lambda path: calls.append(("startfile", path)))
    return calls


@pytest.fixture
def project(client, project_dir):
    (project_dir / "reports").mkdir()
    (project_dir / "reports" / "sales-review.pptx").write_bytes(b"PK\x03\x04deck")
    (project_dir / ".env").write_text("TOKEN=s3cr3t\n", encoding="utf-8")
    (project_dir / "sub").mkdir()
    return client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]


def reveal(client, pid, path, headers=OWN):
    return client.post(f"/api/projects/{pid}/reveal", json={"path": path}, headers=headers)


def open_file(client, pid, path, headers=OWN):
    return client.post(f"/api/projects/{pid}/open-file", json={"path": path}, headers=headers)


def expected_open(real: Path):
    command = opening.open_command(real, sys.platform)
    return ("startfile", str(real)) if command is None else ("popen", command)


# --- what each system is handed -----------------------------------------------------------


@pytest.mark.parametrize("platform", ["win32", "darwin", "linux"])
def test_each_system_is_handed_the_file(platform, started, explorer, tmp_path):
    path = tmp_path / "a b" / "deck.pptx"
    opening.reveal(path, platform)
    opening.open_document(path, platform)
    shown, opened = started
    quiet = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if platform == "win32":
        # Explorer by its full path, its own one line - no shell; Open by the file's own program.
        assert shown == ("popen", f'"{EXPLORER}" /select,"{path}"', quiet)
        assert opened == ("startfile", str(path))
    elif platform == "darwin":
        assert shown == ("popen", ["open", "-R", str(path)], quiet)
        assert opened == ("popen", ["open", str(path)], quiet)
    else:
        # (xdg-open selects nothing: the file's folder)
        assert shown == ("popen", ["xdg-open", str(path.parent)], quiet)
        assert opened == ("popen", ["xdg-open", str(path)], quiet)


@pytest.mark.parametrize(
    ("path", "line"),
    [
        ("C:\\a b\\x (1).pptx", '"C:\\Windows\\explorer.exe" /select,"C:\\a b\\x (1).pptx"'),
        (
            "C:\\p q\\a [x] +@#~.pdf",
            '"C:\\Windows\\explorer.exe" /select,"C:\\p q\\a [x] +@#~.pdf"',
        ),
        (
            "D:\\Rapor_İş\\deck.pptx",
            '"C:\\Windows\\explorer.exe" /select,"D:\\Rapor_İş\\deck.pptx"',
        ),
    ],
)
def test_explorer_gets_its_documented_line(path, line, explorer):
    assert opening.reveal_command(PureWindowsPath(path), "win32") == line


@pytest.mark.parametrize(
    ("path", "why"),
    [
        ('C:\\a"b\\x.pptx', opening.CANNOT),  # a quote can never end Explorer's quotes
        ('C:\\a\\x.pptx" /select,C:\\evil', opening.CANNOT),
        ("C:\\a,b\\x.pptx", opening.CANNOT),
        ("C:\\100%\\x.pptx", opening.CANNOT),
        ("\\\\server\\share\\x.pptx", opening.SHARE),
    ],
)
def test_no_line_is_built_for_a_path_that_is_not_plain(path, why, explorer, started):
    with pytest.raises(opening.Refused) as refused:
        opening.reveal(PureWindowsPath(path), "win32")
    assert (refused.value.status, str(refused.value)) == (400, why)
    assert started == []


def test_explorer_is_its_folders_own_or_nothing(monkeypatch, tmp_path, started):
    # SYSTEMROOT empty or unset: C:\Windows's - never a bare explorer.exe
    for value in ("", None):
        if value is None:
            monkeypatch.delenv("SYSTEMROOT", raising=False)
        else:
            monkeypatch.setenv("SYSTEMROOT", value)
        try:
            assert opening.explorer_exe() == os.path.join("C:\\Windows", "explorer.exe")
        except opening.Refused as refused:
            assert refused.status == 409  # (no C:\Windows here)
    # a SYSTEMROOT with no explorer.exe in it: 409, nothing started
    monkeypatch.setenv("SYSTEMROOT", str(tmp_path))
    with pytest.raises(opening.Refused) as refused:
        opening.reveal(PureWindowsPath("C:\\a\\x.pptx"), "win32")
    assert refused.value.status == 409 and started == []
    (tmp_path / "explorer.exe").write_bytes(b"MZ")
    assert opening.explorer_exe() == os.path.join(str(tmp_path), "explorer.exe")


# --- Show in folder -----------------------------------------------------------------------


def test_show_in_folder_hands_the_file_manager_the_file(client, project, project_dir, started):
    answer = reveal(client, project, "reports/sales-review.pptx")
    assert answer.status_code == 204, answer.text
    real = (project_dir / "reports" / "sales-review.pptx").resolve()  # (macOS: /private/var)
    assert started == [("popen", opening.reveal_command(real, sys.platform), started[0][2])]
    assert started[0][2] == {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }


@pytest.mark.parametrize("path", ["sub", ".env"])  # (a file named like a secret: the user's own)
def test_a_folder_of_the_project_is_shown_too(client, project, started, path):
    assert reveal(client, project, path).status_code == 204
    assert len(started) == 1


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("../x.pdf", 400),  # out of the project
        ("..", 400),
        ("sub/../../x.pdf", 400),
        ("sub/../reports/sales-review.pptx", 400),  # a way up, even one that stays in
        ("C:/Windows/win.ini", 400),  # an absolute path
        ("/etc/passwd", 400),
        ("sub\\a.pdf", 400),  # a backslash
        ("", 400),
        (".koloni/browser/Login Data", 404),  # KOLONİ's own
        ("missing.pdf", 404),  # not there
        ("a.pdf.", 400),  # a trailing dot or space: Windows would drop it
        ("a.pdf ", 400),
        ("a.pdf:x", 400),  # an alternate data stream
        ("a,b.pdf", 400),  # explorer's /select, splits at a comma
        ("a&b.pdf", 400),
        ("%TEMP%.pdf", 400),
        ('a"b.pdf', 400),
        ("a'b.pdf", 400),
        ("a^b.pdf", 400),
        ("-rf.pdf", 400),  # read as an option
        ("sub/-x.pdf", 400),
    ],
)
def test_show_in_folder_refuses_what_the_workspace_would_not_read(
    client, project, project_dir, started, path, status
):
    # (a name refused by itself is there, where this system can hold it: refused by its name, not
    # by its absence; Windows holds no `"`, no trailing dot or space and no `:` in a name)
    if status == 400 and path and "/" not in path and path != ".." and sys.platform != "win32":
        (project_dir / path).write_bytes(b"%PDF-1.4")
    answer = reveal(client, project, path)
    assert answer.status_code == status, answer.text
    assert "s3cr3t" not in answer.text
    assert started == []


@pytest.mark.parametrize("path", ["a,b.pdf", "a&b.pdf", "%TEMP%.pdf", "-rf.pdf", "a^b.pdf"])
def test_a_character_no_program_should_read_is_refused_before_the_disk(
    client, project, project_dir, started, path
):
    (project_dir / path).write_bytes(b"%PDF-1.4")
    answer = reveal(client, project, path)
    assert (answer.status_code, answer.json()["detail"]) == (400, opening.CANNOT)
    assert open_file(client, project, path).status_code == 400
    assert started == []


def test_a_junction_that_leads_out_is_refused(client, project, project_dir, tmp_path, started):
    away = tmp_path / "away"
    away.mkdir()
    (away / "deck.pdf").write_bytes(b"%PDF-1.4")
    junction(project_dir / "out", away)
    for path in ("out/deck.pdf", "out"):
        assert reveal(client, project, path).status_code == 404
    assert open_file(client, project, "out/deck.pdf").status_code == 404
    assert started == []


def test_a_place_koloni_never_opens_in_the_project_is_refused(
    client, tmp_path, monkeypatch, started
):
    around = tmp_path / "around"
    monkeypatch.setenv("KOLONI_RUNTIME_ROOT", str(around / "runtime"))
    (around / "runtime").mkdir(parents=True)
    (around / "runtime" / "koloni.pdf").write_bytes(b"%PDF-1.4")
    pid = client.post("/api/projects", json={"root_path": str(around)}).json()["id"]
    assert reveal(client, pid, "runtime/koloni.pdf").status_code == 404
    assert reveal(client, pid, "runtime").status_code == 404
    assert open_file(client, pid, "runtime/koloni.pdf").status_code == 404
    assert started == []


def test_only_from_the_apps_own_page_with_its_key(client, project, started):
    path = "reports/sales-review.pptx"
    for ask in (reveal, open_file):
        assert ask(client, project, path, headers=NO_ORIGIN).status_code == 403
        assert (
            ask(client, project, path, headers={"Origin": "http://evil.example"}).status_code == 403
        )
        keyless = {**OWN, "X-KOLONI-Key": ""}
        assert ask(client, project, path, headers=keyless).status_code == 401
    assert started == []


def test_another_projects_id_reaches_none_of_this_ones_files(client, project, tmp_path, started):
    other = tmp_path / "other"
    other.mkdir()
    oid = client.post("/api/projects", json={"root_path": str(other)}).json()["id"]
    for ask in (reveal, open_file):
        assert ask(client, oid, "reports/sales-review.pptx").status_code == 404
        assert ask(client, uuid.uuid4().hex, "reports/sales-review.pptx").status_code == 404
    assert started == []


# --- Open ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name", [f"doc{suffix}" for suffix in sorted(opening.OPENED)] + ["SCAN.PDF"]
)
def test_a_document_is_opened_with_its_own_program(client, project, project_dir, started, name):
    (project_dir / name).write_bytes(b"x")
    answer = open_file(client, project, name)
    assert answer.status_code == 204, answer.text
    expected = expected_open((project_dir / name).resolve())
    assert [call[:2] for call in started] == [expected]


@pytest.mark.parametrize(
    "name",
    [f"tool{suffix}" for suffix in REFUSED_SUFFIXES]
    + ["Makefile", "report.pdf.exe", "deck.pptx.bat", "SETUP.EXE", "run.Bat", "notes.Js"],
)
def test_anything_but_a_document_is_never_opened(client, project, project_dir, started, name):
    (project_dir / name).write_bytes(b"MZ")
    answer = open_file(client, project, name)
    assert (answer.status_code, answer.json()["detail"]) == (400, opening.ONLY_DOCUMENTS)
    # (Show in folder runs nothing of it: that is still offered)
    assert reveal(client, project, name).status_code == 204
    assert [call[0] for call in started] == ["popen"]


@pytest.mark.parametrize(
    "path", ["sub", "a.pdf.", "a.pdf ", "a.pdf:x", "missing.pdf", ".env", "../x.pdf"]
)
def test_open_refuses_a_folder_and_what_is_no_plain_file_of_the_project(
    client, project, started, path
):
    assert open_file(client, project, path).status_code in (400, 404)
    assert started == []


# --- what the system could not do, and paths of every system's form ---------------------------


def test_a_system_that_cannot_start_it_is_said_so_not_an_internal_error(
    client, project, project_dir, monkeypatch
):
    def cannot(*args, **kwargs):
        raise FileNotFoundError(2, "No such file or directory")

    monkeypatch.setattr(opening, "popen", cannot)
    monkeypatch.setattr(opening, "startfile", cannot)
    (project_dir / "a.pdf").write_bytes(b"%PDF-1.4")
    for answer in (reveal(client, project, "a.pdf"), open_file(client, project, "a.pdf")):
        assert answer.status_code == 409, answer.text
        assert answer.json()["detail"].startswith("your system ")
        assert "No such file or directory" in answer.json()["detail"]


@pytest.mark.parametrize(
    ("path", "handed"),
    [
        (PureWindowsPath("C:\\Users\\me\\my project\\deck (2).pptx"), True),
        (PureWindowsPath("D:\\work\\Rapor_İş.pdf"), True),  # (letters of any script)
        (PureWindowsPath("\\\\server\\share\\deck.pptx"), False),  # a network share
        (PureWindowsPath("C:\\work\\a,b\\deck.pptx"), False),  # a comma anywhere, the root's too
        (PureWindowsPath("C:\\work\\a&b.pptx"), False),
        (PureWindowsPath("C:\\work\\%TEMP%\\a.pdf"), False),
        (PureWindowsPath("C:\\work\\-x\\a.pdf"), False),
        (PureWindowsPath("work\\a.pdf"), False),  # not from a drive
        (PurePosixPath("/home/me/project/deck.pptx"), True),
        (PurePosixPath("/private/var/folders/x/deck.pptx"), True),
        (PurePosixPath("/home/me/it's/deck.pptx"), False),
        (PurePosixPath("/home/me/-rf/deck.pptx"), False),
        (PurePosixPath("home/me/deck.pptx"), False),
    ],
)
def test_only_a_path_from_a_drive_or_root_of_plain_characters_is_handed_on(path, handed):
    assert (opening.refusal(path) is None) is handed


@pytest.mark.parametrize(
    "path",
    [
        ".koloni/worktrees/0123456789ab/coder/tree/deck.pptx",  # an agent's working copy, before Take in
        ".koloni/copies/0123456789ab/coder/tree/deck.pptx",
        ".koloni/browser/x.pdf",
        ".git/hooks/h.png",
        ".git/x.pdf",
        "sub/.git/x.pdf",
        ".KOLONI/COPIES/x.pdf",  # (in any case: as Windows and macOS open it)
        ".koloni",
    ],
)
def test_koloni_s_and_git_s_own_folders_are_neither_shown_nor_opened(
    client, project, project_dir, started, path
):
    target = project_dir / path
    if path != ".koloni":
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"%PDF-1.4")
    for ask in (reveal, open_file):
        answer = ask(client, project, path)
        assert answer.status_code == 404, (ask.__name__, answer.text)
    assert started == []


SHOTS = ".koloni/browser/shots"


@pytest.fixture
def shots(project_dir):
    folder = project_dir / SHOTS
    folder.mkdir(parents=True)
    return folder


@pytest.mark.parametrize("name", ["32d7d585-61f5baba.png", "önce-phone.JPG"])
def test_a_screenshot_of_kolonis_own_is_shown_and_opened(
    client, project, project_dir, shots, started, name
):
    # (K366: More's two entries did nothing for the browser's own pictures but say "not shown")
    (shots / name).write_bytes(b"\x89PNG")
    real = (shots / name).resolve()
    for ask in (reveal, open_file):
        answer = ask(client, project, f"{SHOTS}/{name}")
        assert answer.status_code == 204, (ask.__name__, answer.text)
    assert started[0][1] == opening.reveal_command(real, sys.platform)
    assert started[1][:2] == expected_open(real)


@pytest.mark.parametrize(
    "path",
    [
        ".koloni/browser/profile/x.png",
        ".koloni/browser/x.png",
        ".koloni/browser/shots/sub/x.png",
        ".koloni/browser/shots/x.png/x.png",  # (a folder of a picture's name)
        ".koloni/browser/shots/x.pdf",  # (a document KOLONİ's browser saves none of)
        ".koloni/browser/shots/x.html",
        ".koloni/browser/shots/x",
        ".koloni/browser/shots",
        ".koloni/browser/shots/../profile/x.png",
        ".koloni/browser/shots/./x.png",
        ".koloni//browser/shots/x.png",
        ".koloni/browser/shots/x.png.",
        ".koloni/browser/shots/x.png ",
        ".koloni/browser/shots./x.png",
        ".koloni/browser/shots/x.png:y.png",
        ".koloni/browser/shots/-x.png",
        ".koloni/browser/shots/a,b.png",
        ".koloni/worktrees/0123456789ab/coder/tree/.koloni/browser/shots/x.png",
        "sub/.koloni/browser/shots/x.png",
        ".git/browser/shots/x.png",
        ".KOLONI/browser/shots/x.png",
        ".koloni/Browser/shots/x.png",
        ".koloni/browser/SHOTS/x.png",
    ],
)
def test_what_only_looks_like_a_screenshot_is_refused(
    client, project, project_dir, shots, started, path
):
    # (each is there where this system can hold it - a file, but for the folder itself - so it is
    # refused by where it is, not by its absence)
    target = project_dir / path
    if ".." not in path and path != SHOTS:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"\x89PNG")
        except OSError:
            assert path.endswith(":y.png")  # (a name this system holds no file by)
    for ask in (reveal, open_file):
        answer = ask(client, project, path)
        assert answer.status_code in (400, 404), (ask.__name__, answer.text)
    # (nor the folder that has a picture's name)
    if path.endswith("x.png/x.png"):
        assert reveal(client, project, f"{SHOTS}/x.png").status_code == 404
    assert started == []


def test_no_link_junction_or_second_name_in_the_screenshots_leads_out(
    client, project, project_dir, shots, tmp_path, started
):
    away = tmp_path / "away"
    away.mkdir()
    (away / "x.png").write_bytes(b"\x89PNG")
    junction(shots / "out", away)
    junction(shots / "out.png", away)
    os.link(away / "x.png", shots / "hard.png")
    paths = [f"{SHOTS}/{name}" for name in ("out/x.png", "out.png", "hard.png")]
    try:
        (shots / "soft.png").symlink_to(away / "x.png")
        paths.append(f"{SHOTS}/soft.png")
    except OSError:
        pass  # (Windows lets not every account make one)
    for path in paths:
        for ask in (reveal, open_file):
            answer = ask(client, project, path)
            assert answer.status_code == 404, (ask.__name__, path, answer.text)
    assert started == []


@pytest.mark.parametrize("at", ["shots", "browser"])
def test_a_screenshots_folder_that_is_itself_a_junction_leads_nowhere(
    client, project, project_dir, tmp_path, started, at
):
    # (inside the project too: the profile's folder under the screenshots' name)
    profile = project_dir / ".koloni" / "profile"
    (profile / "shots").mkdir(parents=True)
    for folder in (profile, profile / "shots"):
        (folder / "x.png").write_bytes(b"\x89PNG")
    link = project_dir / (SHOTS if at == "shots" else ".koloni/browser")
    link.parent.mkdir(parents=True, exist_ok=True)
    junction(link, profile)
    for ask in (reveal, open_file):
        assert ask(client, project, f"{SHOTS}/x.png").status_code == 404
    assert started == []


@pytest.mark.skipif(sys.platform != "win32", reason="8.3 names are Windows's")
def test_a_screenshot_by_its_short_name_is_refused(client, project, shots, started):
    import ctypes

    long = shots / "a long name of a picture.png"
    long.write_bytes(b"\x89PNG")
    held = ctypes.create_unicode_buffer(1024)
    ctypes.windll.kernel32.GetShortPathNameW(str(long), held, 1024)
    short = Path(held.value).name
    if short == long.name:
        pytest.skip("this disk keeps no short names")
    for ask in (reveal, open_file):
        assert ask(client, project, f"{SHOTS}/{short}").status_code == 404
    assert started == []


def test_what_is_refused_is_said_in_words(client, project, project_dir, started):
    # (K366: a red "not shown" under the title)
    (project_dir / ".git").mkdir()
    (project_dir / ".git" / "x.png").write_bytes(b"\x89PNG")
    os.link(project_dir / "reports" / "sales-review.pptx", project_dir / "second.pptx")
    for path, why in ((".git/x.png", opening.OWN_FOLDER), ("second.pptx", opening.OTHER_NAMES)):
        for ask in (reveal, open_file):
            answer = ask(client, project, path)
            assert (answer.status_code, answer.json()["detail"]) == (404, why)
            assert why.startswith("KOLONİ did not do this: ")
    assert started == []


def test_a_name_kept_in_nfd_is_handed_on_as_it_is(client, project, project_dir, started):
    # (macOS keeps "çay" as "c" and a combining cedilla: read in NFC, handed on unchanged)
    name = "c\u0327ay.pdf"
    (project_dir / name).write_bytes(b"%PDF-1.4")
    assert reveal(client, project, name).status_code == 204
    real = (project_dir / name).resolve()
    assert started[0][1] == opening.reveal_command(real, sys.platform)


@pytest.mark.parametrize(
    ("path", "why"),
    [
        (PurePosixPath("/Users/me/c\u0327ay.pdf"), None),
        (PureWindowsPath("C:\\Users\\me\\c\u0327ay.pdf"), None),
        (PureWindowsPath("\\\\server\\share\\x.pdf"), opening.SHARE),
        (PureWindowsPath("\\\\?\\C:\\x.pdf"), opening.SHARE),
        (PureWindowsPath("C:\\a,b\\x.pdf"), opening.CANNOT),
    ],
)
def test_each_refusal_says_its_own_reason(path, why):
    assert opening.refusal(path) == why
