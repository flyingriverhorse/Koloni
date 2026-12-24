# Teaching an expert

An expert is a role that knows one topic from its sources, and can be asked about it.

1. **Make the expert.** Agents → **New role** → **An expert**. Fill in **Knows** with the topic, and its sources, one a
   line: a docs site's address, files or a folder in the project. Press **Create expert**.
2. **Let it learn.** On the Memory page, in the part with the sources, the topic's card shows beside **Learn** what
   learning may cost. Set **At most this much a learning (USD)** and **Learn with** (the model that writes the guide) if
   you like, then press **Learn**.
3. **Check what it learned.** Open the card: **Guide** shows the guide, **Pages** what was read and skipped. Press **Try
   it** and ask what an agent would.
4. **Give it more** if needed: add sources on the **Settings** tab and press **Learn more**. Learning again reads only what
   changed.
5. **Use it.** The Orchestrator opens the expert when a job needs the topic. To give the knowledge to another role, open
   that role's **Knowledge** tab and switch it on as **Map**.

With **Agents may search the web when it has no answer** on, the expert may search when its guide has none. Its answer
then ends with what it found to add; whoever asked it decides, or asks you.

See [Knowledge and experts](../knowledge.md).
