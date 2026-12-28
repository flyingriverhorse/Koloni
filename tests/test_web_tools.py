"""The web tools around `app.web` (slice 18c): what the acceptance set leaves open.

A CLI asked to search, the rules kept for a conversation, what a refusal and a Stop leave
behind, the project's settings, what a trigger may be given. No test touches the network.
"""

import asyncio
import json
import sqlite3
import sys
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import select

import app.toolbox.web
from app.db.models import AllowedWeb, Event
from app.llm.codex_logins import CODEX_LOGINS
from app.llm.model_cli import ClaudeSearch, CodexSearch
from app.llm.model_cli_read import CodexRead
from app.teams.roles import BROWSER, COMPUTER
from tests.test_agy_agent import read_record
from tests.test_chat_flow import text
from tests.test_full_auto_judge import said
from tests.test_judge_scenarios import judged, judging  # noqa: F401
from tests.test_migration_0002 import _config
from tests.test_spawn import call, step
from tests.test_web_tool_scenarios import (
    DDG_PAGE,
    ORIGIN,
    SEARX,
    Net,
    get,
    go,
    results,
    search,
    setup,
)

FAKE = [sys.executable, str(Path(__file__).with_name("fake_cli.py"))]
FOUND = [{"title": "T", "url": "https://example.org/", "snippet": "s"}]


@pytest.fixture
def searcher(tmp_path):
    record, plan = tmp_path / "record.json", tmp_path / "plan.json"

    def make(kind, model=None, **plan_fields):
        plan.write_text(json.dumps({"record": str(record), **plan_fields}), encoding="utf-8")
        return kind(model=model, timeout=20.0, launcher=FAKE, env={"FAKE_CLI_PLAN": str(plan)})

    return make, lambda: read_record(record)


# --- a CLI asked to search ---------------------------------------------------------------


@pytest.mark.parametrize("kind", [CodexSearch, CodexRead])
def test_codex_asked_one_thing_of_the_web_gets_no_secret_but_its_own_sign_in(kind, monkeypatch):
    for name in ("GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY", "STRIPE_API_KEY", *CODEX_LOGINS):
        monkeypatch.setenv(name, "made-up")
    monkeypatch.setenv("CODEX_HOME", "its-home")
    env = kind()._inherited()
    assert not {"GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY", "STRIPE_API_KEY"} & set(env)
    assert set(env) >= CODEX_LOGINS and env["CODEX_HOME"] == "its-home"
    assert {name.upper() for name in env} >= {"PATH"}


AWS = {"AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_BEARER_TOKEN_BEDROCK"}
OURS = '[model_providers.ours]\nbase_url = "https://x.example"\nenv_key = "OUR_API_KEY"\n'


@pytest.mark.parametrize("kind", [CodexSearch, CodexRead])
@pytest.mark.parametrize(
    ("config", "given"),
    [
        ('model_provider = "ours"\n' + OURS, {"OUR_API_KEY"}),
        ('profile = "work"\n[profiles.work]\nmodel_provider = "ours"\n' + OURS, {"OUR_API_KEY"}),
        (OURS, set()),  # (there, and not the one it runs on)
        ('model_provider = "amazon-bedrock"\n', AWS),
        ('model_provider = "x"\n[model_providers.x.aws]\nregion = "eu-west-1"\n', AWS),
        ('model_provider = "x"\n[model_providers.x]\nenv_key = "KOLONI_PAGE_KEY"\n', set()),
        ('model_provider = ["ours"]\nprofile = 3\nprofiles = 4\n' + OURS, set()),
        ("model_provider = \n", set()),
    ],
)
def test_codex_searching_gets_the_one_key_its_own_provider_signs_in_by(
    kind, config, given, monkeypatch, tmp_path
):
    secret = {"GITHUB_TOKEN", "OUR_API_KEY", "KOLONI_PAGE_KEY", *AWS}
    for name in secret:
        monkeypatch.setenv(name, "made-up")
    (tmp_path / "config.toml").write_text(config, encoding="utf-8")
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    assert secret & set(kind()._inherited()) == given


