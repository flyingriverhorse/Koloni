"""The code of a learned repository or folder, scanned with no model (`app.memory.code_map`): what
each file defines, imports and is imported by, a name's callers by file:line, its tests by name;
recall answers from it."""

import json
import os

from app.memory import code_map, knows

LIB = {"topic": "Lib", "sources": ["repo: https://github.com/o/lib"]}
KEPT = "knowledge/lib/code"  # (in `.koloni/`: `knowledge.KEPT` of LIB)
FILES = {
    "pkg/__init__.py": "",
    "pkg/util.py": "import os\n\n\ndef foo(x):\n    return x\n\n\nclass Bar:\n    pass\n",
    "pkg/main.py": (
        "from pkg.util import foo\nfrom . import util\n\n\n"
        "def run():\n    return foo(1) + util.foo(2)\n"
    ),
    "tests/test_util.py": "from pkg.util import foo\n\n\ndef test_foo():\n    assert foo(3) == 3\n",
    "web/api.ts": (
        "export function fetchAll() {\n  return helper()\n}\nfunction helper() {\n  return 1\n}\n"
    ),
    "web/page.tsx": "import { fetchAll } from './api'\nexport const Page = () => fetchAll()\n",
    "web/page.test.tsx": "import { Page } from './page'\ntest('page', () => Page())\n",
    # Never read: a secret's name, others' code, KOLONİ's own folder.
    "credentials.py": "def leaked():\n    pass\n",
    "node_modules/lib/index.js": "export function hidden() {}\n",
    ".koloni/tmp/x.py": "def scratch():\n    pass\n",
}


