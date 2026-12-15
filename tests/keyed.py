"""The test client every test uses: it carries the app's page key, as KOLONİ's page does
(slice 94). Only the acceptance set of the key builds one without it."""

import re

from fastapi import testclient

CHAT = re.compile(r"^(?:https?://[^/]+)?/api/conversations/([0-9a-f]+)$")
PROJECT = re.compile(r"^(?:https?://[^/]+)?/api/projects/([0-9a-f]+)$")
# What no chat sets itself (Settings in one place, slices 2 and 3): the app's (`PATCH
# /api/settings`) - an explicit list.
APP_WIDE = {"spawn_approval", "when_away", "away_minutes", "lead_work", "lead_hands_code"} | {
    "spawn_max_depth",
    "spawn_max_agents",
    "spawn_max_parallel",
    "discussion_budget",
}
# What of slice 2's the tests send to `/api/settings` themselves: a project's PATCH with one fails
# the test here (`set_settings` sends those).
APP_SETTINGS = {
    "lead_work",
    "full_auto_judge",
    "judge_risky",
    "when_away",
    "away_minutes",
    "spawn_approval",
    "disposable_deletes",
    "longest_command",
    "hide_secrets",
    "canary",
}
# Slice 3's, which the tests of before set through a project's PATCH: sent where Settings sends them.
FROM_PROJECT = {
    "fix_rounds",
    "git_commit",
    "check_kinds",
    "monthly_budget",
    "turn_token_limit",
    "max_agents",
    "spawn_max_parallel",
    "spawn_max_depth",
    "spawn_max_agents",
    "discussion_budget",
    "search_url",
    "search_order",
    "search_agy",
    "notify_desktop",
}
# After a change, gone in 0.2.0 (refused by name, 422): a project's PATCH of a test written before
# drops it - every project's checks are as "check" was. shortcut: kept for the take-in scenarios'
# set-up (K3b's files); drop this once no test sends it.
GONE_FROM_PROJECT = {"after_change"}


# The approvals and their kin the app's own page alone may send (security review 0.1.0, 9). And a
# message, or a file for one: the page's says where it is from, and a chat above Ask takes no
# other (0.1.11) - a test of one from no page sends `NO_ORIGIN`. And (0.1.11) a provider, a role, a
# project - added or changed - and a chat's model (`CHAT_OWN`, by its fields: `patch`).
OWN_ONLY = {
    "POST": re.compile(
        r"(?:https?://[^/]+)?/api/(?:(?:commands|agents|tool-calls|file-changes)"
        r"/[^/]+/(?:approve|reject|revert)|discussions/[^/]+/posts"
        r"|providers|providers/[^/]+/default|roles|roles/[^/]+/reset|projects"
        r"|conversations/[^/]+/(?:messages|attachments(?:/project)?))"
    ),
    "PATCH": re.compile(r"(?:https?://[^/]+)?/api/(?:providers|roles|projects)/[^/]+"),
    "DELETE": re.compile(r"(?:https?://[^/]+)?/api/(?:providers|roles|allowed-commands)/[^/]+"),
}
CHAT_OWN = {"provider_id", "model_id"}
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
        files, when a sub-agent asks, who answers while you are away and the sub-agent limits to
        the app's PATCH (every chat is refused them, 422). A project's PATCH, slice 3's settings
        (`FROM_PROJECT`) to the app's PATCH (every project is refused them, 422), the rest to it.
        shortcut: so the tests of before set a turn up as they did; a test of that refusal itself
        sends `request("PATCH", ...)`. Move them over if this misleads.
        A project's PATCH with one of slice 2's fails the test here (`set_settings` sends those).
        And a project's old `check_command` (0.1.7: Test before adding gone) is set as its root
        part's own test command, as the project map sets it - the tests of before set their test
        command up so; "" takes it off again."""
        project = PROJECT.match(str(url))
        if project and isinstance(json, dict):
            assert not APP_SETTINGS & set(json), f"the app's settings go to /api/settings: {json}"
            json = {key: value for key, value in json.items() if key not in GONE_FROM_PROJECT}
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
        json = {key: value for key, value in json.items() if key not in APP_WIDE}
        if CHAT_OWN & set(json) and not any(
            k.lower() == "origin" for k in kwargs.get("headers") or {}
        ):
            kwargs["headers"] = {**(kwargs.get("headers") or {}), **OWN}  # (as `OWN_ONLY`)
        return super().patch(url, *args, json=json, **kwargs)


def root_test(client, pid: str, command: str) -> None:
    """The project's own test command at its root, as Settings' project map sets it - for a test
    that named the old Test before adding (0.1.7: gone - the end gate runs each part's tests; the
    root is a part the user may set one for, marker or not)."""
    put = client.put(
        f"/api/projects/{pid}/map/test", json={"path": "./", "command": command}, headers=OWN
    )
    assert put.status_code == 200, put.text