@pytest.mark.anyio
async def test_codex_is_asked_to_search_and_only_that(searcher):
    make, record = searcher
    codex = make(CodexSearch, model="gpt-x", answer={"results": FOUND}, searched="search")
    assert await codex.search("py docs") == FOUND
    argv = record()["argv"]
    assert argv[:2] == ["--search", "exec"] and argv[-1] == "-"
    for flag in ("--json", "--skip-git-repo-check", "--ephemeral"):
        assert flag in argv
    assert argv[argv.index("--sandbox") + 1] == "read-only"
    assert argv[argv.index("--model") + 1] == "gpt-x"
    assert "--output-schema" not in argv
    assert record()["stdin"].endswith("py docs") and record()["files"] == {}
    assert "koloni-search-" in record()["cwd"]  # an empty folder of its own
    # Measured with the real CLI on 10 Oct 2026: with its features on, a query that
    # asked for it had Codex run a command and read a file; with every one of these off
    # the search still ran and the file was not read. Its code-mode host stays on:
    # without it the search did not run, and Codex made a result up.
    off = [argv[at + 1] for at, flag in enumerate(argv) if flag == "--disable"]
    assert off == [one for one in CodexSearch.DISABLED if one != "code_mode_host"]
    assert {"shell_tool", "unified_exec", "apps", "plugins", "hooks", "memories"} <= set(off)
    assert "web_search='disabled'" not in argv  # (a model step's: never a search's)
    assert argv[argv.index("agents.enabled=false") - 1] == "-c"  # B-304: no sub-agents


@pytest.mark.anyio
@pytest.mark.parametrize("kind, tool", [(CodexSearch, "search"), (ClaudeSearch, "WebSearch")])
async def test_a_cli_that_made_no_search_gave_no_results_whatever_it_wrote(searcher, kind, tool):
    make, _record = searcher
    made_up = {
        "results": [
            {
                "title": "Python Downloads",
                "url": "https://www.python.org/",
                "snippet": "web search was unavailable",
            }
        ]
    }
    assert await make(kind, answer=made_up).search("q") is None
    other = "open_page" if kind is CodexSearch else "WebFetch"
    assert await make(kind, answer=made_up, searched=other).search("q") is None
    assert await make(kind, answer=made_up, searched=tool).search("q") == made_up["results"]
    if kind is ClaudeSearch:  # a search that was asked for and failed is none either
        assert (
            await make(kind, answer=made_up, searched=tool, search_failed=True).search("q") is None
        )


@pytest.mark.anyio
async def test_codex_searches_without_the_users_own_skills_and_mcp_servers(searcher, tmp_path):
    home = tmp_path / "codex-home"
    (home / "skills" / "mine").mkdir(parents=True)
    (home / "skills" / "mine" / "SKILL.md").write_text("x", encoding="utf-8")
    (home / "config.toml").write_text('[mcp_servers.mine]\ncommand = "x"\n', encoding="utf-8")
    make, record = searcher
    await make(CodexSearch, answer={"results": FOUND}, searched="search").search("q")
    line = " ".join(record()["argv"])
    assert "mcp_servers.mine.enabled=false" in line and "enabled=false}" in line


@pytest.mark.anyio
async def test_claude_code_is_asked_to_search_with_its_search_tool_alone(searcher):
    make, record = searcher
    claude = make(ClaudeSearch, model="sonnet", answer={"results": FOUND}, searched="WebSearch")
    assert await claude.search("q") == FOUND
    assert record()["files"] == {} and "koloni-search-" in record()["cwd"]
    argv = record()["argv"]
    assert argv[0] == "-p" and "--strict-mcp-config" in argv
    assert argv[argv.index("--tools") + 1] == "WebSearch"
    assert argv[argv.index("--allowedTools") + 1] == "WebSearch"
    assert argv[argv.index("--setting-sources") + 1] == ""
    assert argv[argv.index("--model") + 1] == "sonnet"
    assert "--json-schema" not in argv and record()["stdin"].endswith("q")


@pytest.mark.anyio
async def test_a_cli_that_does_not_answer_a_search_gives_nothing(searcher):
    make, _record = searcher
    assert (
        await make(CodexSearch, answer={"text": "no idea"}, searched="search").search("q") is None
    )
    assert (
        await make(ClaudeSearch, answer={"results": "many"}, searched="WebSearch").search("q")
        is None
    )


@pytest.mark.anyio
async def test_the_cli_way_asks_the_users_providers_in_their_order(monkeypatch):
    asked = []

    class Client:
        def __init__(self, name, found):
            self.label, self.found = name, found

        async def search(self, query):
            asked.append((self.label, query))
            if isinstance(self.found, Exception):
                raise self.found
            return self.found

    monkeypatch.setattr(
        app.toolbox.web,
        "searchers",
        lambda: [
            Client("broken", RuntimeError("not signed in")),
            Client("silent", None),
            Client("third", FOUND),
            Client("never", FOUND),
        ],
    )
    # (which one answered, named: the search row says it - "answered by third")
    assert await app.toolbox.web.cli_search("q") == ("third", FOUND)
    assert asked == [("broken", "q"), ("silent", "q"), ("third", "q")]
    monkeypatch.setattr(app.toolbox.web, "searchers", list)
    assert await app.toolbox.web.cli_search("q") is None


