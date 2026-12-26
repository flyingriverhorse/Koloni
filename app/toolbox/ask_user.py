"""The ask_user tool as its model is told of it."""

from app.toolbox.computer_tools import fn as _fn

ASK_USER_SCHEMA = _fn(
    "ask_user",
    "Ask the user a question and wait for their answer. Use it when the request is "
    "ambiguous, when you need a decision only they can make, or before a step that is hard "
    "to undo. Not for what you can find out yourself, and never for a secret: ask_secret. "
    "The question is one or two plain sentences: what it means for them, and what you recommend "
    "and why in half a line. The choices go in options and nowhere else: the one you recommend "
    "first, each a few words on what happens for them. Commands, branch and file names only where "
    "they need them to decide. For example: \"The helpers are ready and tested. I can't add them "
    "yet: you have unsaved work in the same files. Shall I save your work as it is and then add "
    'them? I\'d do that: nothing gets lost." with "Yes, save mine and add them", "Leave it, '
    'I\'ll do it myself", "Throw the new work away".',
    {
        "question": {
            "type": "string",
            "description": "The question, and only what they need to know to answer it.",
        },
        "options": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Optional: 2 to 6 short answers to choose from, not said in the "
            "question too. The user can always write their own answer instead.",
        },
    },
    ["question"],
)
