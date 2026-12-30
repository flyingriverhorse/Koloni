# Set up a local model

Use this page to run agents on a model on your own machine. It costs no money and sends nothing out. KOLONİ talks to the
model server through the OpenAI API, and the server must support tool calls.

## llama.cpp

KOLONİ is built and tested with llama.cpp's `llama-server`. Start it with `--jinja`, so that tool calls work. Its usual
address is `http://127.0.0.1:8080/v1`.

At its first start KOLONİ makes a provider called "Local" at that address, or at `KOLONI_MODEL_BASE_URL`. You only have to
start the server.

### Starting the server from KOLONİ

1. Open the provider's **Settings** and its **Server** tab. It is there for a server on this machine.
2. Set **Program** to the full path of `llama-server`. The one on your PATH is filled in where there is one.
3. Choose the **Model**. The list holds the `.gguf` files in the `models` folder next to that program.
4. If you need them, set the values under **More settings (optional)**: **Context (-c)**, **GPU layers (-ngl)**, **Default
   thinking**, **Temperature**, **Top-p**, **Top-k**, **Min-p**, and **Advanced: every other argument, as given** (at first `--port 8080 --jinja`).
5. Press **Start**.

The tab shows whether the server runs, the GPU's memory and load (from `nvidia-smi`), and **Server output**, what the
server prints.

"It starts only when you press Start, and stops when KOLONİ closes. No agent can start it; Start runs exactly what is
shown here." KOLONİ keeps the values when you press **Start** or **Restart**, in `local-server.json` under `runtime/`.
Until then `KOLONI_LOCAL_SERVER` can name the program ([Environment variables](../reference/environment.md)).

## Other model servers

Add any server that speaks the OpenAI API and supports tool calls the same way: **Add a provider**, **Your own model
server**, and its address. Press **Test** to see whether the model can use tools. Such servers (Ollama, …) should work but
are not tested. The **Server** tab starts only `llama-server`.

## After adding

- Give the models a **Tier** and set **Agents** on their cells
  ([Tiers and Agents may use](tiers.md)).
- **At most this many agents at once** follows the server: KOLONİ reads its number of slots when the first agent starts.
- There is nothing to limit: a server on this machine spends no money and has no plan.
- If the model takes long to load, raise `KOLONI_MODEL_FIRST_TOKEN_SECONDS`
  ([Environment variables](../reference/environment.md)).
