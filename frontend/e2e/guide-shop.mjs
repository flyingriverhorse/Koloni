// The guide's pictures (guide-shots.spec.ts): the small shop they are taken in, and what the scripted model says there.
// A chat's sentences stand in the picture, so each is one a user would write, and is matched from its first word on.

const CART = `"""The cart: what is in it, and what it costs."""

VAT = 0.20
DELIVERY = 4.90
FREE_DELIVERY_FROM = 50


def subtotal(items):
    return sum(one["price"] * one["count"] for one in items)


def total(items):
    before = subtotal(items)
    delivery = 0 if before >= FREE_DELIVERY_FROM else DELIVERY
    return round(before * (1 + VAT) + delivery, 2)
`
const CART_DISCOUNT = `"""The cart: what is in it, and what it costs."""

VAT = 0.20
DELIVERY = 4.90
FREE_DELIVERY_FROM = 50
DISCOUNTS = {"TEN": 0.10}


def subtotal(items):
    return sum(one["price"] * one["count"] for one in items)


def total(items, code=""):
    before = subtotal(items) * (1 - DISCOUNTS.get(code, 0))
    delivery = 0 if before >= FREE_DELIVERY_FROM else DELIVERY
    return round(before * (1 + VAT) + delivery, 2)
`
const TEST_CART = `from cart import total

TEA = [{"name": "Green tea", "price": 10, "count": 1}]


def test_vat_and_delivery():
    assert total(TEA) == 16.9


def test_free_delivery():
    assert total(TEA * 5) == 60
`
const TEST_DISCOUNT = `${TEST_CART}

def test_a_discount_code():
    assert total(TEA, "TEN") == 15.7
`
const SEARCH = `def find(products, word):
    """Every product whose name holds the word."""
    return [one for one in products if word.lower() in one["name"].lower()]
`
const README = `# Tea shop

A small web shop for tea.

    python shop.py      # run it
    python -m pytest    # run the tests
`

/** The shop's files, committed; a picture may leave one out, or change one. */
export const SHOP = {
  '.gitignore': '__pycache__/\n',
  'README.md': README,
  'cart.py': CART,
  'checkout.py': `from cart import total


def pay(items, card):
    if not items:
        raise ValueError("the cart is empty")
    return {"paid": total(items), "card": card[-4:]}
`,
  'checkout_test.py': `"""Pays one order after another with a test card."""
import time

from checkout import pay

if __name__ == "__main__":
    for n in range(1, 121):
        order = pay([{"name": "Green tea", "price": 10, "count": n}], "4242424242424242")
        print(f"order {n}: {order['paid']:.2f} paid", flush=True)
        time.sleep(0.5)
`,
  // (what /best's measure reads: how often a search reads a product's name)
  'measure.py': `"""How many names four searches read."""
from search import find


class Product(dict):
    reads = 0

    def __getitem__(self, key):
        Product.reads += 1
        return super().__getitem__(key)


products = [Product(name=f"Tea no. {n}") for n in range(50)]
for word in ("tea", "no. 7", "no. 12", "tea"):
    find(products, word)
print(Product.reads)
`,
  'search.py': SEARCH,
  'settings.txt': '# settings\nThe service listens on port 8123.\n',
  'shop.py': `"""The shop's page: python shop.py, then http://127.0.0.1:8123."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8123), SimpleHTTPRequestHandler).serve_forever()
`,
  'test_cart.py': TEST_CART,
}

/** What the discount codes change. */
export const DISCOUNTED = { 'cart.py': CART_DISCOUNT, 'test_cart.py': TEST_DISCOUNT }

const REVIEW = 'Read cart.py and its tests: is the total right?'
const TIDY = 'Tidy checkout.py: one function for each step'
const WRITE_README = 'Write a README.md: what the project is and how to run it'
const DISCOUNT = 'Take a discount code in the cart, with a test'
const FASTER = 'Make find() in search.py read less. Measure it with measure.py'
const read = path => ['read_file', { path }]
const write = (path, content) => ['write_file', { path, content }]
const learned = (file, about, text, detail) => [
  'remember',
  { text, about, file, start_line: 1, ...(detail && { detail }) },
]
const coder = (task, more) => ['spawn_agent', { role: 'Coder', task, ...more }]

