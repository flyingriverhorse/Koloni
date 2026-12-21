"""Which judged file steps `recall_output` does not give again (`commands.recallable`)."""

# A judged file step's row (`OutsideMixin._said_on_row`), and the words of its facts that keep its
# output from being given again: a secret's, a key's, a store's, a CLI's settings, a hidden text.
SAW_HEAD = "KOLONİ saw: "
SECRET_SEEN = (
    "like a secret",
    "like a key",
    "logins or keys",
    "whole computer",
    "not shown to you:",
)


def held(why_asked: str | None) -> bool:
    """Whether a call asked about is kept from being given again: any but a judged file step's
    ("KOLONİ saw: …"), and of those a secret's, a key's or a CLI's settings - a plain read
    outside the judge let through is given again, as any read.
    shortcut: by the row's own words (`SECRET_SEEN`); key the row by its facts' kinds if they
    drift."""
    if why_asked and why_asked.startswith(SAW_HEAD):
        return any(one in why_asked for one in SECRET_SEEN)
    return bool(why_asked)
