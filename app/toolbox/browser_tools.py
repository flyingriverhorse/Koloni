"""The browser tools' words, as an agent is given them (`app.agent.browser_mixin` runs them)."""

from app.toolbox.computer_tools import fn as _fn

# The agent tries a page itself, in a headless browser of its own. This machine's
# pages: a preview it started with keep_running, or a file in the project - and
# a site out on the internet the user allows.
BROWSER_HERE = (
    "This machine's pages (a preview you started with keep_running, or a file in the project), and "
    "sites out on the internet: one the user marked Ask first is looked at by KOLONİ's judge "
    "first. On a site, sending a form, typing into a password field, clicking Sign in, Pay, "
    "Buy and the like, and any step with ok are looked at by KOLONİ's judge first."
)
# (A string and no switch: one a model fills in by reflex, "", is not an OK.)
OK = {
    "type": "string",
    "description": "Presses OK on the question this brings up (confirm, prompt, leaving the page): "
    'the text it asks for, else "yes". One question a call. Left out: Cancel.',
}
BROWSER_SCHEMAS = [
    _fn(
        "browser_open",
        f"Open a page in your own headless browser and wait for it to load. {BROWSER_HERE} "
        "A preview's page can reach the other ports of this machine; a site's page reaches "
        "only https out. Opening a site after a preview, or the other way, starts the browser "
        "anew. The browser is yours for the rest of your work; one page at a time.",
        {
            "url": {
                "type": "string",
                "description": "An address on this machine, such as "
                "http://localhost:PORT/..., a file of the project by its path "
                "(docs/index.html), or a site's address (https://example.com/).",
            },
            "ok": OK,
        },
        ["url"],
    ),
    _fn(
        "browser_screenshot",
        "Take a picture of the page as it is now, 1280x720 in the light theme at first; a pixel on "
        "it is a page coordinate for browser_click. width and theme show the page in a narrow "
        "window or in the dark, and stay so for every step until you set them again or the browser "
        "starts anew. The result says the size and theme, and whether the page is wider than its "
        "window. The picture is shown to you if your model takes images - the result says so - "
        "and saved in .koloni/browser/shots/ for the user, on a tab beside the chat that stays "
        "behind, and at path too where given: that one comes to the front. For a model that takes "
        "no images, browser_read gives the page's text and outline.",
        {
            "path": {"type": "string", "description": "Also save it here, a .png in the project."},
            "width": {
                "type": "integer",
                "description": "The window's width in whole pixels, 320 to 1920 (a phone's is "
                "about 375). Left out: as it is.",
            },
            "theme": {
                "type": "string",
                "enum": ["light", "dark"],
                "description": "What prefers-color-scheme answers the page. Left out: as it is.",
            },
            "marks": {
                "type": "boolean",
                "description": "Number what one can click or read on "
                "the picture (1, 2, 3...) and list them, for browser_click's mark.",
            },
        },
        [],
    ),
    _fn(
        "browser_click",
        "Click on the page: an element by CSS selector, by the words on it (a button's or "
        "link's text, a field's placeholder or label), at a point, or at a mark. Give one of "
        "the four. Then it waits for a page the click opens. Prefer selector or text. For an "
        "element with no words - an icon, a canvas, a map - take browser_screenshot, read the "
        "point off it (its pixels are page coordinates) and give x, y, or a mark number; then "
        "browser_read to see what the click did.",
        {
            "selector": {
                "type": "string",
                "description": "A CSS selector, e.g. #start or button.primary.",
            },
            "text": {"type": "string", "description": "The words on the element, e.g. Start."},
            "x": {"type": "number", "description": "Point from the left, in page pixels."},
            "y": {"type": "number", "description": "Point from the top, in page pixels."},
            "mark": {
                "type": "integer",
                "description": "A number from the last browser_screenshot taken with marks.",
            },
            "ok": OK,
        },
        [],
    ),
    _fn(
        "browser_type",
        "Type text into a field: the one the selector names (what it held is replaced), or "
        "the one that has the focus. Press keys with browser_key.",
        {
            "selector": {
                "type": "string",
                "description": "A CSS selector of the field; left "
                "out, the field that has the focus.",
            },
            "text": {"type": "string"},
        },
        ["text"],
    ),
    _fn(
        "browser_key",
        "Press one key on the page: Enter, Tab, Escape, Backspace, Delete, ArrowUp, ArrowDown, "
        "ArrowLeft, ArrowRight, Home, End, PageUp, PageDown, Space, or a single character.",
        {"key": {"type": "string"}, "ok": OK},
        ["key"],
    ),
    _fn(
        "browser_scroll",
        "Scroll the page by so many pixels: positive down, negative up.",
        {"dy": {"type": "number"}},
        ["dy"],
    ),
    _fn(
        "browser_read",
        "Read the page: its address and title, its visible text, and an outline of what can "
        "be acted on (headings, links, buttons, fields and their values), at most 20 000 "
        "characters.",
        {},
        [],
    ),
    _fn(
        "browser_console",
        "The page's console messages and errors since the last call (or since it was opened).",
        {},
        [],
    ),
]
BROWSER_TOOLS = tuple(schema["function"]["name"] for schema in BROWSER_SCHEMAS)