// How each candidate makes the search read less, and what it says of it.
const FASTER_BY = {
  Coder: [
    `known = {}


def find(products, word):
    """Every product whose name holds the word; a word searched before is not searched again."""
    if word not in known:
        known[word] = [one for one in products if word.lower() in one["name"].lower()]
    return known[word]
`,
    'A word searched before is answered from memory.',
  ],
  'Coder 2': [
    `names = {}


def find(products, word):
    """Every product whose name holds the word; the names are read once."""
    if id(products) not in names:
        names[id(products)] = [one["name"].lower() for one in products]
    word = word.lower()
    return [one for one, name in zip(products, names[id(products)]) if word in name]
`,
    'The names are read once, for every search after it.',
  ],
  'Coder 3': [
    `def find(products, word):
    """Every product whose name holds the word."""
    word = word.lower()
    return [one for one in products if word in one["name"].lower()]
`,
    'The word is made lower case once, not for each product.',
  ],
}

/** The files the Memory picture's sentences rest on: a line each. */
export const LEARNED_FROM = {
  'api/payments.py': 'KEY = os.environ["CARD_KEY"]\n',
  'api/orders.py': 'def number(day): ...\n',
  'tests/test_pay.py': 'BANK = "http://127.0.0.1:9100"\n',
  'import/products.py': 'rows = csv.DictReader(source)\n',
  'db/001_products.sql': 'create table products (id integer primary key);\n',
  'web/search.js': 'export const index = build()\n',
  'web/colours.css': ':root { --honey: #e09a1c }\n',
}

/** What was asked -> the calls made, a list a step (or how the last message makes it), and what is said after them. */
const SAID = {
  // --- the Orchestrator
  'Review the cart: is the total right?': [
    [[['spawn_agent', { role: 'Reviewer', task: REVIEW }]]],
    `**The total is right.** VAT is added once, and delivery is free from 50\u00a0€.

One gap: an empty cart still costs 4.90\u00a0€ for delivery, and no test covers it.

Shall I have a Coder fix that?`,
  ],
  'Run the checkout test': [[[['run_command', { command: 'python -u checkout_test.py' }]]], null],
  'Start the two-step sign-in': [
    [
      [['read_backlog', {}]],
      last => {
        const task = /- (\w+) \[[^\]]*\] .Send a code by mail/.exec(last)
        return [['change_task', { task_id: task?.[1] ?? 'none', status: 'doing' }]]
      },
    ],
    'On it: the code by mail comes first.',
  ],
  'Why do payments fail here?': [
    [
      [read('api/payments.py'), read('tests/test_pay.py'), read('api/orders.py')],
      [
        learned('api/payments.py', 'card payments', 'Card payments fail until CARD_KEY is set; any value works here.'),
        learned('tests/test_pay.py', 'pay tests', 'The pay tests need the fake bank running first.'),
        learned('api/orders.py', 'order numbers', 'Orders are numbered anew each day, so a number alone names none.'),
      ],
    ],
    'CARD_KEY was not set. It is now, and the pay tests pass.',
  ],
  'Import the new products': [
    [
      [read('import/products.py'), read('db/001_products.sql'), read('web/search.js')],
      [
        learned(
          'import/products.py',
          'product import',
          'Another encoding did not help the product import; reading the header row first did.',
          '1. Another encoding: the same test failed.\n2. Header row read first: the test passed.',
        ),
        learned(
          'db/001_products.sql',
          'product table',
          'The import needs the product table made first: run db/001_products.sql.',
        ),
        learned('web/search.js', 'search index', 'New products are found only once the search index is built again.'),
      ],
    ],
    'The new products are in, and the search finds them.',
  ],
  'The courier collects our parcels at 16:00': [[], 'Noted: the courier comes at 16:00.'],
  'Keep the cart between visits': [
    [[['note_decision', { what: 'Use SQLite for the cart', why: 'One user and no server to run: a file is enough.' }]]],
    'The cart keeps its items in SQLite now. The choice is under Decided for you.',
  ],
  'Have a Coder tidy the checkout': [
    [[coder(TIDY, { background: true })]],
    'The Coder is at work on it, on a branch of its own.',
  ],
  'How far is it?': [[], 'It is still at work on checkout.py. Nothing of it is in your folder yet.'],
  'Have a Coder add a README': [
    [[coder(WRITE_README, { background: false })]],
    'The README is written. It waits on its card for you to look at.',
  ],
  'Add discount codes to the cart': [
    [[coder(DISCOUNT, { background: false })]],
    'The cart takes discount codes now, and a test covers them. The work waits on its card.',
  ],
  // --- its agents
  [REVIEW]: [
    [[read('cart.py')], [read('test_cart.py')]],
    `The total is right: VAT is added once, and delivery is free from 50\u00a0€.

Missing: an empty cart is charged 4.90\u00a0€ for delivery, and no test covers it.`,
  ],
  [WRITE_README]: [
    [[read('shop.py')], [write('README.md', README)]],
    'Wrote README.md: what the shop is, how to start it and how to run its tests.',
  ],
  [DISCOUNT]: [
    [
      [read('cart.py')],
      [write('cart.py', CART_DISCOUNT)],
      [read('test_cart.py')],
      [write('test_cart.py', TEST_DISCOUNT)],
    ],
    'The cart takes a discount code: TEN takes 10 % off. A test covers it.',
  ],
}

