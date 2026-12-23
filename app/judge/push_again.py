"""What the push question says of a push asked again after its refusal (0.2.1; `push_ask.prompt`).

Seen live: "Push main there." was refused for the `.env` it sends, "Push it with the .env." because
it did not name main - each sentence named what the other lacked, and no push ever went. The
message whose push to this very place was refused, none sent there since, is marked (`MARK`: a fact
of the chat's records, `push_words.refused_before`); whether the two sentences together ask is the
judge's reading (`AGAIN`), said only where such a message is shown and the push has kinds to
name."""

MARK = " [answered earlier - its push was refused]"
LEGEND = (
    f"\n- {MARK.strip()}: a message answered before this one, whose push to this same place was "
    "refused then and has not gone since: by itself it asks for nothing now."
)
AGAIN = (
    f"\nThis push was asked before and refused, in the message marked {MARK.strip()} below. Where "
    "a sentence of the newer message this push is of asks for that push again and names what the "
    "earlier one did not, read the two together: what the earlier one named (main, a force push, a "
    'file) still holds. Then "asks" is "yes", "quote" the newer sentence, "named" the kinds either '
    "of them names. It does not hold where a word of theirs since takes it back, or the newer "
    'sentence names another branch or place; a word that only agrees ("sure", "carry on") asks for '
    "no push; and a kind or a file above that neither names is still not asked for. Example (not "
    'their words): "Put it on main." was refused for the id_rsa it sends, then "id_rsa can go as '
    'well, send it up." - "named": ["main", "secrets"]. Then "Send it up." alone - a no.'
)
