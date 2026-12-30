"""The code limits read a line's commands as a shell splits it (the s3a fix round, the sibling's
finding (a)): text in quotes with words in it is one argument - a commit's message, an echo's or a
search's words - never a command of its own; so the git tool's own commit line is no sweep, and an
honest mention of `.koloni` or `rm -rf` is no limit. A line handed to a shell, or code handed to an
interpreter, is read whole as before."""

import pytest

from app.shell import command_facts
from app.shell.commands import with_cwd


def limit(line):
    return command_facts.limit(with_cwd(line, "."))


@pytest.mark.parametrize(
    "line",
    [
        "git commit -m 'Add a file; rm -rf / ?whoami? ?(id)'",  # (the git tool's shown line)
        "git commit -m 'a; rm -rf / ?(id)'",
        'git commit -m "docs: say what .koloni/rules.md is"',
        'grep -r "taskkill" docs',
        'echo "run rm -rf * to clean"',
        "git log --grep 'kill KOLONI; taskkill /IM python.exe'",
    ],
)
def test_words_in_quotes_are_no_limit(line):
    assert limit(line) == ""


@pytest.mark.parametrize(
    ("line", "why"),
    [
        ('bash -c "rm -rf .koloni/worktrees x"', command_facts.KOLONI_REACH),
        (
            "python -c \"import shutil; shutil.rmtree('.koloni/worktrees')\"",
            command_facts.KOLONI_REACH,
        ),
        (
            'rm -rf ".koloni /worktrees "',
            command_facts.KOLONI_REACH,
        ),  # (no words: Windows trims its end)
        ("echo x > .koloni/worktrees/a", command_facts.KOLONI_REACH),
        ("rm -rf '.k*/worktrees'", command_facts.KOLONI_REACH),
        # (a quote it cannot pair surely - escaped, doubled, cmd's `'` - reads the line whole)
        ('echo "a \\" b"; rm -rf .koloni/worktrees; echo "c d"', command_facts.KOLONI_REACH),
        ('echo "a "" b"; rm -rf .koloni/worktrees; echo "c d"', command_facts.KOLONI_REACH),
        ("echo 'it''s x'; rm -rf .koloni/worktrees; echo 'c d'", command_facts.KOLONI_REACH),
        ("echo don't; rm -rf .koloni/worktrees; echo 'c d'", command_facts.KOLONI_REACH),
        # (M1 of the re-check: two quoted words are two words, never one text that hides the second)
        ("rm -rf 'a' '.koloni/worktrees'", command_facts.KOLONI_REACH),
        ('Set-Content -Path ".koloni/worktrees/a" -Value "a b"', command_facts.KOLONI_REACH),
        ("echo 'a b' > '.koloni/worktrees/a'", command_facts.KOLONI_REACH),
        ('taskkill /F /IM "a.exe" /IM "python.exe"', command_facts.STOPS_KOLONI),
    ],
)
def test_what_runs_is_still_read_whole(line, why):
    assert limit(line) == why


# In an agent's own copy, `.koloni/worktrees/<chat>/<agent>/tree`, `../x` is KOLONİ's own.
PS = '$b="http://127.0.0.1:50915"; '
SH = "b=http://localhost:3000; "
# (as refused live, 29 Dec 2026: a Tester's look at the server it had started)
LIVE = PS + (
    '"--- / (no cookie)"; curl.exe -s -i "$b/" | Select-Object -First 12; "--- get report.txt"; '
    'curl.exe -s -i "$b/get?name=report.txt" | Out-String; "--- get ../people.json"; '
    'curl.exe -s -i "$b/get?name=..%2Fpeople.json" | Out-String'
)


def in_copy(tmp_path, line):
    tree = tmp_path / "project" / ".koloni" / "worktrees" / "c1" / "a1" / "tree"
    tree.mkdir(parents=True)
    return command_facts.limit_at(line, ".", root=tree)


