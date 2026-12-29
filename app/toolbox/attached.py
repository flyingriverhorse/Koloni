"""What an agent with files the user attached is offered: to read one, to put one into the project,
and to hand one on (`AgentRunner._offered_files`)."""

from app.toolbox.computer_tools import fn as _fn

# To the Lead, those of the chat's messages; to a sub-agent, those handed to it. It only reads.
READ_ATTACHMENT_SCHEMA = _fn(
    "read_attachment",
    "Read the text of a file the user attached, by its name: code and text as they are, a "
    "PDF's or a Word file's text page by page. A big one comes in parts: ask again with start.",
    {
        "name": {"type": "string", "description": "The file's name, as listed."},
        "start": {"type": "integer", "description": "Optional: the line to read from (1 first)."},
    },
    ["name"],
)
# Beside it, to an agent that may write files: a write as write_file's is, by that tool's tile and
# switch (`AttachmentsMixin._may_save`) - a tool of its own as a CLI that works natively has no
# write_file of KOLONİ's.
SAVE_ATTACHMENT = "save_attachment"
SAVE_ATTACHMENT_SCHEMA = _fn(
    SAVE_ATTACHMENT,
    "Put a file the user attached into the project as it is, byte for byte: a picture, a PDF, a "
    "font, any file.",
    {
        "name": {"type": "string", "description": "The file's name, as listed."},
        "path": {
            "type": "string",
            "description": "Where it goes, relative to the project folder, with its file name.",
        },
    },
    ["name", "path"],
)
# The files handed on with spawn_agent or message_agent, when there are any to hand on.
ATTACHMENTS_PROPERTY = {
    "type": "array",
    "items": {"type": "string"},
    "description": "Optional: names of files the user attached to hand on with it, for the "
    "receiver to read or save in its own work.",
}
# (The same, while read_attachment is switched off on the Tools page.)
ATTACHMENTS_UNREAD = {
    **ATTACHMENTS_PROPERTY,
    "description": "Optional: names of files the user attached to hand on with it.",
}
