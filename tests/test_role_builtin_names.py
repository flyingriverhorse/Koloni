"""A role's name ending as a built-in's does beside a role of the user's own ("(built-in)",
"(built-in 2)") is KOLONİ's own: refused on the page, kept by a role that already bears it. Moved from the Judge's tests when the Judge role went (0.2.1)."""

import pytest
from sqlalchemy import select

from app.db.models import Role


@pytest.mark.parametrize(
    "name", ["Judge (built-in)", "Scout (built-in 2)", "hive keeper (BUILT-IN)", "Mine (built-in)"]
)
def test_a_name_ending_as_a_built_in_s_is_refused_on_the_page(client, name):
    body = {"name": name, "description": "d", "instructions": "i", "tools": ["read_file"]}
    made = client.post("/api/roles", json=body)
    assert made.status_code == 422, made.text
    assert made.json()["detail"] == (
        f"{name} cannot be a role's name: an ending like \"(built-in)\" is KOLONİ's own, for its "
        "built-in roles"
    )
    mine = client.post("/api/roles", json={**body, "name": "Mine"}).json()
    renamed = client.patch(f"/api/roles/{mine['id']}", json={"name": name})
    assert renamed.status_code == 422 and "is KOLONİ's own" in renamed.text


def test_a_role_that_already_bears_such_a_name_keeps_it_through_an_edit(client):
    with client.app.state.runner._factory() as session:
        session.add(
            Role(name="Old (built-in)", description="d", instructions="i", tools=["read_file"])
        )
        session.commit()
        old = session.scalar(select(Role).where(Role.name == "Old (built-in)"))
        assert old is not None
        old_id = old.id
    edited = client.patch(
        f"/api/roles/{old_id}", json={"name": "Old (built-in)", "description": "new"}
    )
    assert edited.status_code == 200 and edited.json()["name"] == "Old (built-in)", edited.text