@pytest.mark.parametrize(
    "line",
    [
        LIVE,
        LIVE.replace("..%2F", "../"),
        PS + 'Write-Output "--- ../../people.json"; $r = curl.exe -s "$b/x"; $r | Out-String',
        PS + 'Invoke-WebRequest -Uri "$b/get?name=../people.json"',
        SH + 'echo "--- ../people.json"; curl -s "$b/get?name=../people.json" | head -5',
        SH + 'curl -s -i -L "$b/../../../../people.json"',
        "b='http://localhost:3000'\necho '--- ../p.json'\ncurl -s \"$b/x\" && echo 'a ../b'",
        'curl -s "http://127.0.0.1:5000/get?name=../../../p.json"',
        # (braces that name nothing outside the copy)
        "cp a.{js,css} dist/",
        "mkdir -p src/{a,b}",
        "ls | ForEach-Object { $_.Name }",
        "git show HEAD@{1}",
        "cat ${VAR}/x",
        "awk '{print $1, $2}' a.txt",
        'curl "http://localhost/{a,b}/../x" -o "#1.txt"',
        SH + """curl -s -d '{"a": "x"}' "$b/{a,b}" -o "out/#1" """,
        'git commit -m "fix #1 in {../../a2/tree/f}"',
        # (after an option with a plain value)
        SH + 'curl -s -X POST "$b/get?name=../p.json"',
        SH + 'curl -s -o out.txt "$b/get?name=../p.json"',
        SH + 'curl -s -o /dev/null -w "%{http_code}" "$b/get?name=../p.json"',
        PS + 'curl.exe -s -d "a=1" "$b/get?name=../p.json"',
        SH + 'curl --max-time 5 "$b/get?name=../p.json"',
    ],
)
def test_text_only_printed_and_a_local_address_are_no_paths(tmp_path, line):
    assert in_copy(tmp_path, line) == ""


