"""KOLONİ's words on a command: why a line is not let by unjudged (`PLANTED`, `PLANTED_READ`), and
the head of take_in's pull request (`PR_SHOWN_HEAD`)."""

# Why an ordinary line is not let by unjudged - an agent wrote what it runs, or a file it may
# read or load: a setting, manifest, lock or hook (`x.npmrc` the line does not name - npm reads one
# it is pointed at), not its program. (An old record's reason goes on past the place.)
PLANTED = "an agent wrote its program ({place})"
PLANTED_READ = "an agent wrote a file this line may read or load ({place})"
PLANTED_SAYS = (PLANTED.partition("(")[0], PLANTED_READ.partition("(")[0])
# take_in's `gh pr create` card (k-take-in-mesaj): KOLONİ's one line, then the pull request's title
# and body as they are sent - the page shows them quoted, apart from it (`CommandApproval`'s
# `PR_SAYS`): the card's reason in place of "what it sends is not seen", which is not so here.
PR_SHOWN_HEAD = "It reaches beyond this machine (gh) and opens this pull request, as it is sent:"