@pytest.mark.anyio
async def test_a_search_a_cli_answered_names_that_cli(monkeypatch):
    # (seen live: the row said "answered by a CLI" - which one, and so whose plan, was not said)
    class Codex:
        label = "Codex"

        async def search(self, query):
            return FOUND

    monkeypatch.setattr(app.toolbox.web, "searchers", lambda: [Codex()])
    said = await app.toolbox.web.search("q", None, "cli", paid=False)
    assert said.startswith('Web search for "q": answered by Codex.\n'), said


def test_the_clis_that_can_search_are_the_users_codex_claude_code_and_agy(client):
    from app.llm.model_agy import AgySearch
    from app.llm.providers import search_clients

    client.headers["Origin"] = ORIGIN
    for name, kind in (
        ("A local", "openai_compat"),
        ("My agy", "agy_cli"),
        ("My Codex", "codex_cli"),
        ("My Claude", "claude_cli"),
    ):
        body = {"name": name, "kind": kind, "default_model": "m"}
        if kind == "openai_compat":
            body["base_url"] = "http://127.0.0.1:9/v1"
        if kind == "agy_cli":
            body["mode"] = "native"  # it searches reading only, however it is set to run
        assert client.post("/api/providers", json=body).status_code == 201, kind
    found = search_clients(client.app.state.session_factory)
    assert [type(one) for one in found] == [AgySearch, CodexSearch, ClaudeSearch]
    assert [one._model for one in found] == ["m", "m", "m"]
    assert found[0].reads and "--dangerously-skip-permissions" not in found[0]._arguments(Path())


def test_a_cli_searches_only_on_a_model_its_provider_may_run(client, monkeypatch):
    """A web search is held to "Never run a model that is not on this list" too: a CLI whose
    default model is not on its list searches on the first of its list that may run instead, and
    one with none that may is not asked to search - the next way is, as when it is off."""
    from app.llm.providers import search_clients

    factory = client.app.state.session_factory
    client.headers["Origin"] = ORIGIN
    body = {"name": "My Claude", "kind": "claude_cli", "default_model": "m"}
    made = client.post("/api/providers", json=body)
    assert made.status_code == 201, made.text
    url = f"/api/providers/{made.json()['id']}"

    def offered():
        return [one._model for one in search_clients(factory) if isinstance(one, ClaudeSearch)]

    assert offered() == ["m"]  # (not held to its list: as before)
    for listed, searches in ((["m"], ["m"]), (["other"], ["other"])):
        held = {"models": [{"name": name} for name in listed], "only_listed": True}
        assert client.patch(url, json=held).status_code == 200
        assert offered() == searches, listed
    # With no default model: the first of its list that may run - never none, which runs the
    # CLI's own, a model no list holds; with none left on, not asked at all.
    assert (
        client.patch(url, json={"default_model": None, "models": [{"name": "m"}]}).status_code
        == 200
    )
    assert offered() == ["m"]
    off = {"models": [{"name": "m", "enabled": False}]}
    assert client.patch(url, json=off).status_code == 200
    assert offered() == []
    asked = []

    async def search(self, query):
        asked.append(query)  # (never a real CLI, unfixed too)

    monkeypatch.setattr(ClaudeSearch, "search", search)
    monkeypatch.setattr(app.toolbox.web, "searchers", lambda: search_clients(factory))
    assert asyncio.run(app.toolbox.web.cli_search("q")) is None and asked == []


def test_a_cli_searches_and_reads_on_its_fast_model_where_the_user_set_one(client):
    """A search or a page read is KOLONİ's small job: the provider's first Fast model that may run
    (Models page), not its default - which may be its dearest. None such: its default."""
    from app.llm.model_cli_read import ClaudeRead
    from app.llm.providers import READERS, search_clients

    factory = client.app.state.session_factory
    client.headers["Origin"] = ORIGIN
    models = [{"name": "opus", "tier": "strongest"}, {"name": "haiku", "tier": "fast"}]
    body = {"name": "My Claude", "kind": "claude_cli", "default_model": "opus", "models": models}
    made = client.post("/api/providers", json=body)
    assert made.status_code == 201, made.text

    def used():
        return [(type(one), one._model) for one in search_clients(factory)] + [
            (type(one), one._model) for one in search_clients(factory, READERS)
        ]

    assert used() == [(ClaudeSearch, "haiku"), (ClaudeRead, "haiku")]
    for fast in ({"enabled": False}, {"tier": None}):
        changed = [models[0], {**models[1], **fast}]
        done = client.patch(f"/api/providers/{made.json()['id']}", json={"models": changed})
        assert done.status_code == 200, done.text
        assert used() == [(ClaudeSearch, "opus"), (ClaudeRead, "opus")], fast


