# MCP servers and trust

An MCP server is a program that gives agents more tools: a browser, GitHub, a database. This page shows how to add one
and how to keep it in check.

!!! warning "A server runs with your rights on this machine"
    It can read and write files anywhere you can, and reach the network. **KOLONİ does not stand between a server and your
    machine.** It only decides which calls an agent may make. Add a server only if you trust who wrote it.

## In short

1. **Tools** › **Servers** › **Add**, and fill in the server.
2. Look before you run it: **What does it do?**
3. **Read its tools**.
4. Tick the **Roles that may use it**, as few as you need.
5. Leave it **watching** for a while. Press **Trust this server** only when you are sure.

A worked example: [Adding an MCP server safely](../examples/mcp-safely.md).

## Adding a server

| Choice | What it is |
|---|---|
| **A server, ready-made** | From KOLONİ's list: Filesystem, GitHub, Browser (Playwright), Fetch, REA, Context7, Chrome DevTools, Git. It only fills in the form |
| **A server, from its page** | Paste the setup text of the server's page: an `mcpServers` block, a single server, VS Code's `servers` or a `claude mcp add` line. KOLONİ shows what it read |
| **A server, by hand** | A **Name** (it cannot be changed later), the **Command** with one argument a line, and its variables |

A server reached by a web address is not accepted. A project's own `.mcp.json` is not read.

!!! warning "Put a secret in a variable, not in the command"
    Other programs on this machine can see the command's arguments. Variables are kept in plain text in KOLONİ's local
    database and are not shown again.

??? note "Which variables a server gets"
    Its own, and from your computer only what programs need to run (`PATH`, the home and temp folders and the like). It gets none of
    the sign-in variables of KOLONİ or a CLI. If it needs more, add it as a variable: `HTTPS_PROXY`,
    `NODE_EXTRA_CA_CERTS`, `NODE_OPTIONS`, `npm_config_*` or `UV_*`, `DOCKER_HOST`, `DOCKER_CONTEXT`, `SSH_AUTH_SOCK`, and on Linux
    `DISPLAY`, `WAYLAND_DISPLAY` and `XDG_RUNTIME_DIR` for a browser with a window.

## Reading its tools

A new server offers nothing until you press **Read its tools** on its card. That starts the server.

- **What does it do?** looks into an `npx` or `uvx` package first. It downloads the package and reads it as text, without
  running it: what it may reach, which addresses it names, what runs when it is installed. Its dependencies are not read.
  "This is where to look, not a verdict."
- **First look for it in osv.dev's known-malware records** is on for a command that may download a package. A package listed there is not
  started. If osv.dev cannot be reached, the server starts anyway.

## Trust

| State | What happens to an agent's call |
|---|---|
| **watching** (a new server) | Full auto's judge looks at every call, whatever the tool's mark |
| **trusted** | The mark of each tool decides ([below](#when-a-tool-runs)) |
| **trust taken back** | As watching |

The judge is told that you have not trusted the server. It is not shown the server's own words about a tool. Its yes lets one call run and trusts nothing. In a [Full
access](../use/permissions.md#full-access) chat no judge looks, and every call runs
([more](../use/permissions.md#a-web-send-an-mcp-call-a-sites-page-a-skill)).

You trust the tools as they were read; before the first reading there is nothing to trust, and KOLONİ refuses it. KOLONİ takes the trust back when the command or a variable changes, or when a new reading
finds new or changed tools. **See the difference** then lists them by name, until you leave the page, and **Trust it
again** trusts them.

!!! warning "A package without a fixed version updates itself"
    Your trust then covers versions you have not seen. The page says so. Give the package a version in the command.

## When a tool runs

Open a server's card. Under **When an agent calls it** each tool has three marks:

| Mark | What it does |
|---|---|
| **Runs without asking** | On a trusted server, it always runs. On a watched one the judge still looks |
| **Ask** | The judge looks at each call. Nobody asks you |
| **Off** | No agent is given it |

New tools come in as **Ask**. A tool whose description or inputs changed goes back to **Ask**. **Set all to Ask** and **Set all to
Off** change all of them.

![A trusted server open: its tools, each with its three marks side by side](../images/tools-server-open.png)

## Giving a server to roles

Tick the roles under **Roles that may use it**. An agent gets a server only where the agent that opened it has it too.

Every tool's description is sent to the model at each step, so a server with many tools makes each step bigger. The page
says by about how much. Switch tools you do not need to **Off**.

??? note "CLIs run Native, and answers to messages"
    Claude Code, Codex, Copilot and agy run **Native** are offered the tools too. KOLONİ runs each call by the marks above, and the
    CLI gets neither the server's command nor its variables. Tried on 23 December 2026 with Claude Code, Codex and Copilot,
    not with agy. An agy older than 1.4.9 gets none.

    An agent that works only to answer another agent's message is offered no server's tools.

## The server's card

![The Servers tab: one server whose trust a reading took back, one watched, one trusted, each a card with its cell](../images/tools-servers.png)

| Cell | The server |
|---|---|
| Green | Trusted, and at least one tool runs without asking |
| Honey rim | Watched, or trusted with every tool on **Ask** |
| Empty | Off, not read yet, or no tool on |
| Red-orange | A reading on this page took its trust back |

The switch on the card gives the server to no agent. **Delete server** removes it from every role.