def _project(project_dir) -> str:
    (project_dir / "hello.py").unlink()
    for rel, body in FILES.items():
        (project_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        (project_dir / rel).write_text(body, encoding="utf-8")
    return str(project_dir.resolve())


def _scan(root: str) -> dict:
    """The files of `_project` scanned as LIB's clone is."""
    return code_map.scan(root, root, KEPT)


def test_a_scan_finds_defs_imports_callers_and_tests_and_skips_secrets(project_dir):
    root = _project(project_dir)
    record = _scan(root)
    graph = code_map.graph(root, KEPT)
    assert graph is not None
    assert set(graph["files"]) == {rel for rel in FILES if rel.startswith(("pkg", "tests", "web"))}
    assert graph["files"]["pkg/util.py"]["defs"] == [["foo", "function", 4], ["Bar", "class", 8]]
    # Calls by plain and attribute name, one a line; a name's callers by file:line.
    assert graph["callers"]["foo"] == ["pkg/main.py:6", "tests/test_util.py:5"]
    assert graph["imports"]["pkg/main.py"] == ["pkg/util.py"]  # (`from . import util` too)
    assert graph["imported_by"]["pkg/util.py"] == ["pkg/main.py", "tests/test_util.py"]
    assert graph["tests"]["pkg/util.py"] == ["tests/test_util.py"]
    # JS/TS: exports, functions, relative imports, calls, a test by its name.
    assert graph["files"]["web/api.ts"]["defs"] == [
        ["fetchAll", "function", 1],
        ["helper", "function", 4],
    ]
    assert graph["callers"]["helper"] == ["web/api.ts:2"]
    assert graph["callers"]["fetchAll"] == ["web/page.tsx:2"]
    assert graph["imports"]["web/page.tsx"] == ["web/api.ts"]
    assert graph["tests"]["web/page.tsx"] == ["web/page.test.tsx"]
    assert (record["scanned"], record["symbols"]) == (7, 7)
    assert "credentials.py" not in json.dumps(record)
    assert code_map.section("pkg/util.py", graph) == (
        "pkg/util.py: defines foo (4), Bar (8) · imported by pkg/main.py, tests/test_util.py"
        " · tests: tests/test_util.py"
    )


def test_a_rescan_reads_only_the_changed_files(monkeypatch, project_dir):
    root = _project(project_dir)
    _scan(root)
    read = []
    facts = code_map._facts
    monkeypatch.setattr(code_map, "_facts", lambda root, rel: read.append(rel) or facts(root, rel))
    util = project_dir / "pkg" / "util.py"
    util.write_text(FILES["pkg/util.py"] + "\n\ndef baz():\n    return foo(0)\n", encoding="utf-8")
    stamp = util.stat().st_mtime_ns + 10**9  # (a tick Windows sees)
    os.utime(util, ns=(stamp, stamp))
    (project_dir / "web" / "api.ts").unlink()
    _scan(root)
    assert read == ["pkg/util.py"]
    graph = code_map.graph(root, KEPT)
    assert graph is not None and "web/api.ts" not in graph["files"]
    assert graph["callers"]["foo"] == ["pkg/main.py:6", "pkg/util.py:13", "tests/test_util.py:5"]


def test_a_question_finds_who_calls_a_name_and_where_it_is(project_dir):
    root = _project(project_dir)
    _scan(root)
    found = knows.looked_up(root, [LIB], "who calls `foo`?")
    assert found.startswith(knows.LOOKED)
    assert (
        "/code/files/pkg/util.py.md:4\n`foo` is defined at pkg/util.py:4\ncallers 1: pkg/main.py:6\n"
        "tests: tests/test_util.py:5"
    ) in found
    # A question in words: the files whose line shares them.
    assert "web/page.tsx" in [
        where for where, _part in code_map.lookup(root, "the page tests", KEPT)
    ]


# --- review: big and generated files, a broken graph, its size ------------------------------------


def test_a_big_python_file_is_read_line_by_line_and_a_generated_one_is_skipped(
    monkeypatch, project_dir
):
    root = _project(project_dir)
    big = (
        "import os\nfrom pkg.util import (\n    foo,\n)\nimportant = 1\n\n\n"
        "def huge():\n    return foo(1)\n\n\nclass Big:\n    def inner(self):\n        pass\n"
    )
    (project_dir / "pkg" / "big.py").write_text(big + "#" * 200, encoding="utf-8")
    (project_dir / "pkg" / "msg_pb2.py").write_text("def made():\n    pass\n", encoding="utf-8")
    (project_dir / "pkg" / "orm.py").write_text(
        "# Generated by Django 5.0\ndef up():\n    pass\n", encoding="utf-8"
    )
    monkeypatch.setattr(code_map, "MAX_PARSED", len(big))
    parsed, python = [], code_map._python
    monkeypatch.setattr(code_map, "_python", lambda text: parsed.append(text) or python(text))
    record = _scan(root)
    graph = code_map.graph(root, KEPT)
    assert graph is not None and parsed and not any("class Big" in one for one in parsed)
    assert graph["files"]["pkg/big.py"]["defs"] == [["huge", "function", 8], ["Big", "class", 12]]
    assert (
        graph["imports"]["pkg/big.py"] == ["pkg/util.py"]
        and "pkg/big.py:9" in graph["callers"]["foo"]
    )
    skipped = {one["source"]: one["why"] for one in record["skipped"]}
    assert skipped == {"pkg/msg_pb2.py": "it looks generated", "pkg/orm.py": "it looks generated"}


def test_a_graph_not_of_a_scans_shape_is_read_as_none(project_dir):
    root = _project(project_dir)
    code = project_dir / ".koloni" / KEPT
    code.mkdir(parents=True)
    for broken in (
        '{"files": {"pkg/util.py": {"defs": 5}}, "imports": {}, "imported_by": {}, '
        '"callers": {}, "tests": {}}',
        "[1, 2]",
        '{"files": {',
    ):
        (code / "graph.json").write_text(broken, encoding="utf-8")
        assert knows.looked_up(root, [LIB], "who calls foo") == knows.NOT_LOOKED
    # And a scan reads every file again, over it.
    assert _scan(root)["scanned"] == 7


def test_a_graph_past_its_cap_keeps_fewer_callers_and_is_read_at_the_next_rescan(
    monkeypatch, project_dir
):
    root = _project(project_dir)
    (project_dir / "many.py").write_text(
        "from pkg.util import foo\n" + "foo(1); foo(2)\n" * 60 + "print(len([]))\n",
        encoding="utf-8",
    )
    _scan(root)
    whole = (project_dir / ".koloni" / KEPT / "graph.json").stat().st_size
    assert code_map.graph(root, KEPT)["files"]["many.py"]["calls"]["foo"] == list(range(2, 62))
    monkeypatch.setattr(code_map, "MAX_GRAPH", whole - 1)
    (project_dir / "many.py").touch()
    stamp = (project_dir / "many.py").stat().st_mtime_ns + 10**9
    os.utime(project_dir / "many.py", ns=(stamp, stamp))
    _scan(root)
    graph = code_map.graph(root, KEPT)
    assert graph is not None and len(graph["callers"]["foo"]) == code_map.MOST_CALLERS
    assert graph["callers_count"]["foo"] == 62 and "len" not in graph["files"]["many.py"]["calls"]
    said = code_map.lookup(root, "who calls foo", KEPT)[0][1]  # (the count of every one, tests too)
    assert "callers 62: many.py:2," in said and said.count("many.py") == 20 and "(+12 more)" in said
    monkeypatch.setattr(code_map, "_facts", None)  # (no file is read again)
    _scan(root)


def test_methods_and_self_calls_are_found_and_a_shared_name_is_maybe(project_dir):
    """B-371: a class's methods (`Class.method`, and the bare name), `self.x()` and `this.x()`
    calls as their callers - said "maybe" where two definitions share the name."""
    root = _project(project_dir)
    (project_dir / "server.py").write_text(
        "class Handler:\n    def _json(self, data):\n        return data\n\n"
        "    def do_GET(self):\n        return self._json(1)\n\n\n"
        "class NotesStore:\n    async def save(self):\n        pass\n\n\n"
        "def serve(handler):\n    return handler._json(2)\n",
        encoding="utf-8",
    )
    (project_dir / "web" / "store.ts").write_text(
        "export class Store {\n  constructor() {\n    this.load()\n  }\n\n"
        "  async load(): Promise<void> {\n    if (this.ready) {\n      return\n    }\n  }\n}\n"
        "class Other {\n  save() {\n    return 1\n  }\n}\n",
        encoding="utf-8",
    )
    _scan(root)
    graph = code_map.graph(root, KEPT)
    assert graph is not None and graph["version"] == code_map.VERSION
    assert graph["files"]["server.py"]["defs"] == [
        ["Handler", "class", 1],
        ["Handler._json", "method", 2],
        ["Handler.do_GET", "method", 5],
        ["NotesStore", "class", 9],
        ["NotesStore.save", "method", 10],
        ["serve", "function", 14],
    ]
    assert graph["files"]["web/store.ts"]["defs"] == [
        ["Store", "class", 1],
        ["Store.constructor", "method", 2],
        ["Store.load", "method", 6],
        ["Other", "class", 12],
        ["Other.save", "method", 13],
    ]
    assert graph["callers"]["_json"] == ["server.py:6", "server.py:15"]
    assert graph["callers"]["load"] == ["web/store.ts:3"]
    assert code_map.section("server.py", graph).startswith(
        "server.py: defines Handler (1), NotesStore (9), serve (14), Handler._json (2)"
    )
    for asked in ("Who calls _json?", "Handler._json"):
        said = code_map.lookup(root, asked, KEPT)[0][1]
        assert "is defined at server.py:2\ncallers 2: server.py:6, server.py:15" in said, said
    # Two `save`s: their callers are only maybe each one's.
    (project_dir / "app.py").write_text("def go(store):\n    store.save()\n", encoding="utf-8")
    _scan(root)
    said = code_map.lookup(root, "who calls save", KEPT)[0][1]
    assert "callers 1 (maybe: 2 are named `save`): app.py:2" in said
    assert (
        "`NotesStore.save` is defined at server.py:10\n"
        in code_map.lookup(root, "NotesStore.save", KEPT)[0][1]
    )


def test_a_graph_of_an_older_scan_is_read_again_whole(project_dir):
    root = _project(project_dir)
    _scan(root)
    path = project_dir / ".koloni" / KEPT / "graph.json"
    older = json.loads(path.read_text(encoding="utf-8"))
    del older["version"]
    older["files"]["pkg/util.py"]["defs"] = []
    path.write_text(json.dumps(older), encoding="utf-8")
    assert _scan(root)["symbols"] == 7
