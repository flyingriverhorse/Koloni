# MCP servers and trust

An MCP server is a program that gives agents more tools: the docs of a library, your database, a phone. This page shows how to add one
and how to keep it in check.

!!! warning "A server runs with your rights on this machine"
    It can read and write files anywhere you can, and reach the network. **KOLONİ does not stand between a server and your
    machine.** It only decides which calls an agent may make. Add a server only if you trust who wrote it.

## In short

1. **Tools** › **Servers**: press **Add** beside what your agents should be able to do.
2. Its panel shows what would be started, and asks. Look before you run it: **What does it do?**
3. **Download and read** starts it once and reads its tools.
4. **Choose which agents** may use it, as few as you need.
5. Leave it watched for a while. Press **Trust this server** only when you are sure.

A worked example: [Adding an MCP server safely](../examples/mcp-safely.md).

## Adding a server

**What else should your agents be able to do?** lists the servers KOLONİ knows how to start. **Add** puts one in the
meadow and starts nothing. One that needs a key asks for it first and says where to get it.

| Server | What it does | It needs |
|---|---|---|
| **Context7** | Looks up the current docs of a library | – |
| **DBHub** | Asks your database: Postgres, MySQL or SQLite | The database's address. It can change and delete data: give it a user that can only read |
| **Supabase** | Looks into your Supabase project, reading only | A Supabase access token |
| **Figma (Framelink)** | Turns a Figma design into code | A Figma key. Free Figma plans allow only a few file reads a month |
| **Sentry** | Shows the errors your live app throws | A Sentry User Auth Token. It has 86 tools: turn off the ones you do not need |
| **Mobile MCP** | Tries your app on a phone; it also installs and removes apps on it | Android tools, or a Mac with Xcode |
| **shadcn/ui** | Finds ready-made screen parts | – |
| **REA** | Looks inside a finished program | Node 22.23.4+, 24.22.1+ or 26.12.1+. A large download, and almost 300 tools: turn off the ones you do not need |

Each has a fixed version. Figma's and Mobile MCP's usage reports are switched off. The search at the top finds one by
what it does. A server that asks for an address or a key can be added again, for a second database or account.

For any other server, **Add your own**:

| Choice | What it is |
|---|---|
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

A new server offers nothing until its tools are read. That starts the server. If its command may download a program, KOLONİ
shows the command and asks first; for a ready one it also shows its licence and source.

Reading an `npx`, `uvx` or Docker server has 5 minutes each time, and the page says that it may be downloading. Any other
start has one minute. A server is read once at a time: pressed again meanwhile, the page says that it is being read already.
KOLONİ offers at most the first 200 tools of a server; the page says so where a server may have more.

- **What does it do?** looks into an `npx` or `uvx` package first. It downloads the package and reads it as text, without
  running it: what it may reach, which addresses it names, what runs when it is installed. Its dependencies are not read.
  "This is where to look, not a verdict."
- **First look for it in osv.dev's known-malware records** is on for a command that may download a package. A package listed there is not
  started. If osv.dev cannot be reached, the server starts anyway.

## Trust

| State | What happens to an agent's call |
|---|---|
| **watched** (a new server) | Full auto's judge looks at every call, whatever the tool's mark |
| **trusted** | The mark of each tool decides ([below](#when-a-tool-runs)) |
| **Changed: look again** (trust taken back) | As watched |

The judge is told that you have not trusted the server. It is not shown the server's own words about a tool. Its yes lets one call run and trusts nothing. In a [Full
access](../use/permissions.md#full-access) chat no judge looks, and every call runs
([more](../use/permissions.md#a-web-send-an-mcp-call-a-sites-page-a-skill)).

You trust the tools as they were read; before the first reading there is nothing to trust, and KOLONİ refuses it. KOLONİ takes the trust back when the command or a variable changes, or when a new reading
finds new or changed tools. **See the difference** then lists them by name, until you leave the page, and **Trust it
again** trusts them.

!!! warning "A package without a fixed version updates itself"
    Your trust then covers versions you have not seen. The page says so. Give the package a version in the command.

## When a tool runs

Press a flower, then **Choose which tools**. Under **When an agent calls it** each tool has three marks:

| Mark | What it does |
|---|---|
| **Runs without asking** | On a trusted server, it always runs. On a watched one the judge still looks |
| **Ask** | The judge looks at each call. Nobody asks you |
| **Off** | No agent is given it |

New tools come in as **Ask**. A tool whose description or inputs changed goes back to **Ask**. **Set all to Ask** and **Set all to
Off** change all of them.

![A trusted server open: its tools, each with its three marks side by side](../images/tools-server-open.png)

## Giving a server to roles

Press **Choose which agents** and tick the roles. A server you add is given to none. An agent gets a server only where the agent that opened it has it too.

Every tool's description is sent to the model at each step, so a server with many tools makes each step bigger. The page
says by about how much. Switch tools you do not need to **Off**.

??? note "CLIs run Native, and answers to messages"
    Claude Code, Codex, Copilot and agy run **Native** are offered the tools too. KOLONİ runs each call by the marks above, and the
    CLI gets neither the server's command nor its variables. Tried on 23 December 2026 with Claude Code, Codex and Copilot,
    not with agy. An agy older than 1.4.9 gets none.

    An agent that works only to answer another agent's message is offered no server's tools.

## The meadow { #the-meadow }

Each server you added is a flower, with its state in words under it. Press one to open its panel.

![The Servers tab: five servers as flowers - one changed since it was trusted, with its panel open, two on, one turned off, one not started yet](../images/tools-servers.png)

| Flower | Its words | The server |
|---|---|---|
| Open | **3 tools**, or **3 tools, watched** | On. Watched: you have not trusted it yet |
| Open, with a bee | **Coder is using it**, watched or not | An agent has a call of it open right now |
| Open | **No agent has it yet**, watched or not | Choose which agents may use it |
| Closed bud | **Not started yet**, **Read its tools again** | Not read yet, or its command changed since |
| Hollow, grey | **Turned off**, **No tool is on** (watched or not) | Given to no agent |
| Hollow, orange, hanging | **Could not be read** | Its panel says why |
| Every other petal hollow | **Changed: look again** | A reading on this page took its trust back |

The panel says what the server is for, who last called it and how its tools run. **Turn off** gives it to no agent and
keeps all you chose. **Its setup** has its command, its variables and **What does it do?**

**Remove** asks first. It takes the server from every role and deletes what you typed for its variables. It cannot be
undone.

A server you added in an earlier version stays as it is, also one KOLONİ no longer offers.
