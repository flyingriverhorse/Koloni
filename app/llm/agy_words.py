"""A word sent to agy while it works: its PreInvocation hook, run before each call of its model,
asks KOLONİ's door for what waits, and what it prints as `injectSteps` that call reads as the
user's (measured on 1.6.2 and 1.6.4, 26 Dec 2026; a second line on its stdin it reads only after its
turn).

Each word is handed once, to agy's own conversation and none of its sub-agents'. It is taken once a
step of the model call it was handed to comes, or the answer; not sent where no model call came
after it, and unknown where one was handed it and nothing more was heard."""

from app.llm.delivery import NOT_SENT, TAKEN, Deliveries, Delivery

# The tool its hook calls on its door (`agy_hook`), as `DOOR_TOOL`: no agent is offered it.
WORDS_TOOL = {
    "type": "function",
    "function": {
        "name": "words",
        "description": "What waits for agy, before it asks its model.",
        "parameters": {"type": "object", "properties": {}},
    },
}
# The first version PreInvocation was measured on: an older one is started without that hook.
HEARS_FROM = (1, 6, 2)
# How long agy waits for that hook; past it, it goes on without (as where it fails).
WORDS_SECONDS = 20


class Words:
    """The words sent into one run."""

    def __init__(self) -> None:
        self.deliveries = Deliveries()
        self.waiting: list[Delivery] = []
        self.handed: list[tuple[Delivery, int]] = []  # with the first step of its model call

    async def steer(self, text: str) -> Delivery:
        """A word for its next model call."""
        one = self.deliveries.sent(text)
        if one.outcome is None:
            self.waiting.append(one)
        return one

    def hand(self, told: dict, main: str | None) -> dict:
        """What its hook prints before a model call (`told`: what agy told the hook)."""
        if not self.waiting or main is None or told.get("conversationId") != main:
            return {}
        first = told.get("initialNumSteps")
        first = first if isinstance(first, int) else 0
        given, self.waiting = self.waiting, []
        self.handed += [(one, first) for one in given]
        return {"injectSteps": [{"userMessage": one.text} for one in given]}

    def heard(self, step: object = None) -> None:
        """A step of its own conversation came (None: its answer): what its model call was handed
        is taken."""
        left = []
        for one, first in self.handed:
            if step is None or isinstance(step, int) and step >= first:
                self.deliveries.settle(one, TAKEN)
            else:
                left.append((one, first))
        self.handed = left

    def over(self) -> None:
        """Its run ended."""
        self.deliveries.closed = True
        waiting, self.waiting = self.waiting, []
        for one in waiting:
            self.deliveries.settle(one, NOT_SENT)
        self.deliveries.over()