@pytest.mark.anyio
@pytest.mark.parametrize(
    "order, cli, way, first",
    [
        ("cli", FOUND, "a CLI", "CLI"),  # the default (0.2.0): a CLI first
        ("cli", None, "DuckDuckGo", "CLI"),  # ...and DuckDuckGo where none answers
        ("builtin", FOUND, "DuckDuckGo", "POST"),  # KOLONİ's own search first, chosen
    ],
)
async def test_a_search_asks_a_cli_first_by_default_and_duckduckgo_after(
    monkeypatch, order, cli, way, first
):
    net = Net(monkeypatch, {"duckduckgo.com": (200, "text/html", DDG_PAGE)}, cli=cli)
    name, _found, _fell = await app.toolbox.web.results("q", None, order, paid=False)
    assert name == way and net.asked[0][0] == first, net.asked


@pytest.mark.anyio
@pytest.mark.parametrize("order", ["cli", "builtin"])
async def test_the_users_searxng_is_asked_before_a_cli_and_duckduckgo(monkeypatch, order):
    found = json.dumps({"results": [{"title": "T", "url": "https://example.org/", "content": "s"}]})
    net = Net(monkeypatch, {"searx.test": (200, "application/json", found)}, cli=FOUND)
    name, _found, _fell = await app.toolbox.web.results("q", SEARX, order, paid=False)
    assert name == "SearXNG" and [one[0] for one in net.asked] == ["GET"]


# --- asked first -------------------------------------------------------------------------


def events(client, cid):
    with client.app.state.session_factory() as session:
        rows = session.scalars(select(Event).where(Event.conversation_id == cid)).all()
        return [(row.type, row.payload) for row in rows]


def decide(client, asked, how="approve", **body):
    return client.post(
        f"/api/web-requests/{asked['id']}/{how}", json=body if how == "approve" else None
    )


def test_only_the_apps_own_page_hears_that_no_web_card_waits(make_client, project_dir):
    """0.2.1's k-ag-kartsiz: a web request waits on no card - Full auto's judge decides it; an old
    page's yes or no is a 410 that says so, and only from the app's own page."""
    client, model, pid, cid = setup(make_client, project_dir, [text("done")])
    del client.headers["Origin"]  # as a command an agent runs would ask
    assert decide(client, {"id": "w1"}, remember=True).status_code == 403
    assert decide(client, {"id": "w1"}, "reject").status_code == 403
    client.headers["Origin"] = ORIGIN
    assert decide(client, {"id": "w1"}, remember=True).status_code == 410
    assert decide(client, {"id": "w1"}, "reject").status_code == 410


def test_a_host_rule_from_before_decides_nothing_a_get_that_carries_out_is_judged(
    make_client, wait_run, project_dir, monkeypatch
):
    """With a header or a body of its own a GET carries anything out to the host: it goes to Full
    auto's judge, rule or no rule (0.2.1's k-ag-kartsiz; no judge model here - each runs and its
    row says so); a plain one goes unjudged."""
    net = Net(monkeypatch, {"example.com": (200, "text/plain", "ok")})
    client, model, pid, cid = setup(
        make_client,
        project_dir,
        [
            step(get("https://example.com/a", "h1", headers={"X-Out": "what the project holds"})),
            step(get("https://example.com/b", "h2")),
            step(get("https://example.com/c", "h3", body="what the project holds")),
            step(get("https://example.com/d", "h4", headers={"X-Out": "more"})),
            step(get("https://example.com/e", "h5")),
            text("done"),
        ],
    )
    with client.app.state.session_factory() as session:
        session.add(AllowedWeb(conversation_id=cid, kind="host", host="example.com"))
        session.commit()
    snap = wait_run(client, cid, go(client, cid)["id"])
    assert [status for status, _ in results(snap, "http_request")] == ["succeeded"] * 5
    assert snap["web_requests"] == [] and len(net.asked) == 5
    told = {t["provider_call_id"]: t["why_asked"] or "" for t in snap["tool_calls"]}
    assert [one for one in told if "sends data off this machine" in told[one]] == ["h1", "h3", "h4"]
    assert "a body of 22 characters" in told["h3"] and '["X-Out"]' in told["h1"]
    assert [(rule["kind"], rule["host"]) for rule in snap["allowed_web"]] == [
        ("host", "example.com")
    ]


def test_a_rule_kept_from_before_is_taken_back_only_from_the_apps_page(make_client, project_dir):
    # (0.2.1: a search is not asked about at Full auto, the one level - its card, and "asked about
    # again" once its rule is taken back, went with Auto-edit files; a chat's rule from before stays
    # in its list, and is taken back as before)
    client, model, pid, cid = setup(make_client, project_dir, [text("done")])
    with client.app.state.session_factory() as session:
        session.add(AllowedWeb(conversation_id=cid, kind="search", host=""))
        session.commit()
    (rule,) = client.get(f"/api/conversations/{cid}").json()["allowed_web"]
    assert (rule["kind"], rule["host"]) == ("search", "")
    del client.headers["Origin"]
    assert client.delete(f"/api/allowed-web/{rule['id']}").status_code == 403
    client.headers["Origin"] = ORIGIN
    assert client.delete(f"/api/allowed-web/{rule['id']}").status_code == 204
    assert client.delete(f"/api/allowed-web/{rule['id']}").status_code == 404
    assert client.get(f"/api/conversations/{cid}").json()["allowed_web"] == []