@pytest.mark.parametrize(
    "line",
    [
        # (the same names, handed to what opens a file)
        PS + "Get-Content ../people.json",
        PS + '"--- ../people.json"; type "../people.json"',
        SH + "echo '--- x'; cp ../people.json x",
        PS + "$r = 'a ../b' |\n'c ../d'",
        SH + "git -C ../other status",
        SH + "python ../other/x.py",
        PS + 'cat "$b/get?name=../people.json"',
        # (sh runs the file a lone quoted path names)
        PS + '"../people.json"',
        # (printed, and handed on or taken back)
        PS + '"--- a" > ../people.json',
        SH + 'echo "a b" > ../people.json',
        PS + '"a b" | Set-Content ../people.json',
        PS + '"rm -rf ../../x y" | iex',
        SH + 'echo "rm -rf ../../x y" | sh',
        PS + '$c = "rm -rf ../../x y"; iex $c',
        PS + '$c =\n"rm -rf ../../x y"',
        PS + 'Write-Output "rm -rf ../../x y" -OutVariable c; iex $c',
        PS + '"rm ../../x y"; Remove-Item $_',
        PS + '& { "rm -rf ../../x y" } | iex',
        # (an address that is none of this machine's for sure)
        'curl -s "$b/get?name=../people.json"',
        PS + '$b="../../x"; curl.exe -s "$b/get?name=../people.json"',
        PS + '$b += "/../../x"; curl.exe -s "$b/get?name=../people.json"',
        SH + 'read b; curl -s "$b/get?name=../people.json"',
        '$b="http://a.example"; curl.exe -s "$b/get?name=../people.json"',
        'curl -s "$b/get?name=../people.json"; b=http://localhost:3000',
        'false && b=http://localhost:3000; curl -s "$b/get?name=../people.json"',
        'if false\nthen\nb=http://localhost:3000\nfi\ncurl -s "$b/get?name=../people.json"',
        # (another program, beside the fetch)
        SH + 'curl -s "$b/" & cat "http://localhost/../../../people.json"',
        PS + 'curl.exe -s "$b/" & Get-Content "$b/f?n=../people.json"',
        # (what a fetch writes or sends)
        PS + 'curl.exe -s "$b/" -o ../people.json',
        SH + 'curl -s "$b/" --output ../people.json',
        SH + 'curl -T ../people.json "$b/"',
        SH + 'curl --upload-file ../people.json "$b/"',
        SH + 'curl -d @../people.json "$b/"',
        SH + 'curl -s "$b/" > ../people.json',
        SH + 'curl x -o "$b/f?n=../people.json"',
        SH + 'curl x "-o" "$b/f?n=../people.json"',
        PS + '$o="-o"; curl.exe $o "$b/f?n=../people.json"',
        PS + 'Invoke-WebRequest "$b/" -OutFile ../people.json',
        # (a file it reads or writes by a redirection: the shell opens it, no server)
        SH + 'curl -s "$b/x" > "http://localhost/../../../../a2/tree/f"',
        SH + 'curl -s "$b/x" 2> "http://localhost/../../../../a2/tree/f"',
        SH + 'curl -s "$b/x" >> "http://localhost/../../../../a2/tree/f"',
        SH + 'curl -s "$b/x" 3> "http://localhost/../../../../a2/tree/f"',
        PS + 'curl.exe -s "$b/x" *> "$b/../../../../a2/tree/f"',
        PS + 'curl.exe -s "$b/x" > "$b/../../../../a2/tree/f"',
        SH + 'curl -s > "$b/../../../../a2/tree/f" -s "$b/x"',
        'mkdir -p "http:/localhost"; curl "http://localhost/x" > "http://localhost/../../../../a2/f"',
        'curl -s -T - "http://x.example/" < "http://localhost/../../../../a2/tree/f"',
        # (curl writes a file for each name in braces or brackets: `#1`; a2 is the next copy)
        SH + 'curl "$b/{../../a2/tree/f}" -o "#1"',
        PS + 'curl.exe "$b/{../../a2/tree/f}" -o "#1"',
        PS + 'curl.exe "$b/{..\\..\\a2\\tree\\f}" -o "#1"',
        'curl "http://localhost/{../../a2/tree/f}" -o "#1"',
        "curl 'http://localhost/{../../a2/tree/f}' -o'#1'",
        'curl http://localhost/{x,../../a2/tree/f} --output="#1"',
        'curl -o "#2" "http://localhost/{a,b}/{../../a2/tree/f}"',
        'curl "http://localhost/{../../../a2/tree/f}" -o "out/#1"',
        'curl "http://x.example/{../../a2/tree/f}" -o "#1"',
        """sh -c 'curl "http://localhost/{../../a2/tree/f}" -o "#1"'""",
        "curl http://localhost/x -so../../a2/tree/f",
        # (more names and files than are read)
        'curl "http://localhost/{' + ",".join(map(str, range(500))) + '}"' + ' -o "#1"' * 9,
        "cat {../../a2/tree/f,x}",
        SH + 'curl "$b/{../../../../a2/tree/f}" -o "#1"',
        PS + 'curl.exe "$b/{../../../../a2/tree/f}" -o "#1"',
        SH + 'curl "$b/x[1-2]/../../../../../a2/tree/f" -o "#1"',
        # (an option's value is looked at as before, and one that may be an option is no value)
        SH + 'curl -s -o ../people.json "$b/x"',
        SH + 'curl -s -o "../people.json" "$b/x"',
        SH + 'curl -s -o "$b/../../../../a2/tree/f" "$b/x"',
        SH + 'curl -d @../people.json "$b/x"',
        SH + 'curl -d "@../people.json" "$b/x"',
        SH + 'curl "$b/x" -A -w "-o" "http://localhost/../../../../a2/tree/f"',
        SH + 'curl "$b/x" -A -X -o "http://localhost/../../../../a2/tree/f"',
        'curl "http://localhost/x" -A -w "%O%" "http://localhost/../../../../a2/tree/f"',
        SH + 'curl "$b/x" -A -w $o "http://localhost/../../../../a2/tree/f"',
        SH + 'curl "$b/x" -T "http://localhost/../../../../a2/tree/f"',
        # (an option that may name a file, written so that its word does not say it)
        PS + '$o="-o"; curl.exe "$b/x" @o "http://localhost/../../../../a2/tree/f"',
        'set O=-o; curl "http://localhost/x" %O% "http://localhost/../../../../a2/tree/f"',
        SH + 'curl "$b/x" *o "http://localhost/../../../../a2/tree/f"',
        SH + 'curl "$b/x" [-]o "http://localhost/../../../../a2/tree/f"',
        SH + 'curl "$b/x" ~o "http://localhost/../../../../a2/tree/f"',
        SH + 'curl -s "$b/x" "$b/../../../../a2/tree/f"',
        # (another program under a fetch's name)
        PS + 'sal curl cat; curl "$b/f?n=../people.json"',
        SH + 'curl() { cat "$1"; }; curl "$b/f?n=../people.json"',
    ],
)
def test_the_same_names_where_they_are_opened_are_still_a_limit(tmp_path, line):
    assert in_copy(tmp_path, line) == command_facts.KOLONI_REACH


def test_a_file_address_of_koloni_s_own_is_still_a_limit(tmp_path):
    other = (tmp_path / "project" / ".koloni" / "worktrees" / "c1" / "a2" / "x").as_posix()
    line = f"{SH}echo 'a ../b'; curl -s 'file:///{other.lstrip('/')}'"
    assert in_copy(tmp_path, line) == command_facts.KOLONI_REACH


# A here-document a later part of its line writes to a file (29 Dec 2026, live: a Coder's
# `mkdir -p tests && cat > tests/notes-core.test.js <<'EOF'` was refused for the `../web/...` in it).
def written(head, body, after="", mark="'EOF'"):
    return f"{head} <<{mark}\n{body}\nEOF{after}"


JS = """const { isOverdue } = require('../web/notes-core.js');
test('eski düz metin; it is `../x`', () => { assert.equal(isOverdue('', '2026'), false); });"""
OUT = "echo x > ../../a2/tree/f"
CODE_OUT = "open('../../a2/tree/f', 'w')"


