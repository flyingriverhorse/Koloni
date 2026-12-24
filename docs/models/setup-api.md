# Set up an API provider

Use this page if you have an API key and pay per token: for Anthropic, or for any service that speaks the OpenAI API.

## Anthropic API

1. Open **Models** and press **Add a provider**. Give it a **Name** and pick the **Kind** **Anthropic API**.
2. Paste your **API key**.
3. Leave **Address** empty, for `https://api.anthropic.com`.
4. Give a **Default model**, for example `claude-sonnet-5-5`. This kind needs one.
5. Fill in **Workspace ID** only if your key is not scoped to a workspace. Copy it from the Anthropic console.
6. Press **Add provider**. Open it and press **Test**: it reads the model's details and spends nothing.

## A service that speaks the OpenAI API

1. Open **Models** and press **Add a provider**. Give it a **Name** and pick the **Kind** **OpenAI-compatible server**.
2. Give the service's **Address**, starting with `http://` or `https://`. The field suggests the services KOLONİ knows,
   and completes the address of one it knows.
3. Paste the service's **API key**.
4. Give a **Default model**. If you leave it empty, KOLONİ uses the first model the server lists.
5. Press **Add provider**. Open it and press **Test**. It sends one small request, which costs a few tokens on a paid
   service. It then says "Reachable" and the model.

If Test says "this model does not take tools", you can chat with the model, but agents cannot use KOLONİ's tools with it.

!!! note "Where the key is kept"

    "Keys are kept in plain text in KOLONİ's local database on this machine." Once saved, a key is never shown again.

## After adding

1. On the **Models** tab, give the models a **Tier** and turn on **Agents may use** for those that agents may pick. It is
   off at first for an API key, because it may cost money per token ([Tiers and Agents may use](tiers.md)). Once the
   provider has a list of models, an agent runs only on a row of it with **Agents may use** on.
2. On the **Limits** tab, set how many dollars it may spend a day or a month, or mark the key as a plan
   ([Limits](limits.md)).
3. Check the prices: they come from the catalogue unless you set your own ([Usage and budgets](../money/usage.md#prices)).

**At most this many agents at once** is 8 for a service.
