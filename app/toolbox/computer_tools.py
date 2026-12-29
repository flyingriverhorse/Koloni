"""The computer_* tools as a model is offered them (`app.agent.computer_mixin` runs them)."""

from app.computer.base import MOST_TYPED


def fn(name: str, description: str, properties: dict, required: list[str]) -> dict:
    """A tool's schema, in the form a model takes it."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


_WINDOW = {"type": "integer", "description": "The window's id, from computer_windows."}
_ELEMENT = {"type": "integer", "description": "An element's number in the last computer_read."}
_X = {"type": "number", "description": "A pixel across the last computer_look of this window."}
_Y = {"type": "number", "description": "A pixel down the last computer_look of this window."}
THEN = ("read", "look", "nothing")
_THEN = {
    "type": "string",
    "enum": [*THEN],
    "description": "How the window comes back with this step, as it is after it: read (its "
    "elements with new numbers), look (a picture) or nothing. Left out: the way you used it last.",
}
_WEB = (
    "What is on the public web you find and read with web_search and read_page where you have "
    "them, quicker and whole, and a page you built with browser_open: the user's own browser is "
    "for what needs their sign-in, or what they want to see done there."
)

COMPUTER_SCHEMAS = [
    fn(
        "computer_windows",
        "List the open windows of the user's computer: each one's id, program, title and place. "
        "Start here to see and use a desktop program - one you built, or one the user asked you to "
        f"use. {_WEB} Say which window at each step. Work behind the user's windows while they "
        "are at the computer; in front (computer_window) where they are not and it is quicker or "
        "the program needs it, or where they ask to watch. This list says when they last touched "
        "mouse or keyboard. Each step's answer shows the "
        "window as it is after it: go on from that, without looking again. Do what the user asked "
        "to its end, its ordinary effects with it (a mail opened to be read is then marked read): "
        "do not stop short to spare them. Change no more of a program's view than the work needs.",
        {},
        [],
    ),
    fn(
        "computer_look",
        "Take a picture of one window, covered or not, or of the whole screen where no window is "
        "given. It is shown to you if your model takes images - the result says so - and to the "
        "user under the step. A pixel on it is a point for computer_press and computer_scroll.",
        {
            "window": _WINDOW,
            "part": {
                "type": "array",
                "items": {"type": "number"},
                "description": "Only this part of the last picture, larger: [left, top, width, "
                "height] in its pixels. Points stay those of the whole picture.",
            },
        },
        [],
    ),
    fn(
        "computer_read",
        "Read what is in a window: its buttons, fields, menus and texts, each with a number for "
        "computer_press and computer_type. Prefer it to a picture where you want to press or write "
        "something. A program that draws its own controls may show nothing: look at it then.",
        {"window": _WINDOW},
        ["window"],
    ),
    fn(
        "computer_press",
        "Press an element by its number from computer_read - this leaves the user's mouse alone - "
        "or a point of the last picture, with the mouse once the user pauses. Give to_x and to_y "
        "to drag there. Its answer shows the window after it. What you already know the steps of - "
        "a form, a calculation, a drawing, a way through a menu - give in one call as `steps`: "
        "quicker than one by one.",
        {
            "window": _WINDOW,
            "element": _ELEMENT,
            "x": _X,
            "y": _Y,
            "button": {"type": "string", "enum": ["left", "right"]},
            "double": {
                "type": "boolean",
                "description": "A double click: it opens a file in a list, which a press chooses.",
            },
            "to_x": {"type": "number", "description": "Drag from the point to here."},
            "to_y": {"type": "number", "description": "Drag from the point to here."},
            "steps": {
                "type": "array",
                "maxItems": 100,
                "items": {
                    "type": "object",
                    "properties": {
                        "element": _ELEMENT,
                        "name": {
                            "type": "string",
                            "description": "The words on an element, in place of its number: for "
                            "one that comes with an earlier step.",
                        },
                        "x": _X,
                        "y": _Y,
                        "to_x": {"type": "number"},
                        "to_y": {"type": "number"},
                        "button": {"type": "string", "enum": ["left", "right"]},
                        "double": {"type": "boolean"},
                        "text": {
                            "type": "string",
                            "description": "Write this there: at most "
                            f"{MOST_TYPED} characters where no element is given.",
                        },
                        "keys": {"type": "string", "description": "Press these keys."},
                        "times": {"type": "integer"},
                        "dy": {"type": "integer", "description": "Scroll."},
                    },
                },
                "description": "Several steps in this window, in order, in place of element or x "
                'and y: [{"element": 4}, {"element": 7, "text": "tea"}, {"keys": "enter"}]. It '
                "stops at the first that fails, or that opens another window, and says which were "
                "done.",
            },
            "then": _THEN,
        },
        ["window"],
    ),
    fn(
        "computer_type",
        "Write text: into a field by its number (what it held is replaced), or where the keyboard "
        f"is in the window: at most {MOST_TYPED} characters where no element is given, for there "
        "it is typed letter by letter while the user waits for their keyboard. Write longer text "
        "by number, or into a file the program opens. A form's fields go in one call: "
        "computer_press with steps. On Windows a slider or spinner takes a number in the range "
        "its line says. What you write into a terminal is judged as a "
        "command; one is better run without the screen.",
        {"window": _WINDOW, "element": _ELEMENT, "text": {"type": "string"}, "then": _THEN},
        ["window", "text"],
    ),
    fn(
        "computer_keys",
        "Press a key or a combination in a window: enter, esc, ctrl+s, alt+f4, shift+tab, f5 - on "
        "a Mac cmd+s, cmd+w. Where you work behind, the user's window has the keyboard back after "
        "each step: for what closes then (a rename box, a menu) give the steps in one call "
        "(computer_press).",
        {
            "window": _WINDOW,
            "keys": {"type": "string"},
            "times": {"type": "integer", "description": "How many times (1 where not given)."},
            "then": _THEN,
        },
        ["window", "keys"],
    ),
    fn(
        "computer_scroll",
        "Scroll the list or page an element is in, or with none what scrolls in the window: the "
        "user's mouse is left alone where the program lets it. Or turn the wheel at a point of the "
        "last picture.",
        {
            "window": _WINDOW,
            "element": _ELEMENT,
            "dy": {"type": "integer", "description": "Notches: down where positive, else up."},
            "x": _X,
            "y": _Y,
            "then": _THEN,
        },
        ["window", "dy"],
    ),
    fn(
        "computer_window",
        "Minimize, maximize, restore, move or close a window, or say where you work from now on: "
        "front - the window you work in comes to the front and stays there between steps, till the "
        "user touches mouse or keyboard; behind - the user's windows stay in front (so it is till "
        "you say front).",
        {
            "window": _WINDOW,
            "action": {
                "type": "string",
                "enum": ["front", "behind", "minimize", "maximize", "restore", "move", "close"],
            },
            "left": {
                "type": "integer",
                "description": "For move, as the other three: in the numbers computer_windows "
                "gives a window's place in, not a picture's pixels.",
            },
            "top": {"type": "integer", "description": "For move."},
            "width": {"type": "integer", "description": "For move."},
            "height": {"type": "integer", "description": "For move."},
            "then": _THEN,
        },
        ["window", "action"],
    ),
    fn(
        "computer_open",
        "Open a program (Notepad, TextEdit, or one of the project), or a file in its own program; "
        "the answer names the window that came and shows it. It is held to what "
        f"run_command is, and needs it. {_WEB}",
        {
            "program": {
                "type": "string",
                "description": "A program's name as the Start menu has it (a Mac: the "
                "Applications folder), or a path from the project folder.",
            },
            "arguments": {"type": "string", "description": "What it is started with, if anything."},
            "front": {
                "type": "boolean",
                "description": "Work in front from here on, as computer_window's front does; not "
                "given: as before, at first behind the user's windows.",
            },
            "then": _THEN,
        },
        ["program"],
    ),
]
COMPUTER_TOOLS = tuple(schema["function"]["name"] for schema in COMPUTER_SCHEMAS)
