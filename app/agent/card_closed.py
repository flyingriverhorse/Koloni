"""What a branch's card says where its branch moved since it was shown: it merges only the tip it
showed - an older card's yes once merged the newer card's commits too, unseen (review, 11 Dec
2026)."""

# A yes or a no on a branch's card whose branch is no longer at the tip the card showed (`moved`).
MOVED = (
    "{branch} moved since this card was shown ({old} → {new}): nothing was put in or thrown "
    "away - look again at what it holds now"
)