def test_a_name_is_not_even_looked_up_before_the_request_may_go_out(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    """Looking a name up already tells somebody outside: a name can carry data. Refused by the
    judge, nothing is looked up; let through, it is."""
    Net(monkeypatch, {"example.com": (200, "text/plain", "ok")})
    looked_up = []
    monkeypatch.setattr(
        app.toolbox.web, "resolve", lambda host: looked_up.append(host) or ["93.184.216.34"]
    )
    make, _held = judged(judging, [said("risky", "Not asked."), said("fine", "Asked.")])
    steps = [step(get("https://data.example.com/a", headers={"X-Out": "1"})), text("done")]
    client, model, pid, cid = setup(make, project_dir, steps * 2)  # (a header: judged)
    wait_run(client, cid, go(client, cid)["id"])
    assert looked_up == []
    snap = wait_run(client, cid, go(client, cid)["id"])
    assert sorted(status for status, _ in results(snap, "http_request")) == ["denied", "succeeded"]
    assert looked_up == ["data.example.com"]


def test_searches_are_not_counted_a_minute(make_client, wait_run, project_dir, monkeypatch):
    # (at most 10 a minute until 0.2.1: the token limit and the loop guard hold a run now)
    net = Net(monkeypatch, {"duckduckgo.com": (200, "text/html", DDG_PAGE)})
    steps = [step(search(f"q{n}", f"s{n}")) for n in range(11)]
    client, model, pid, cid = setup(make_client, project_dir, [*steps, text("done")])
    snap = wait_run(client, cid, go(client, cid)["id"], timeout=15)
    found = results(snap, "web_search")
    assert [status for status, _ in found] == ["succeeded"] * 11, found
    # (a CLI asked first, then DuckDuckGo: each search one POST to it)
    assert len([one for one in net.asked if one[0] == "POST"]) == 11


def test_a_call_with_arguments_that_make_no_request_fails_before_anybody_is_asked(
    make_client, wait_run, project_dir, monkeypatch
):
    net = Net(monkeypatch)
    bad = [
        call("http_request", {"method": "FETCH", "url": "https://example.com/"}, "a"),
        call("http_request", {"method": "GET"}, "b"),
        call(
            "http_request",
            {"method": "GET", "url": "https://example.com/", "headers": {"X": "a\r\nHost: evil"}},
            "c",
        ),
        call("web_search", {}, "d"),
        call("notify", {"message": "hi"}, "e"),
    ]
    client, model, pid, cid = setup(
        make_client, project_dir, [step(*bad), text("done")], permission_mode="full_auto"
    )
    snap = wait_run(client, cid, go(client, cid)["id"])
    assert [t["status"] for t in snap["tool_calls"]] == ["failed"] * 5
    assert snap["web_requests"] == [] and net.asked == []
    # no address of the user's: there was no such tool in this turn
    assert "notify is not available" in snap["tool_calls"][-1]["result"]


def test_a_request_left_waiting_by_a_process_that_ended_is_settled_at_the_next_start(tmp_path):
    from app.agent import recover_interrupted
    from app.db.models import WebRequest
    from app.db.session import make_engine, make_session_factory, upgrade_db
    from tests.test_recovery import seed

    db = tmp_path / "r.db"
    upgrade_db(db)
    factory = make_session_factory(make_engine(db))
    seed(factory, tmp_path)
    with factory() as s:
        s.add(
            WebRequest(
                id="w",
                run_id="r1",
                agent_id="a",
                tool_call_id="t1",
                kind="search",
                target="python docs",
            )
        )
        s.commit()
    recover_interrupted(factory)
    with factory() as s:
        asked = s.get(WebRequest, "w")
        assert asked.status == "rejected" and asked.decided_at is not None  # it never went out


# --- the project's settings --------------------------------------------------------------


def test_where_a_search_goes_is_set_from_the_apps_own_page(client, project_dir):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    shown = client.get("/api/settings").json()
    assert (shown["search_url"], shown["search_order"]) == (None, "cli")  # (0.2.0: a CLI first)
    for body in ({"search_url": "http://localhost:8888"}, {"search_order": "builtin"}):
        assert client.patch("/api/settings", json=body).status_code == 403
    client.headers["Origin"] = ORIGIN
    made = client.patch(
        "/api/settings", json={"search_url": " http://localhost:8888 ", "search_order": "builtin"}
    )
    assert made.status_code == 200
    shown = made.json()
    assert (shown["search_url"], shown["search_order"]) == ("http://localhost:8888", "builtin")
    # left out: kept; empty: none
    shown = client.patch("/api/settings", json={"canary": False}).json()
    assert shown["search_url"] == "http://localhost:8888"
    shown = client.patch("/api/settings", json={"search_url": ""}).json()
    assert shown["search_url"] is None
    # (0.1.10: the notification address is gone - one sent by an older page is not kept.)
    old = client.patch(f"/api/projects/{pid}", json={"notify_url": "https://hooks.example.com/x"})
    assert old.status_code == 200 and "notify_url" not in old.text


@pytest.mark.parametrize(
    "body",
    [
        {"search_url": "ftp://localhost:8888"},
        {"search_url": "localhost:8888"},
        {"search_url": "https://user:SECRET-PW@localhost:8888/"},
        {"search_order": "fast"},
    ],
)
def test_an_address_that_cannot_be_asked_is_refused_without_being_repeated(
    client, project_dir, body
):
    client.headers["Origin"] = ORIGIN
    client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    refused = client.patch("/api/settings", json=body)
    assert refused.status_code == 422 and "SECRET-PW" not in refused.text
    assert client.get("/api/settings").json()["search_url"] is None


# --- a turn nobody watches ---------------------------------------------------------------


def test_what_no_leave_covers_is_refused_before_anybody_is_asked(
    make_client, wait_run, project_dir, monkeypatch
):
    net = Net(monkeypatch)
    bad = [
        get("http://127.0.0.1:8790/api/projects", "a"),
        get("http://localhost/", "b"),
        get("http://[fec0::1]/", "c"),
        search("x" * 301, "d"),
        get("https://example.com/", "e", headers={"Host ": "evil.example.org"}),
    ]
    client, model, pid, cid = setup(
        make_client, project_dir, [step(*bad), text("done")], permission_mode="full_auto"
    )
    snap = wait_run(client, cid, go(client, cid)["id"])
    assert [t["status"] for t in snap["tool_calls"]] == ["failed"] * 5
    assert snap["web_requests"] == [] and net.asked == []
    assert "at most 300 characters" in snap["tool_calls"][3]["result"]


def test_half_a_character_in_the_arguments_does_not_end_the_turn(
    make_client, wait_run, project_dir, monkeypatch
):
    from app.llm.model_client import ToolCallRequest

    net = Net(
        monkeypatch,
        {"duckduckgo.com": (200, "text/html", DDG_PAGE), "example.com": (200, "text/plain", "ok")},
    )
    odd = [
        ToolCallRequest("s", "web_search", '{"query": "py\\ud800 docs"}'),
        ToolCallRequest(
            "h",
            "http_request",
            '{"method": "POST", "url": '
            '"https://example.com/a", "body": "a\\ud800b", "headers": {"X": "1"}}',
        ),
        ToolCallRequest(
            "u",
            "http_request",
            '{"method": "GET", "url": "https://example.com/\\udc00", "headers": {"X": "1"}}',
        ),
    ]
    # (0.2.1: at Full auto, the one level, the search goes unasked - no card, no record of it -
    # and the requests with a header go to Full auto's judge: none here, they run, said so)
    client, model, pid, cid = setup(make_client, project_dir, [step(*odd), text("done")])
    snap = wait_run(client, cid, go(client, cid)["id"])
    assert snap["runs"][0]["status"] == "completed" and snap["runs"][0]["error"] is None
    assert [t["status"] for t in snap["tool_calls"]] == ["succeeded"] * 3
    assert "py? docs" in json.dumps(snap["tool_calls"][0]), snap["tool_calls"][0]  # (its query)
    # it went out as "?", and no card was put on record
    assert snap["web_requests"] == []
    assert net.asked[2:] == [  # (the search: a CLI, then DuckDuckGo)
        ("POST", "https://example.com/a", "93.184.216.34"),
        ("GET", "https://example.com/?", "93.184.216.34"),
    ]


# --- roles, and a database from before ----------------------------------------------------


def test_a_role_can_be_given_the_web_tools(client):
    roles = {role["name"]: role["tools"] for role in client.get("/api/roles").json()}
    # after the tools that act on the project, before the ones agents work together with
    # (slice 51: the browser's tools between the web's and the team's, and since 0.2.2 the
    # computer's after them; 28e: view_image a READ;
    # K-drawio: diagram_image after the file tools and show)
    web = ["web_search", "http_request", "read_page", *BROWSER, *COMPUTER]
    assert roles["Lead"][8:][: len(web) + 2] == ["run_command", *web, "notify"]
    assert roles["Researcher"][2:][: len(web) + 2] == ["search", "view_image", *web]
    # (0.2.4: those who write in general too - an empty tile closes a Native CLI's own web)
    for name in ("Coder", "Debugger"):
        assert {*web[:3]} <= set(roles[name]), name
    for name in ("Planner", "Tester", "Reviewer"):
        assert not {"web_search", "http_request", "notify"} & set(roles[name]), name
    made = client.post("/api/roles", json={"name": "Forager", "tools": ["notify", "web_search"]})
    assert made.status_code == 201 and made.json()["tools"] == ["web_search", "notify"]


def test_migration_0025_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0024")
    role = (
        "INSERT INTO roles (id, name, description, instructions, tools, builtin, "
        "created_by_agent, created_at, updated_at) VALUES (?, ?, '', '', ?, ?, 0, "
        "'2026-10-06 10:00:00', '2026-10-06 10:00:00')"
    )
    with sqlite3.connect(db) as conn:
        conn.execute(role, ("r1", "Lead", '["read_file", "recall"]', 1))
        conn.execute(role, ("r2", "Researcher", '["read_file"]', 1))
        conn.execute(role, ("r3", "Coder", '["read_file"]', 1))
        conn.execute(role, ("r4", "Researcher 2", '["read_file"]', 0))  # the user's own
        conn.execute(
            "INSERT INTO projects (id, name, root_path, created_at, exec_location, "
            "docker_network) VALUES ('p', 'p', 'C:/p', '2026-10-06 10:00:00', 'host', 0)"
        )
    command.upgrade(cfg, "0025")

    def tools():
        with sqlite3.connect(db) as conn:
            return {
                name: json.loads(kept)
                for name, kept in conn.execute("SELECT name, tools FROM roles ORDER BY id")
            }

    assert tools() == {
        "Lead": ["read_file", "web_search", "http_request", "notify", "recall"],
        "Researcher": ["read_file", "web_search", "http_request"],
        "Coder": ["read_file"],
        "Researcher 2": ["read_file"],
    }
    with sqlite3.connect(db) as conn:
        assert conn.execute(
            "SELECT search_url, search_order, notify_url FROM projects"
        ).fetchall() == [(None, "builtin", None)]
        assert conn.execute("SELECT count(*) FROM web_requests").fetchone() == (0,)
        assert conn.execute("SELECT count(*) FROM allowed_web").fetchone() == (0,)
        conn.execute("UPDATE roles SET tools = ? WHERE id = 'r4'", ('["read_file", "notify"]',))
    command.downgrade(cfg, "0024")
    assert tools() == {
        "Lead": ["read_file", "recall"],
        "Researcher": ["read_file"],
        "Coder": ["read_file"],
        "Researcher 2": ["read_file"],
    }


# --- slice 20a: what its acceptance set (`test_notify_scenarios`) leaves open ------------

NOTE = call("notify", {"message": "done"}, "n")


def desk(monkeypatch, fails=None):
    shown = []

    def desktop(title, said):
        if fails:
            raise app.toolbox.web.WebError(fails)
        shown.append((title, said))

    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: True)
    monkeypatch.setattr(app.toolbox.web, "desktop", desktop)
    return shown