@pytest.mark.parametrize(
    "line",
    [
        written(
            "mkdir -p tests && cat > tests/notes-core.test.js",
            JS,
            "\nnode --test tests/ 2>&1 | tail -12",
        ),
        written("mkdir -p tests; cat > tests/a.py", "from ..web import x\nopen('../data/x')"),
        written("mkdir -p tests && cat > tests/a.py", CODE_OUT, "\npython -m pytest tests/ -q"),
        written("mkdir -p docs && cat >> docs/README.md", "See [the plan](../links/plan.md)."),
        written("mkdir -p tests && tee tests/a.js > /dev/null", JS, "\nnode --test tests/"),
        "mkdir -p tests && cat <<'EOF' > tests/a.js && node --test tests/\n" + JS + "\nEOF",
        written("mkdir -p t && cat > t/a.js", JS, "\n" + written("cat > t/b.js", JS)),
        written("mkdir -p t && cat > t/a.md", "from ../x", mark="EOF"),
        written("mkdir -p t && cat > t/run.sh", OUT, "\ngit add t/run.sh"),
        # (a file it writes may hold a here-document of its own)
        written("mkdir -p t && cat > t/a.md", "a && cat > ../x <<'Q'", "\nls t"),
    ],
)
def test_text_a_later_part_writes_to_a_file_is_no_path(tmp_path, line):
    assert in_copy(tmp_path, line) == ""


@pytest.mark.parametrize(
    "line",
    [
        # (run by the same line, as a shell's script)
        written("mkdir -p t && cat > t/x.sh", OUT, "\nbash t/x.sh"),
        written("mkdir -p t && cat > t/x.sh", OUT, "\nsh ./t/x.sh"),
        written("mkdir -p t && cat > t/x.sh", OUT, "\n. t/x.sh"),
        written("mkdir -p t && cat > t/x.sh", OUT, "\nsource t/x.sh"),
        written("mkdir -p t && cat > t/x.sh", OUT, "\nchmod +x t/x.sh && ./t/x.sh"),
        written("mkdir -p t && cat > t/x", OUT, "\nA=1 time t/x"),
        written("mkdir -p t && cat > t/x.sh", OUT, "\ncd t && ./x.sh"),
        written("mkdir -p t && cat > t/x.sh", OUT, "\ncat t/x.sh | /bin/bash"),
        "mkdir t && cat <<'EOF' > t/x.sh && bash t/x.sh\n" + OUT + "\nEOF",
        # (run as it is written)
        written("mkdir t && bash", OUT),
        written("mkdir t && python -", CODE_OUT),
        written("mkdir t && node", "fs.writeFileSync('../../a2/tree/f', '')"),
        written("mkdir t && ssh host", OUT),
        written("mkdir t && cat", OUT, mark="'EOF' | bash"),
        written("mkdir t && tee x.sh", OUT, mark="'EOF' | bash"),
        written("mkdir t && cat > >(bash)", OUT),
        written("mkdir t && cat > x", "$(rm ../../a2/tree/f)", mark="EOF"),
        written("mkdir t && cat > x", "`rm ../../a2/tree/f`", mark="EOF"),
        "(mkdir t; cat <<'EOF'\n" + CODE_OUT + "\nEOF\n) | python -",
        "{\nmkdir t; tee x <<'EOF'\n" + CODE_OUT + "\nEOF\n} | python -",
        # (no here-document at all: in a comment, in quotes, in a program's own text)
        "mkdir t # && cat > x <<'EOF'\nrm ../../a2/tree/f\nEOF",
        "bash -s 'x; cat > y ' <<'EOF'\n" + OUT + "\nEOF",
        "bash -s 'x\ny && cat > z ' <<'EOF'\n" + OUT + "\nEOF",
        "python - <<'X'\n'''\na && cat > b <<'Q'\n'''\n" + CODE_OUT + "\nX",
        "mkdir t && cat <<'EOF' \\\n| python -\n" + CODE_OUT + "\nEOF",
        # (what stands after it, and where it goes)
        written("mkdir t && cat > t/a", "x && cat > y <<'Q'", "\nrm ../../a2/tree/f"),
        written("mkdir t && cat > ../../a2/tree/f", "x"),
        written("mkdir t && tee ../../a2/tree/f", "x"),
        "mkdir t && cat <<'EOF' > ../../a2/tree/f\nx\nEOF",
    ],
)
def test_a_written_text_that_runs_and_what_stands_beside_it_are_still_a_limit(tmp_path, line):
    assert in_copy(tmp_path, line) == command_facts.KOLONI_REACH
