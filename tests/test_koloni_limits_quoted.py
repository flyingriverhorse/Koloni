"""The code limits read a line's commands as a shell splits it (the s3a fix round, the sibling's
finding (a)): text in quotes with words in it is one argument - a commit's message, an echo's or a
search's words - never a command of its own; so the git tool's own commit line is no sweep, and an
honest mention of `.koloni` or `rm -rf` is no limit. A line handed to a shell, or code handed to an
interpreter, is read whole as before."""

import sys
from pathlib import Path

import pytest

from app.shell import command_facts, own_data
from app.shell.commands import with_cwd
from tests.test_koloni_own_copy import places  # noqa: F401  (a fixture)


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
    """The limit of a line in an agent's own copy: the same where its folder is told in full, and
    where the line goes there itself first."""
    tree = tmp_path / "project" / ".koloni" / "worktrees" / "c1" / "a1" / "tree"
    tree.mkdir(parents=True)
    limit = command_facts.limit_at(line, ".", root=tree)
    assert command_facts.limit_at(line, str(tree), root=tree) == limit
    assert (
        command_facts.limit_at(f'cd "{tree.as_posix()}" && {line}', str(tree), root=tree) == limit
    )
    return limit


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
        SH + 'curl -s -b jar.txt -c "jar.txt" "$b/get?name=../p.json"',
        SH + 'curl -s -H "Cookie: sid=1" "$b/get?name=../p.json" 2>&1 | head -5',
        # (with no quotes)
        "curl -s http://127.0.0.1:5000/get?name=../p.json",
        "curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:5000/../../p.json 2>/dev/null",
        SH + "curl -s $b/get?name=../p.json; echo done",
    ],
)
def test_text_only_printed_and_a_local_address_are_no_paths(tmp_path, line):
    assert in_copy(tmp_path, line) == ""