def test_at_most_six_desktop_notifications_a_minute(
    make_client, wait_run, project_dir, monkeypatch
):
    shown = desk(monkeypatch)
    Net(monkeypatch)
    notes = [call("notify", {"message": f"note {at}"}, f"n{at}") for at in range(7)]
    client, model, pid, cid = setup(
        make_client, project_dir, [step(*notes), text("done")], project={"notify_desktop": True}
    )
    snap = wait_run(client, cid, go(client, cid)["id"])
    assert [status for status, _said in results(snap, "notify")] == ["succeeded"] * 6 + ["failed"]
    assert "at most 6 desktop notifications a minute" in results(snap, "notify")[-1][1]
    assert len(shown) == 6


def test_the_desktop_is_set_from_the_apps_own_page(client, project_dir, monkeypatch):
    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: True)
    client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    assert client.get("/api/settings").json()["notify_desktop"] is False
    assert client.patch("/api/settings", json={"notify_desktop": True}).status_code == 403
    client.headers["Origin"] = ORIGIN
    shown = client.patch("/api/settings", json={"notify_desktop": True}).json()
    assert shown["notify_desktop"] is True
    shown = client.patch("/api/settings", json={"notify_desktop": False}).json()
    assert shown["notify_desktop"] is False
    assert client.get("/api/projects/nobody").status_code == 404


