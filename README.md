# DeskripsiKu

**AI product-description writer for Indonesian online sellers** — an Anna App
by Margarin (@margarin).

Enter a product name, category, key features/materials and an optional price,
pick a target channel (Tokopedia, Shopee, TikTok Shop, WhatsApp) and a tone
(formal / santai / persuasif), and DeskripsiKu returns three ready-to-paste
description variants (Singkat, Sedang, Panjang), selling-point bullets, and
suggested hashtags — each with a copy button.

## How it works

- `bundle/` — the static SPA (form + results). It calls
  `anna.tools.invoke(tool-dev-deskripsiku, "generate_descriptions", …)` and
  keeps the last inputs/result in Anna storage (`deskripsiku:last`).
- `executas/deskripsiku/` — the bundled Python Executa. On invoke it asks
  Anna's own LLM for the copy via the sampling reverse-RPC
  (`sampling/createMessage`, protocol v2, structured JSON output) — no API
  key, no external service. If sampling is unavailable it falls back to a
  built-in Indonesian template generator, so the tool always answers.
- `manifest.json` — schema 4; declares the required Executa and a
  `system_prompt_addendum` so `#deskripsiku` chat mentions behave the same
  way (collect product details → call the tool → present copy verbatim).

## Develop

```bash
anna-app validate            # schema + linter checks
anna-app validate --strict   # + Host API ACL grep over the bundle
anna-app dev                 # local harness → http://localhost:5180/
                             # (offline: anna-app dev --mock-llm tests/llm-fixture.jsonl)

cd executas/deskripsiku
anna-app executa dev --invoke generate_descriptions --args '{"product_name":"Kopi Gayo Arabika 200g"}'
anna-app executa dev --invoke generate_descriptions --args '{...}' \
    --mock-sampling ../../tests/sampling-fixture.jsonl   # exercise the AI path offline
```

## Files of note

- `app.json` — store listing copy (mirrors the Console Listing tab).
- `logo.png` — 256×256 app logo (source WebP kept alongside).
- `PRIVACY-POLICY.md` / `privacy-policy.html` — privacy policy; the HTML file
  is the page to publish at the `privacy_url` in `app.json`.
- `BUILD-REPORT.md` — build record, test evidence, submission checklist.
