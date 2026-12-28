"""The built-in roles are put in as KOLONİ starts: one the user changed, and a role of their own that
bears a built-in name, stay as they are."""

from sqlalchemy import select

from app.db.models import Role
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.teams import roles


def seeded(tmp_path):
    db = tmp_path / "k.db"
    upgrade_db(db)
    return make_session_factory(make_engine(db))


def test_a_built_in_role_the_user_changed_is_left_as_it_is(tmp_path):
    factory = seeded(tmp_path)
    with factory() as session:
        roles.seed_builtin_roles(session)
        coder = session.scalar(select(Role).where(Role.name == "Coder"))
        coder.tier, coder.instructions = "fast", "mine"
        session.commit()
    with factory() as session:
        roles.seed_builtin_roles(session)
        coder = session.scalar(select(Role).where(Role.name == "Coder"))
        assert (coder.tier, coder.instructions) == ("fast", "mine")


def test_a_role_of_the_users_own_with_a_built_in_name_is_left_as_it_is(tmp_path):
    factory = seeded(tmp_path)
    with factory() as session:
        session.add(
            Role(name="tester", description="mine", instructions="mine", tools=["read_file"])
        )
        session.commit()
        roles.seed_builtin_roles(session)
        mine = session.scalars(select(Role).where(Role.name.ilike("tester"))).all()
        assert [(r.name, r.builtin, r.description) for r in mine] == [("tester", False, "mine")]
        assert len(session.scalars(select(Role).where(Role.builtin)).all()) == 5