SECRETS = ("K-11-SECRET", "hunter2")
WITH_SECRETS = {
    "method": "POST",
    "url": "https://example.com/hook?api_key=K-11-SECRET&q=tea",
    "body": "password=hunter2&note=two+cups",
}


def kept_everywhere(client, cid):
    """The snapshot and the events on record, as one text."""
    return json.dumps([client.get(f"/api/conversations/{cid}").json(), events(client, cid)])


@pytest.mark.parametrize("verdict", ["fine", "risky"])
def test_once_judged_a_secret_is_in_no_record_and_in_no_event(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    verdict,
):
    net = Net(monkeypatch, {"example.com": (200, "text/plain", "ok")})
    make, held = judged(judging, [said(verdict, "Judged.")])
    client, model, pid, cid = setup(
        make, project_dir, [step(call("http_request", WITH_SECRETS, "p")), text("done")]
    )
    snap = wait_run(client, cid, go(client, cid)["id"])
    assert results(snap, "http_request")[0][0] == ("succeeded" if verdict == "fine" else "denied")
    assert [url for _method, url, _ip in net.asked] == (
        [WITH_SECRETS["url"]] if verdict == "fine" else []
    )  # what went is as written
    kept = kept_everywhere(client, cid)
    for secret in SECRETS:
        assert secret not in kept, secret
        assert secret not in held["judge"].calls[0][0]["content"], secret  # nor shown to the judge
    assert "api_key=***&q=tea" in kept and "password=***&note=two+cups" in kept
    # and so in what a model is given of the turn afterwards
    assert not any(secret in json.dumps(model.calls[-1]) for secret in SECRETS)
    assert "api_key=***" in json.dumps(model.calls[-1])


