# A web app with a team

A small web app, built by the ready **Web app** team, from the first message to its work in your folder.

1. **Open a folder** for the app (the folder button → **Open a folder…**). An empty folder is fine:
   KOLONİ makes it a git repository as you open it, so the team can work on a branch.
2. **Pick the team.** On the canvas, **Teams for this chat** → **Manual**, then the **Web app** team
   with its default recipe, **Feature**. Or leave **Orchestrator decides** and let it pick.
3. **The level** is Full auto (the one level since 0.2.1). The team works on its lead's git
   branch, so your folder does not change until the work is merged.
4. **Write the message**, for example: "A one-page to-do list app in plain HTML and JavaScript, with a
   test." With **Plan first** on, you approve a plan first.
5. **Watch the canvas.** It draws the team as a frame with its steps and agents, their tools, commands
   and files. Answer the cards as they come; **Work** on the rail counts what waits. After **Write the
   spec** - marked **Ask the Orchestrator** - the team's lead asks the Orchestrator whether the spec is
   approved: it answers from your words, or asks you with its own question.
6. **Preview it.** An agent can start a dev server and show the page; running servers are listed under **Previews** in the Workspace.
7. **Take it in.** When the recipe ends, the lead reports and the team's work waits on one card, the
   lead's: **Merge koloni/… into main?**. The Orchestrator reads the lead's report and takes the work
   in, or leaves it waiting where you said you want to look first: say "take it in", or press **Merge**
   on the card yourself. To have
   something changed first, say so in the chat: the Orchestrator sends the lead back to it, on the same
   branch.
8. **Take it back if needed.** Say "take that back": the Orchestrator reverts the merge's commit with git
   ([Taking work back](../use/chat-and-canvas.md#taking-work-back)).

See [Teams](../agents/teams.md), [How a recipe runs and ends](../agents/recipes.md#how-a-recipe-runs-and-ends)
and [Ready and approval cards](../use/ready.md).
