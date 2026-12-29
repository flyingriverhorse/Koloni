"""What a guide keeps that an expert found while answering, till 0.2.4, and a guide copied to another
project. No test touches the network."""

import json

from app.memory import knowledge
from tests.kept_helpers import OWN
from tests.test_experts_scenarios import known
from tests.test_experts_scenarios import learn as learned_from
from tests.test_knowledge_page import PAY, added

FOUND = "https://a.test/hooks/retry"


def found_before(root, *entries):
    """The learned.json of an older learning, told to keep these."""
    path = root / ".koloni" / "knowledge" / "pay" / "learned.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**record, "added": list(entries)}), encoding="utf-8")


def test_what_was_found_while_answering_stays_until_the_user_leaves_it_out(project_dir):
    (project_dir / "api.md").write_text("pay()", encoding="utf-8")
    learned_from(project_dir, known("api.md"))
    kept = {"text": "Webhooks are retried for 3 days", "source": FOUND}
    found_before(project_dir, kept, {"text": "no source"})
    for _ in range(2):
        record, _asked = learned_from(project_dir, known("api.md"))
        assert record["added"] == [kept]
        guide = knowledge.guide(str(project_dir), known("api.md"))
        assert guide.strip().endswith(
            f"## Found while answering\n- Webhooks are retried for 3 days · {FOUND} · single source"
        )
    record, _asked = learned_from(project_dir, known("api.md", removed=[FOUND]))
    assert record["added"] == [] and "retried" not in knowledge.guide(str(project_dir), known())


# --- a guide copied to another project ---------------------------------------------------------


def test_a_guide_is_copied_into_another_project_without_the_pages_read(
    client, project_dir, tmp_path
):
    (project_dir / "docs").mkdir()
    (project_dir / "docs" / "api.md").write_text("pay()", encoding="utf-8")
    row = added(client, project_dir, PAY)
    learned_from(project_dir, row["knowledge"])
    other = tmp_path / "other"
    (other / ".koloni" / "knowledge" / "pay" / "pages").mkdir(parents=True)
    (other / ".koloni" / "knowledge" / "pay" / "pages" / "0001.md").write_text("old part")
    (other / ".koloni" / "knowledge" / "pay" / "pages" / "index.md").write_text("old list")
    (other / ".koloni" / "knowledge" / "pay" / "learned.json").write_text('{"parts": ["0001.md"]}')
    (other / "package.json").write_text('{"dependencies": {"pay": "^3.0"}}')
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    to = client.post("/api/projects", json={"root_path": str(other)}).json()["id"]
    url = f"/api/knowledge/{row['id']}/copy"

    # From the app's own page only: it writes into a project.
    assert client.post(url, json={"project_id": pid, "to_project_id": to}).status_code == 403
    same = client.post(url, json={"project_id": pid, "to_project_id": pid}, headers=OWN)
    assert same.status_code == 422
    copied = client.post(url, json={"project_id": pid, "to_project_id": to}, headers=OWN)
    assert copied.status_code == 200, copied.text
    assert copied.json()["guide"] == knowledge.guide(str(project_dir), row["knowledge"])
    # The knowledge is that project's too.
    (there,) = client.get(f"/api/projects/{to}/knowledge").json()
    assert (there["project_id"], there["knowledge"]) == (to, row["knowledge"])
    there = other / ".koloni" / "knowledge" / "pay"
    assert sorted(p.relative_to(there).as_posix() for p in there.rglob("*") if p.is_file()) == [
        "guide.md",
        "learned.json",
    ]
    assert knowledge.learned(str(other), row["knowledge"])["parts"] == []
    # Its version is the project's it is copied into.
    assert knowledge.learned(str(other), row["knowledge"])["version"]["project"] == "3.0"
    # A guide there already is replaced only when the page says so (it asks first).
    again = client.post(url, json={"project_id": pid, "to_project_id": to}, headers=OWN)
    assert again.status_code == 409 and "there is a guide there already" in again.text
    assert (
        client.post(
            url, json={"project_id": pid, "to_project_id": to, "replace": True}, headers=OWN
        ).status_code
        == 200
    )
    # Not while it learns in either project.
    knowledge.begin(str(other), row["knowledge"])
    try:
        busy = client.post(
            url, json={"project_id": pid, "to_project_id": to, "replace": True}, headers=OWN
        )
    finally:
        knowledge.end(str(other), row["knowledge"])
    assert busy.status_code == 409 and "it is learning" in busy.text
    # Nothing to copy from a project it has not learned in.
    (tmp_path / "empty").mkdir()
    empty = client.post("/api/projects", json={"root_path": str(tmp_path / "empty")}).json()["id"]
    none = client.post(url, json={"project_id": empty, "to_project_id": pid}, headers=OWN)
    assert none.status_code == 404 and "knowledge not found" in none.text