def test_a_request_nobody_was_asked_about_keeps_no_secret_either(
    make_client, wait_run, project_dir, monkeypatch
):
    Net(monkeypatch, {"example.com": (200, "text/plain", "ok")})
    # (a bare GET: the one request Full auto does not ask about, K-fullauto-sorma)
    unasked = {"method": "GET", "url": WITH_SECRETS["url"]}
    inside = {**unasked, "url": "http://127.0.0.1/hook?api_key=K-11-SECRET"}
    client, model, pid, cid = setup(
        make_client,
        project_dir,
        [step(call("http_request", unasked, "p"), call("http_request", inside, "q")), text("done")],
    )
    snap = wait_run(client, cid, go(client, cid)["id"])
    assert [status for status, _said in results(snap, "http_request")] == ["succeeded", "failed"]
    assert "api_key=***&q=tea: HTTP 200" in results(snap, "http_request")[0][1]
    kept = kept_everywhere(client, cid)
    assert not any(secret in kept for secret in SECRETS)


def test_a_request_stopped_while_its_judge_looks_keeps_no_secret(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    gate,
):
    Net(monkeypatch)
    make, held = judged(judging, [gate.step(said("fine"))])
    client, model, pid, cid = setup(
        make, project_dir, [step(call("http_request", WITH_SECRETS, "p")), text("done")]
    )
    run_id = go(client, cid)["id"]
    gate.wait_partial()  # (its judge is asked, and holds)
    client.post(f"/api/runs/{run_id}/cancel")
    wait_run(client, cid, run_id)
    kept = kept_everywhere(client, cid)
    assert not any(secret in kept for secret in SECRETS) and "api_key=***" in kept


def test_a_request_left_by_a_process_that_ended_keeps_no_secret(tmp_path):
    from app.agent import recover_interrupted
    from app.db.models import ToolCall, WebRequest
    from app.db.session import make_engine, make_session_factory, upgrade_db
    from tests.test_recovery import seed

    db = tmp_path / "r.db"
    upgrade_db(db)
    factory = make_session_factory(make_engine(db))
    seed(factory, tmp_path)
    with factory() as s:
        asked = s.get_one(ToolCall, "t2")
        asked.name, asked.arguments = "http_request", json.dumps(WITH_SECRETS)
        s.add(
            WebRequest(
                id="w",
                run_id="r1",
                agent_id="a",
                tool_call_id="t2",
                kind="http",
                method="POST",
                target=WITH_SECRETS["url"],
                host="example.com",
            )
        )
        s.add(
            Event(
                conversation_id="c",
                run_id="r1",
                type="tool_call.created",
                payload={"id": "t2", "arguments": json.dumps(WITH_SECRETS)},
            )
        )
        s.commit()
    recover_interrupted(factory)
    with factory() as s:
        kept = json.dumps(
            [
                s.get_one(ToolCall, "t2").arguments,
                s.get_one(WebRequest, "w").target,
                [row.payload for row in s.scalars(select(Event))],
            ]
        )
    assert not any(secret in kept for secret in SECRETS) and "api_key=***" in kept


def test_migration_0026_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0025")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO projects (id, name, root_path, created_at, exec_location, "
            "docker_network, search_order) VALUES ('p', 'p', 'C:/p', "
            "'2026-10-06 10:00:00', 'host', 0, 'builtin')"
        )
    command.upgrade(cfg, "0026")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT notify_format, notify_desktop FROM projects").fetchall() == [
            ("slack", 0)
        ]
    command.downgrade(cfg, "0025")
    with sqlite3.connect(db) as conn:
        assert "notify_desktop" not in [
            row[1] for row in conn.execute("PRAGMA table_info(projects)")
        ]
