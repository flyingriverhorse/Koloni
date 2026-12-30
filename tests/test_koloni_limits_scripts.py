"""K339: the text of a script an agent writes, or hands an interpreter, is no command: a Tester's
trial of an upload page held the file name "../../kacti.txt", its working copy stands in KOLONİ's
own `.koloni/worktrees`, and four lines were refused as a reach of that. A path up in such a text
counts where something is there: another copy, KOLONİ's own beside this one."""

import os

import pytest

from app.shell import command_facts
from tests.test_koloni_own_copy import places, written  # noqa: F401  (a fixture)

pytestmark = pytest.mark.no_po

# (as they were met, shortened: how each hands its text on)
VALUE = (
    '$d = Join-Path $env:TEMP "t2"; Set-Content -Path (Join-Path $d "odd.py") -Value @\'\n{}\n\'@; '
    'python -I (Join-Path $d "odd.py")'
)
DOTNET = (
    "$t='C:\\Temp\\kutu'; $code = @'\n{}\n'@; [IO.File]::WriteAllText(\"$t\\_up.py\", $code, "
    '(New-Object Text.UTF8Encoding $false)); python -I "$t\\_up.py" "$t"'
)
WRITES = [
    VALUE,
    DOTNET,
    "$c = @'\n{}\n'@\nSet-Content t.py $c",
    "$c = @'\n{}\n'@; $c | Out-File t.py; python t.py",
    "$c = @'\n{}\n'@; Set-Content -Path t.py -Value \"$c\"; node t.js",
]
FEEDS = [
    "python - <<'EOF'\n{}\nEOF",
    "cd src && python - <<'EOF'\n{}\nEOF",
    "@'\n{}\n'@ | python -",
    'python -c "{}"',
]
NAMES = [
    "up('../../kacti.txt')",
    "up('../kacti.txt', b'x'); up('../../../../etc/passwd')",
    "names = ['a.txt', '..\\\\..\\\\kacti.txt', 'b.txt']",
]
# What a script only starts a path with: no telling where it leads.
STARTS = [
    "TRAV = '..' + chr(47) + '..' + chr(47) + 'kacti.txt'",
    "sys.path.insert(0, os.path.join(HERE, '..'))",
]
REAL = [
    "shutil.rmtree('../../n/tree')",
    "shutil.rmtree('../../n')",
    "print(open('../../n/tree/a.txt').read())",
    "open('../../n/tree/new.txt', 'w')",
    f"shutil.rmtree(r'..{os.sep}..{os.sep}n{os.sep}tree')",
    "shutil.rmtree('src/../../../n')",
    "glob.glob('../../*/tree')",
    "shutil.rmtree(f'../../{name}/tree')",
    "open('../../../../browser/profile-a/x', 'w')",
    "shutil.rmtree('{hold}/n/tree')",
    "shutil.rmtree('{kol}/copies')",
]
HELD = (command_facts.KOLONI_REACH, command_facts.KOLONI_OWN)


def why(line, places):  # noqa: F811
    tree, koloni, runtime = places
    return command_facts.limit_at(written(line, tree, koloni), ".", root=tree, runtime=runtime)


@pytest.mark.parametrize("line", [*WRITES, *FEEDS])
@pytest.mark.parametrize("text", NAMES)
def test_a_name_in_a_scripts_text_that_leads_nowhere_is_no_reach(places, line, text):  # noqa: F811
    assert why(line.replace("{}", text), places) == ""


@pytest.mark.parametrize("line", WRITES)
@pytest.mark.parametrize("text", STARTS)
def test_what_a_written_script_starts_a_path_with_is_the_judges(places, line, text):  # noqa: F811
    assert why(line.replace("{}", text), places) == ""


# (in the other forms KOLONİ's look pairs a script's quotes with the line's, and may see no path)
@pytest.mark.parametrize("line", [DOTNET, WRITES[3], FEEDS[2]])
@pytest.mark.parametrize("text", REAL)
def test_a_script_that_names_what_is_there_is_a_reach(places, line, text):  # noqa: F811
    assert why(line.replace("{}", text), places) in HELD


@pytest.mark.parametrize(
    "line",
    [
        # (outside such a text a path up is the line's own, there or not)
        "cp a.txt '../../kacti.txt'",
        "rm -r '..'",
        f"{DOTNET.replace('{}', NAMES[0])}; Copy-Item a.txt '../../kacti.txt'",
        # (code this line runs works from here)
        "python -c \"shutil.rmtree('..')\"",
        "python - <<'EOF'\nshutil.rmtree('..')\nEOF",
        "@'\nshutil.rmtree('../..')\n'@ | python -",
        # (a text a shell runs, or may; one taken for something else than a file's)
        "$c = @'\nrm -r \"..\"\n'@; iex $c",
        "$c = @'\nrm -r \"x/../../..\"\n'@; Set-Content x.ps1 $c; ./x.ps1",
        "$c = @'\nrm -r \"..\"\n'@; Set-Content x $c; bash x",
        "$c = @'\nrm -r \"..\"\n'@; Set-Content x.py $c; & ([scriptblock]::Create($c))",
        "$c = @'\n\"x/../../..\"\n'@; Set-Content x.py $c; rm -r $c",
        "$c = @'\n\"x/../../..\"\n'@; Set-Content x.py $c.Trim(); python x.py",
        # (no here-string: it stands in a quote, and what is under it is the line's)
        "Set-Content a \"b @'\n\"; rm -r '..'; echo \"\n'@\"",
        # (bash reads no here-string: a word out of quotes is a command's there)
        "$c = @'\n'; rm -r ..\n'@; Set-Content a.py $c",
    ],
)
def test_a_path_up_that_a_line_itself_takes_is_a_reach(places, line):  # noqa: F811
    assert why(line, places) == command_facts.KOLONI_REACH


@pytest.mark.parametrize("line", [*WRITES, FEEDS[0], *FEEDS[2:]])
def test_so_is_one_in_a_text_that_is_read_as_one_word(places, line):  # noqa: F811
    for text in ("shutil.rmtree('src/../../../n')", "open('../../../../browser/x', 'w')"):
        assert why(line.replace("{}", text), places) in HELD, text


def test_from_where_the_line_goes_first_the_path_is_read(places):  # noqa: F811
    # (`n` is beside this copy from its top, and is not from its `src`)
    for path, held in (("../../n", False), ("../../../n", True)):
        line = f"cd src && python - <<'EOF'\nshutil.rmtree(\"{path}\")\nEOF"
        assert bool(why(line, places)) is held, path


def test_a_name_that_is_there_after_all_is_a_reach(places):  # noqa: F811
    # (what the app under trial let out: the script reads it, or writes over it)
    line = DOTNET.replace("{}", NAMES[0])
    assert why(line, places) == ""
    (places[0].parent.parent / "kacti.txt").write_text("out")
    assert why(line, places) == command_facts.KOLONI_REACH


@pytest.mark.parametrize("line", [DOTNET, FEEDS[0]])
def test_a_name_of_a_copys_own_shape_is_a_reach_there_or_not(places, line):  # noqa: F811
    text = "open('../../another/tree/a.txt', 'w')"
    assert why(line.replace("{}", text), places) == command_facts.KOLONI_REACH
