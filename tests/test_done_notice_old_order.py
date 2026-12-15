"""A test of `test_done_notice` left on the old order (conftest's switch: no take_in) as it was,
until `k-yeni-duzen` settles F9 (K3a): under take_in a spawn its opener waits for still gets the
notice of a background agent's end on a git project, and in a folder no git holds every agent is
waited for - this test would pass there for another reason."""

from tests.conftest import Gate
from tests.test_background_spawn import bg
from tests.test_chat_flow import text
from tests.test_done_notice import begin, shown  # noqa: F401  (shown: a fixture)
from tests.test_spawn import call, step


def test_no_notice_where_the_chat_is_open_or_the_project_has_them_off_or_it_was_waited_for(
    make_client, wait_run, project_dir, shown
):
    # Its chat open (its events streamed): no notice.
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("asked"), text("read")],
            "Coder": [gate.step(text("A done"))],
        }
    )
    _name, cid, run_id = begin(client, project_dir)
    # (as the page's event stream holds its chat: one subscriber)
    client.app.state.bus._subs[cid].add(watcher := object())
    gate.release()
    wait_run(client, cid, run_id)
    client.app.state.bus._subs[cid].discard(watcher)
    assert shown == [] and not client.app.state.runner._telling  # (none on its way either)
    # Notices off for the project: none.
    off = Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("asked"), text("read")],
            "Coder": [off.step(text("A done"))],
        }
    )
    _name, cid, run_id = begin(client, project_dir, desktop=False)
    off.release()
    wait_run(client, cid, run_id)
    assert shown == [] and not client.app.state.runner._telling  # (none on its way either)
    # Waited for: its opener's answer says it.
    client, _model = make_client(
        {
            "Lead": [step(call("spawn_agent", {"role": "Coder", "task": "do A"}, "s1")), text("x")],
            "Coder": [text("A done")],
        }
    )
    _name, cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    assert shown == [] and not client.app.state.runner._telling  # (none on its way either)
