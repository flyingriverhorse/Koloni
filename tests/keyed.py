"""The test client every test uses: it carries the app's page key, as KOLONİ's page does
(slice 94). Only the acceptance set of the key builds one without it."""

import re

from fastapi import testclient

CHAT = re.compile(r"^(?:https?://[^/]+)?/api/conversations/([0-9a-f]+)$")
PROJECT = re.compile(r"^(?:https?://[^/]+)?/api/projects/([0-9a-f]+)$")
# What a chat of a project does not set itself: its project's limits (slice 3 makes them the app's).
PROJECT_WIDE = {"spawn_max_depth", "spawn_max_agents", "spawn_max_parallel", "discussion_budget"}
# What no chat sets itself (Settings in one place, slice 2): the app's (`PATCH /api/settings`).
# An explicit list: slice 3 adds `after_change`, which a chat has a word of its own on too.
APP_WIDE = {"spawn_approval", "when_away", "away_minutes", "lead_work", "lead_hands_code"}
# The app's settings a project's PATCH is sent where Settings sends them (`PATCH /api/settings`):
# slice 3's, as their readers move to the app.
FROM_PROJECT = {"monthly_budget", "max_agents"}
# The app's settings, which a project's PATCH refuses (`AppSettingsPatch`'s names).
APP_SETTINGS = {
    "lead_work",
    "suggest_tasks",
    "suggest_tier",
    "full_auto_judge",
    "judge_words",
    "judge_risky",
    "when_away",
    "away_minutes",
    "spawn_approval",
    "disposable_deletes",
    "longest_command",
    "hide_secrets",
    "canary",
}


# The approvals and their kin the app's own page alone may send (security review 0.1.0, 9).
OWN_ONLY = {
    "POST": re.compile(
        r"(?:https?://[^/]+)?/api/(?:(?:commands|agents|tool-calls|file-changes)"
        r"/[^/]+/(?:approve|reject|revert)|discussions/[^/]+/posts"
        r"|providers/[^/]+/default|roles|roles/[^/]+/reset|conversations/[^/]+/attachments/project)"
    ),
    "DELETE": re.compile(r"(?:https?://[^/]+)?/api/(?:providers|roles|allowed-commands)/[^/]+"),
}
OWN = {"Origin": "http://127.0.0.1:8790"}
# What a test of the refusal sends: no origin at all - not even the page's (`request`).
NO_ORIGIN = {"Origin": None}


class TestClient(testclient.TestClient):
    def __init__(self, app, *args, headers=None, **kwargs):
        # (A small app of a test's own, not KOLONİ's, has no key to carry.)
        key = {"X-KOLONI-Key": app.state.page_key} if hasattr(app.state, "page_key") else {}
        super().__init__(app, *args, headers={**key, **(headers or {})}, **kwargs)

    def request(self, method, url, *args, headers=None, **kwargs):
        """What only the app's own page may send (`OWN_ONLY`) says it is from there, where the
        test says nothing of where it is from: as the page does.
        shortcut: so the tests of before review 9 send these as they did; a test of the refusal
        itself sends another origin, or none (`NO_ORIGIN`)."""
        if any(name.lower() == "origin" for name in headers or {}):
            headers = {name: value for name, value in headers.items() if value is not None}
        elif (own := OWN_ONLY.get(method.upper())) and own.fullmatch(str(url).partition("?")[0]):
            headers = {**(headers or {}), **OWN}
        return super().request(method, url, *args, headers=headers, **kwargs)

    def patch(self, url, *args, json=None, **kwargs):
        """A chat's PATCH, its sub-agent settings sent where Settings sends them: who changes the
        files, when a sub-agent asks and who answers while you are away to the app's PATCH (slice
        2: every chat is refused them, 422), a project's chat's limits to its project's PATCH.
        shortcut: so the tests of before set a chat's turn up as they did; a test of that refusal
        itself sends `request("PATCH", ...)`. Move them over if this misleads.
        A project's PATCH with an app setting fails the test here (`set_settings` sends those):
        its 422 would leave a test that does not read the answer on the defaults.
        And a project's old `check_command` (0.1.7: Test before adding gone) is set as its root
        part's own test command, as the project map sets it - the tests of before set their test
        command up so; "" takes it off again."""
        project = PROJECT.match(str(url))
        if project and isinstance(json, dict):
            assert not APP_SETTINGS & set(json), f"the app's settings go to /api/settings: {json}"
            app = {key: json[key] for key in FROM_PROJECT & set(json)}
            if app:
                done = super().patch("/api/settings", json=app, headers=kwargs.get("headers"))
                if done.status_code != 200:
                    return done
                json = {key: value for key, value in json.items() if key not in app}
        if project and isinstance(json, dict) and "check_command" in json:
            json = dict(json)
            command = (json.pop("check_command") or "").strip()
            if command:
                root_test(self, project[1], command)
            else:
                self.delete(f"/api/projects/{project[1]}/map/test?path=./", headers=OWN)
        chat = CHAT.match(str(url))
        if not (chat and isinstance(json, dict)):
            return super().patch(url, *args, json=json, **kwargs)
        app = {key: json[key] for key in APP_WIDE & set(json)}
        if app:
            if "lead_hands_code" in app:
                app["lead_work"] = "delegates" if app.pop("lead_hands_code") else "itself"
            done = super().patch("/api/settings", json=app, headers=kwargs.get("headers"))
            if done.status_code != 200:
                return done
        moved = {key: json[key] for key in PROJECT_WIDE & set(json)}
        pid = (
            moved and self.get(f"/api/conversations/{chat[1]}").json()["conversation"]["project_id"]
        )
        if pid:
            done = super().patch(f"/api/projects/{pid}", json=moved, headers=kwargs.get("headers"))
            if done.status_code != 200:
                return done
        # (a plain chat's limits go on: refused there, loud - none of a chat's own since slice 2)
        sent = APP_WIDE | (PROJECT_WIDE if pid else set())
        json = {key: value for key, value in json.items() if key not in sent}
        return super().patch(url, *args, json=json, **kwargs)


def root_test(client, pid: str, command: str) -> None:
    """The project's own test command at its root, as Settings' project map sets it - for a test
    that named the old Test before adding (0.1.7: gone - the end gate runs each part's tests; the
    root is a part the user may set one for, marker or not)."""
    put = client.put(
        f"/api/projects/{pid}/map/test", json={"path": "./", "command": command}, headers=OWN
    )
    assert put.status_code == 200, put.text