@pytest.mark.parametrize(
    "line",
    [
        # (the same names, handed to what opens a file)
        PS + "Clear-Content ../people.json",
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
        pytest.param(
            PS + 'curl.exe "$b/{..\\..\\a2\\tree\\f}" -o "#1"',
            marks=pytest.mark.skipif(sys.platform != "win32", reason="a name with \\ in it there"),
        ),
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
        SH + 'curl "$b/x" -b -c "-o" "http://localhost/../../../../a2/tree/f"',
        SH + 'curl -b ../people.json "$b/x"',
        # (with no quotes)
        "curl -s http://localhost/x -o http://localhost/../../../../a2/tree/f",
        "curl -s http://localhost/x > http://localhost/../../../../a2/tree/f",
        "curl -s http://localhost/x http://localhost/../../../../a2/{tree,x}/f",
        "curl -s http://localhost/x a/http://localhost/../../../../../a2/tree/f",
        "rm http://localhost/../../../../a2/tree/f",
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


# (as refused live, 29 Dec 2026, word for word: a Coder's scripts in its own copy)
LOADED = """mkdir -p _explore && cat > _explore/load.py <<'EOF'
import csv, os
import numpy as np
TREE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
def load():
    with open(os.path.join(TREE, "gecmis.csv"), encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    km = np.array([float(r["km"]) for r in rows])
    kilo = np.array([float(r["kilo"]) for r in rows])
    hs = np.array([r["hafta_sonu"] == "evet" for r in rows])
    y = np.array([float(r["gun"]) for r in rows])
    return km, kilo, hs, y
def rule(km, kilo, hs):
    d = 1.0 + (km > 300) + (km >= 800) + (kilo > 20) + 1.5*hs
    return d.astype(float)
EOF
cat > _explore/s1.py <<'EOF'
import sys; sys.path.insert(0, __import__('os').path.dirname(__file__))
from load import *
km, kilo, hs, y = load()
print("n", len(y), "km range", km.min(), km.max(), "kilo range", kilo.min(), kilo.max(), "hs frac", hs.mean())
print("unique km", len(np.unique(km)), "unique kilo", len(np.unique(kilo)))
print("y range", y.min(), y.max())
p = rule(km, kilo, hs)
r = y - p
print("resid mean", r.mean(), "sd", r.std(ddof=1), "max abs", np.abs(r).max(), "within .5", (np.abs(r)<=0.5+1e-9).sum())
for v in np.unique(p):
    m = p==v
    print("pred", v, "n", m.sum(), "resid mean %.3f sd %.3f min %.2f max %.2f" % (r[m].mean(), r[m].std(), r[m].min(), r[m].max()))
print("km quantiles", np.percentile(km,[0,10,25,50,75,90,100]))
print("kilo quantiles", np.percentile(kilo,[0,10,25,50,75,90,100]))
print("y quantiles", np.percentile(y,[0,10,25,50,75,90,100]))
EOF
python _explore/s1.py"""


def beside(tmp_path):
    """An agent's own copy, and the next one's."""
    made = [tmp_path / "project/.koloni/worktrees/c1" / name / "tree" for name in ("a1", "a2")]
    for one in made:
        (one / "web").mkdir(parents=True)
    return made


OWN_FIRST = [
    "{cd} && ",
    "{cd}; ",
    "{cd}\n",
    "{cd} && {cd} && ",
]


@pytest.mark.parametrize("first", OWN_FIRST)
def test_a_cd_into_its_own_copy_changes_nothing(tmp_path, first):
    own, other = beside(tmp_path)
    for path in (own.as_posix(), str(own), own.as_posix() + "/"):
        for cd in (f'cd "{path}"', f"cd '{path}'", f'Set-Location "{path}"'):
            head = first.format(cd=cd)
            assert command_facts.limit_at(head + LOADED, str(own), root=own) == ""
            for out in ("rm -rf ../../a2/tree", "echo x > ../../a2/tree/f"):
                assert command_facts.limit_at(head + out, str(own), root=own), (head, out)
    # (where the `cd` comes later, and into a folder below)
    assert (
        command_facts.limit_at(
            f'mkdir -p ".koloni/explore" && cd "{own.as_posix()}" && {LOADED}', str(own), root=own
        )
        == ""
    )
    text = written("mkdir -p t && cat > t/a.js", "require('../../../x')")
    assert command_facts.limit_at(text, str(own / "web"), root=own) == ""
    assert command_facts.limit_at("rm -rf ../../../a2", str(own / "web"), root=own)


@pytest.mark.parametrize(
    "first",
    [
        'cd "{other}" && ',
        'cd "{own}/../../a2/tree" && ',
        'cd "{own}" && cd ../../a2/tree && ',
        'cd "{own}x/../../a2/tree" && ',
        "cd ../../a2/tree; ",
        # (sh reads an unquoted `.\\.` as `..`)
        "cd {own}/.\\./.\\./a2/tree && ",
        "cd {own}/.\\./.\\./a2/tree; ",
        "cd {own}/.\\./.\\./a2/tree\n",
        "cd {own}/\\.\\./\\.\\./a2/tree && ",
        "cd {own}/web/.\\./.\\./.\\./a2/tree && ",
        # (a doubled `/`, and sh's `\\w` for `w`: one folder down, not the top nor three down)
        "cd {own}//web/../.. && cd ../a2/tree && ",
        'cd "{own}//web" && cd ../../../a2/tree && ',
        "cd {own}//web && cd ../../../a2/tree && ",
        "cd {own}\\/web && cd ../../../a2/tree && ",
        "cd {own}/\\w\\e\\b && cd ../../../a2/tree && ",
        # (what the shell makes another folder of)
        "cd {own}/~ && cd ../../../a2/tree && ",
        "cd {own}/$HOME && cd ../../../a2/tree && ",
        "cd {own}/%USERPROFILE% && cd ../../../a2/tree && ",
        "cd {own}/$(echo ../..)/a2/tree && cd ../../../a2/tree && ",
        'cd "{own}/$(echo ../..)/a2/tree" && cd ../../../a2/tree && ',
        "cd {own}/`echo ../..`/a2/tree && cd ../../../a2/tree && ",
        'cd "$(echo ../..)/a2/tree" && cd ../../../a2/tree && ',
        'cd "`echo ../..`/a2/tree"; cd ../../../../a2/tree; ',
        'cd "$(pwd)/../a3/tree" && rm -rf ../../a3/tree/web; ',
        'cd "${{x:-../a3/tree}}" && rm -rf ../../a3/tree/web; ',
        'cd "${{x:-../a3/tree}}" && cd ../../../a2/tree && ',
        # (a quote in the name)
        'cd \'{own}/web"\'; cd ../../../a2/tree; echo "x"; ',
        # (a brace in quotes is a name like any)
        'cd "{{x}}/../../../a2/tree" && ',
    ],
)
def test_a_cd_into_another_copy_is_still_a_limit(tmp_path, first):
    own, other = beside(tmp_path)
    line = first.format(own=own.as_posix(), other=other.as_posix())
    for rest in ("rm -rf web", "echo x > f", "python x.py"):
        assert command_facts.limit_at(line + rest, str(own), root=own) == command_facts.KOLONI_REACH


# A look at KOLONİ's own stays one beside parts that pipe something else (29 Dec 2026, live).
TREE_2 = ".koloni/worktrees/c1/a2/tree"
LOOKS = [
    'rm -rf .koloni/before && node --test "test/**/*.test.js" 2>&1 | grep -E "^ℹ (tests|pass)"; '
    "git status --short; git check-ignore -v .koloni/browser 2>/dev/null; echo done",
    "git check-ignore .koloni/browser | head -5",
    "ls .koloni/worktrees 2>/dev/null",
    "ls .koloni/worktrees 2>$null; node a.js | node b.js",
    "ls .koloni/worktrees 2>&1 | head -3; git diff | git apply",
    f"cat {TREE_2}/a.py; python -m pytest -q | tee out.txt",
]
NO_LOOKS = [
    "git check-ignore .koloni/browser | xargs rm -rf",
    "git check-ignore .koloni/browser; rm -rf $_",
    "git check-ignore .koloni/browser > .koloni/worktrees/x",
    "git -c core.excludesFile=x check-ignore .koloni/browser | node x.js",
    # (git at work in a copy: the repository there sets what git runs)
    f"git -C {TREE_2} status; echo done",
    f"cd {TREE_2}; git log",
    "ls .koloni/worktrees 2>&1 | xargs rm -rf",
    "ls .koloni/worktrees 2>&1 | node rm.js; git diff | cat",
    "ls .koloni/worktrees; rm -rf $_",
    "ls .koloni/worktrees > l; node rm.js < l",
    "node ls .koloni/worktrees; ls .koloni/worktrees",
    f"ls . >/dev/null/../../{TREE_2}/f",
    f"echo x 2>/dev/null > {TREE_2}/f",
    f"$t='{TREE_2}'; Remove-Item -Recurse @t",
    f"$t='{TREE_2}'; Remove-Item -Recurse $variable:t",
]


@pytest.mark.parametrize(("lines", "why"), [(LOOKS, ""), (NO_LOOKS, command_facts.KOLONI_REACH)])
def test_a_look_at_a_working_copy_whatever_stands_beside_it(tmp_path, lines, why):
    root = tmp_path / "project"
    (root / TREE_2 / "web").mkdir(parents=True)
    read = {line: command_facts.limit_at(line, str(root), root=root) for line in lines}
    assert read == dict.fromkeys(lines, why)


OWN = "/work/p/.koloni/worktrees/c1/a1/tree"


@pytest.mark.parametrize(
    ("platform", "path", "read"),
    [
        *[
            (platform, path, read)
            for platform in ("win32", "linux", "darwin")
            for path, read in (
                (OWN, ""),
                (OWN + "/", ""),
                (OWN + "/web", 'cd "web"; '),
                (OWN + "/web/a-b.c", 'cd "web/a-b.c"; '),
                (OWN + "//web", None),
                (OWN + "/web//x", None),
                (OWN + "/./web", None),
                (OWN + "/../x", None),
                (OWN + "/~", None),
                (OWN + "/$HOME", None),
                (OWN + "/%USERPROFILE%", None),
                (OWN + "/$(echo ..)/x", None),
                (OWN + "/a b", None),
                (OWN + "/\\web", None),
                (OWN + "\\/web", None),
                (OWN + "/.\\./x", None),
                (OWN + "x", None),
            )
        ],
        # (`\\` parts a path's folders on Windows; elsewhere it is a letter of a name)
        ("win32", OWN.replace("/", "\\") + "\\web", 'cd "web"; '),
        ("linux", OWN.replace("/", "\\") + "\\web", None),
        ("darwin", OWN + "\\web", None),
    ],
)
def test_a_cd_into_its_own_copy_is_read_by_the_platforms_paths(monkeypatch, platform, path, read):
    line = f"cd {path} && ls"
    monkeypatch.setattr(own_data, "_short", str)  # (Windows' own call)
    monkeypatch.setattr(own_data.sys, "platform", platform)
    said = own_data._from_own(line, Path(OWN))
    monkeypatch.undo()
    assert said == (line if read is None else read + "ls")


@pytest.mark.parametrize(
    "head",
    [
        # (a delimiter that is not read to its end)
        "cat > x <<E:F\nhi\nE:F",
        "cat > x <<E,F\nhi\nE,F",
        "cat > x <<E/F\nhi\nE/F",
        # (a `<<` that starts no here-document: in quotes, a comment, a sum, escaped)
        "cat \"<<'Z'\" > y",
        "cat '<<Z' > y",
        "cat '\\' '<<Z' > y",
        'cat \\" "<<Z" > y',
        'cat "$(date) <<Z" > y',
        "cat '$( <<Z' > y",
        'cat "$(cat "<<Z" x)" > y',
        "cat x #<<'Z'",
        "cat x;#<<Z",
        "cat $((1<<Z))",
        "cat \\<<Z",
        "cat ${x:-<<Z }",
        "cat $[ 1<<Z ]",
        # (sh joins a line continued with `\\`: the next one is no text yet, and `sh` reads it)
        "cat > x <<'Z' \\\n; rm -rf ../../a2",
        "sh -s \\\ncat > x <<'Z'",
        "cat > x <<ZED\nhi\nZ\\\nED",
    ],
)
def test_a_command_under_what_is_no_here_document_is_still_a_limit(tmp_path, head):
    for first in ("", "mkdir t && "):
        line = f"{first}{head}\nrm -rf ../../a2/tree/web\nZ"
        assert in_copy(tmp_path / (first and "t"), line) == command_facts.KOLONI_REACH


@pytest.mark.parametrize(
    "line",
    [
        written("cat > 'a b.md'", "../x"),
        written('cat > "$(date).md"', "../x"),
        written('echo "it\'s #1" && cat > a.md', "../x"),
        written("cat a.md $#", "../x"),
        written("cat 2>/dev/null > a.md", "../x"),
        "cat <<EOF>a.md\n../x\nEOF",
        'git commit -m "fix #1" -m "$(cat <<\'EOF\'\nsee ../web\nEOF\n)"',
    ],
)
def test_text_of_a_here_document_beside_quotes_is_no_path(tmp_path, line):
    assert in_copy(tmp_path, line) == ""


def test_a_cd_to_a_name_in_braces_is_read(tmp_path):
    for line in ('cd "{x}" && ls', "cd {x}; ls", 'cd "" && ls'):
        assert in_copy(tmp_path / str(len(line)), line) == "", line


RM = "rm -rf ../../a2/tree/web"


@pytest.mark.skipif(sys.platform != "win32", reason="a path with \\ in it")
def test_a_cd_whose_last_quote_sh_reads_as_text_is_not_taken_off(tmp_path):
    """`"C:\\...\\tree\\"`: sh takes the quote for a letter, so its `cd` goes on to the next one,
    fails, and what looks like a text after it runs."""
    own = tmp_path / "project" / ".koloni" / "worktrees" / "c1" / "a1" / "tree"
    own.mkdir(parents=True)
    path = str(own).replace("/", "\\")
    for last in ("\\", "\\a\\"):
        for between in ("&&", ";"):
            line = f'cd "{path}{last}" {between} echo "; {RM} #"'
            assert command_facts.limit_at(line, str(own), root=own), line


@pytest.mark.parametrize(
    "line",
    [
        "null=../../a2/tree/web/index.html; echo x > $null",
        "null=web/index.html; cd ../../a2/tree; echo x > $null",
        "read null < x; cd ../../a2/tree; ls 2>$null",
        "cd ../..; ls *>$null",
    ],
)
def test_null_is_sh_s_own_variable_too(tmp_path, line):
    assert in_copy(tmp_path, line) == command_facts.KOLONI_REACH


# --- a pattern a line looks for by is no path (K348) --------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        # (as it was met)
        r"""(Get-Content a.js -Raw) -replace ".*\r?\n", "" | Set-Content a.js""",
        r"""$t -creplace '.*\r?\n','' | Set-Content a.js""",
        r"""$t -replace "a", "b" -replace ".*\w+?", "" | Set-Content a.js""",
        r"""if ($t -match ".*\r?\n") { Set-Content a.js x }""",
        r"""$t -split ".*\r?\n" | Set-Content a.js""",
        r"""Get-Content a | Where-Object { $_ -notmatch ".*\w+?" } | Set-Content b""",
        r"""Select-String -Pattern ".*\r?\n" a.js | Set-Content b.js""",
        r"""Get-Content a.js | Select-String ".*\w?" | Set-Content b.js""",
        r"""grep -E ".*\w?" a.js > b.js""",
        r"""rg ".*\w+" src > b.txt""",
        r"""sed -i 's/.*\r?\n//' a.js""",
        r"""sed 's/.*\/w*//g' a.js > b.js""",
    ],
)
def test_a_pattern_is_no_path(places, line):  # noqa: F811
    tree, _koloni, runtime = places
    assert command_facts.limit_at(line, ".", root=tree, runtime=runtime) == ""
    top = tree.parents[4]  # (the project's own folder)
    assert command_facts.limit_at(line, ".", root=top, runtime=runtime) == ""


