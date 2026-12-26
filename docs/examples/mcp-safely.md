# Adding an MCP server safely

An MCP server is a program that runs with your rights on this computer. These steps add one and let you see what it does
before you trust it.

1. **Add it.** Tools → **Servers**: **Add** beside a ready one, or **Add your own** → **A server, from its page** (paste
   its setup text). Nothing is started yet. Put any token in a variable, not in the arguments: other programs on this
   computer can see the arguments.
2. **Look inside first.** Its panel shows the command it would start. For an `npx` or `uvx` server, use **What does it
   do?**. It reads the package without running it, and lists what it may reach: files, programs, the network. "This is
   where to look, not a verdict."
3. **Read its tools.** Press **Download and read** (or **Read its tools**). Keep **First look for it in osv.dev's
   known-malware records** ticked.
4. **Watch it for a while.** Until you trust it, Full auto's judge looks at every call of its tools first. Use it in a
   chat, and read on each call's row what KOLONİ saw and what the judge decided.
5. **Trust it** with **Trust this server**, once you are content. If the page warns that it updates itself, pin a version
   in its command; otherwise your trust covers future versions too.
6. **Choose which tools**, under **When an agent calls it**: **Ask** for one that changes things (Full auto's judge looks
   at each call), **Runs without asking** only for one that just reads, **Off** for one you do not need.
7. **Give it only to the roles that need it**, with **Choose which agents**. Every tool's description is sent at every
   model step.

!!! warning

    The judge is a second model's reading, not a wall, and in a [Full access](../use/permissions.md#full-access) chat no
    call is judged. Switch off a tool that must never run.

KOLONİ takes trust back by itself when the command or its variables change, or a new reading finds new or changed tools.

See [MCP servers and trust](../tools/mcp.md).
