"""How a shell line holds its words together: its quotes and brackets (`shell_words`, `holding`) -
the gate's quote-aware reading (`app.shell.commands`)."""


def shell_words(line: str) -> list[str]:
    """A line's words with what each holds kept whole - its quotes, a `$( ... )` and a `( ... )`
    with the spaces and quotes inside (`"$(dirname "$(git rev-parse --git-dir)")/x"`, `((Split-Path
    $p) + '/x')`) - and what joins or redirects commands (`;` `&` `|` `<` `>` `>&` `,` a line's
    end) as words of their own. Linear; a quote or a bracket that does not close holds the rest.
    shortcut: an escaped quote (`"a\\"b"`) closes its quotes here; read escapes if that is met."""
    words: list[str] = []
    word: list[str] = []
    held: list[str] = []
    for at, char in enumerate(line):
        if holding(char, line[at - 1 : at], held) or not (char.isspace() or char in ";&|<>,"):
            word.append(char)
            continue
        if word:
            words.append("".join(word))
            word = []
        if char in "&|" and words and words[-1] == ">":  # (`2>&1`, `>& f`; `>|`: a write)
            words[-1] = ">" + char
        elif not char.isspace() or char == "\n":
            words.append(char)
    return [*words, "".join(word)] if word else words


def holding(char: str, before: str, held: list[str]) -> bool:
    """Whether `char` is in quotes or a bracket, or opens or closes one (for `shell_words`);
    `held`: the ones open, innermost last. In double quotes `$(` opens a bracket; in a bracket
    quotes open anew."""
    top = held[-1] if held else ""
    if top in ("'", '"'):
        if char == top:
            held.pop()
        elif top == '"' and char == "(" and before == "$":
            held.append("(")
        return True
    if char in "'\"(":
        held.append(char)
        return True
    if char == ")" and top == "(":
        held.pop()
        return True
    return bool(held)