@pytest.mark.parametrize(
    "line",
    [
        r"Get-ChildItem .*/w* | Remove-Item",
        "rm -rf .*/w*",
        "Remove-Item '.*/w*'",
        "rm -r $x -match '.*/w*'",
        "Remove-Item $x -match '.*/w*'",
        "Remove-Item .*/w*; $t -replace '.*/w*',''",
        # (what is put in may be a path; so is a search's second word, `-Path`, a glob)
        "Remove-Item ('x' -replace 'x','.*/w*')",
        "Select-String x '.*/w*' | Remove-Item",
        "Select-String -Path '.*/w*' -Pattern x | Remove-Item",
        "rg -g '.*/w*' x > b",
        # (one that names it is read as before, and what runs in a quote is)
        "$t -replace '.koloni/worktrees','' | Set-Content x",
        '$t -match "$(rm .*/w*)" | Set-Content x',
        "bash -c 'rm -r .*/w*'",
        # (a quoted text goes on past its quote, or sh runs what stands before the operator)
        """x='rm -r --'; $x -match ".kolon"i/worktrees""",
        "x='rm -r --'; $x -match '.kolon'i/worktrees",
        "x='rm -r --'; $x -match '.kolon''i/worktrees'",
        "x='rm -r --'; $x -match '.k*/worktrees'",
    ],
)
def test_a_wildcard_for_koloni_that_is_a_path_is_a_reach(places, line):  # noqa: F811
    tree, _koloni, runtime = places
    top = tree.parents[4]
    why = command_facts.limit_at(line, ".", root=top, runtime=runtime)
    assert why == command_facts.KOLONI_REACH


# To sh an operator is a plain word, and what stands before it a program; what sed puts in is a path
# to what reads its output (the review of 30 Dec 2026).
@pytest.mark.parametrize(
    "line",
    [
        "x='rm -r --'; $x -match '../../n/tree'",
        "x='rm -r --'; $x -replace '../../n'",
        """x='rm -r --'; $x -split "../../n\"""",
        "read x; $x -match '../../n'",
        "$RM -notmatch '../../n/tree'",
        "$(echo rm -r --) -match '../../n'",
        "x='cat'; $x -match '../../n/tree/a.txt' > leak.txt",
        "echo x | sed 's|x|../../n|' | xargs rm -r",
        "echo x | sed 's|.*|../../n|' | xargs rm -r",
        "sed 's|../../n/tree/a.txt|y|' ../../n/tree/a.txt",
    ],
)
def test_an_operand_sh_may_hand_to_a_program_is_a_reach(places, line):  # noqa: F811
    tree, _koloni, runtime = places
    why = command_facts.limit_at(line, ".", root=tree, runtime=runtime)
    assert why == command_facts.KOLONI_REACH
