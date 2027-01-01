"""What a native agent made for you stays on record beside a heap of files made at once."""

from tests.test_native_agent import native_app, start  # noqa: F401


def test_a_heap_of_files_made_and_removed_hides_none_of_the_work(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    # (1 Jan 2027, live: a library kept in `.kit` for the job, then removed, was all the record)
    first = {f".kit/b/f{n:03}.py": "x\n" for n in range(150)}
    then = {f".kit/a/f{n:03}.py": "x\n" for n in range(150)}
    steps = [
        {"run": "install", "touches": {**first, **then, "out/letter.txt": "Dear all\n"}},
        {"run": "clean b", "removes": [*first], "hold": 1},
        {"run": "clean a", "removes": [*then], "hold": 1},
        {"say": "Done."},
    ]
    client, provider, _ = native_app(steps)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=60)
    kinds = {c["path"]: [] for c in snap["file_changes"]}
    for change in snap["file_changes"]:
        kinds[change["path"]].append(change["kind"])
    assert kinds.pop("out/letter.txt") == ["create"]
    assert len(kinds) == 199 and all(one == ["create", "delete"] for one in kinds.values())
    landed = [m["content"] for m in snap["messages"] if m["role"] == "landed"]
    assert landed == ["In the project: out/letter.txt (+1 −0)."]


def last_lines(snap):
    return [m["content"] for m in snap["messages"] if m["role"] == "landed"]


def test_a_document_is_said_to_be_in_the_project_beside_what_was_only_for_making_it(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    # (Live, 1 Jan 2027: "Nothing of this answer is in the project now", beside the letter.)
    client, provider, _ = native_app(
        [
            {
                "run": "make",
                "touches": {"make.ps1": "x\n", "letter.docx": "PK\xff", "no.docx": "\xff"},
            },
            {"run": "clean", "removes": ["make.ps1", "no.docx"], "hold": 1},
            {"say": "Done."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    assert last_lines(wait_run(client, cid, run_id)) == ["In the project: letter.docx."]


def test_a_document_written_again_is_the_later_turns_too_and_one_left_alone_is_not(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider, _ = native_app(
        [
            {"run": "make", "touches": {"letter.docx": "PK\xff", "table.xlsx": "PK\xff"}},
            {"say": "Done."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    wait_run(client, cid, run_id)
    again = [{"run": "make", "touches": {"letter.docx": "PK\xff\xff"}}, {"say": "Done."}]
    native_app.rescript(again)
    sent = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "mend the letter"},
        headers={"Origin": "http://127.0.0.1:8790"},
    ).json()
    snap = wait_run(client, cid, sent["run"]["id"])
    assert last_lines(snap) == [
        "In the project: letter.docx and table.xlsx.",
        "In the project: letter.docx.",
    ]
