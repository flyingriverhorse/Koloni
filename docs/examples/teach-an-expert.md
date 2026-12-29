# Teaching an expert

An expert is a role that knows one topic from its sources, and can be asked about it.

1. **Make the expert.** Agents → **New role** → **An expert**. Fill in **Knows** with the topic, and its sources, one a
   line: a docs site's address, files or a folder in the project. Press **Create expert**.
2. **Let it learn.** On the Memory page, tab **Sources**, press the topic's cell, then **Learn**. **Settings** has the model
   that writes the guide.
3. **Check what it learned.** **The guide** opens by its headings, **Pages** has every page it read, and **Ask it something**
   answers as an agent would.
4. **Give it more** if needed: raise **Pages at most** in **Settings** and press **Learn more**. Learning again reads only
   what changed.
5. **Use it.** The Orchestrator opens the expert when a job needs the topic. To give the knowledge to another role, open
   that role's **Knowledge** tab and switch it on as **Map**.

Made with **Agents may search the web when it has no answer** on, the expert may search when its guide has none. Its answer
then ends with what it found to add; whoever asked it decides, or asks you.

See [Knowledge and experts](../knowledge.md).