const BEST = '/best 3 make the search faster'
/** `/best`'s round: three Coders at once, then - with KOLONİ's order - the best one taken in. */
function round(messages) {
  const texts = messages.map(m => String(m.content))
  const ordered = texts.findLastIndex(text => text.includes('Best way: round 1, three ways tried'))
  if (ordered >= 0)
    return messages.slice(ordered).some(m => m.tool_calls?.length)
      ? 'I took in Coder 2’s: it reads each name once, and its change is small. I threw the other two away; git keeps their branches.'
      : [
          ['take_in', { agent: 'Coder 2' }],
          ['take_in', { agent: 'Coder', way: 'discard' }],
          ['take_in', { agent: 'Coder 3', way: 'discard' }],
        ]
  if (!messages.some(m => m.tool_calls?.length))
    return [
      [
        'try_ways',
        {
          looks_for: ['a search reads fewer names', 'every search finds what it found before'],
          measure: [{ what: 'Names read', command: 'python measure.py' }],
        },
      ],
      ...[1, 2, 3].map(() => coder(FASTER, { background: true })),
    ]
  // (woken by a report, before the last one's)
  if (messages.at(-1).role === 'user') return 'Not all of them are done: I wait for the rest.'
  return 'Three Coders try it, each on a branch of its own.'
}

/** The next step in one of the guide's pictures - its calls `[name, arguments]`, or what is said -; null: none of them. */
export function guide(messages) {
  const asked = messages.map(m => (m.role === 'user' ? String(m.content) : ''))
  if (asked.some(text => text.startsWith(BEST))) return round(messages)
  if (asked.some(text => text.startsWith(FASTER))) {
    const name = /Your name here is (Coder(?: \d)?)\./.exec(String(messages[0].content))?.[1]
    const [text, said] = FASTER_BY[name] ?? FASTER_BY.Coder
    return [[read('search.py')], [write('search.py', text)]][stepsAfter(messages, 0)] ?? said
  }
  const at = asked.findLastIndex(text => Object.keys(SAID).some(key => text.startsWith(key)))
  if (at < 0) return null
  const [steps, said] = SAID[Object.keys(SAID).find(key => asked[at].startsWith(key))]
  const step = steps[stepsAfter(messages, at)]
  return (typeof step === 'function' ? step(String(messages.at(-1).content)) : step) ?? said
}

const stepsAfter = (messages, at) => messages.slice(at).filter(m => m.tool_calls?.length).length

/** A Coder held at its work until it is stopped. */
export const guideHolds = messages => messages.some(m => m.role === 'user' && String(m.content).startsWith(TIDY))
