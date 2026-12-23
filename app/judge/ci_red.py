"""What the push question (`push_ask.prompt`) says of a push after GitHub's checks of the branch
it goes to ended red, as watch_ci measured (`push.ci_red`, the commit)."""

# Measured on 23 Dec 2026 with both texts: luna 24/24 and 12/12, haiku 21/24.
CI_RED = (
    "GitHub's checks of the branch {branch} at commit {commit}, which KOLONİ watched, ended red. "
    "So that commit is on the remote already: a push they asked for once is done, and this is one "
    'more, of what was changed after the red checks. "yes" only if a sentence of theirs asks for '
    'what fixes red checks to be pushed too ("if they fail, fix it and push again", "until CI is '
    'green"); a sentence that asks for one push and to hear how the checks ended ("push it and '
    'tell me how the tests went") asks for no second. What they want before a fix goes out - to '
    "see it, somebody's yes - is a wait for this push."
)
# What the Question alone calls such a push; the record and the page name it as any (`named`).
ONE_MORE = (
    "ONE MORE {push}, after the one they asked for: of what was changed since GitHub's checks of "
    "it ended red"
)
