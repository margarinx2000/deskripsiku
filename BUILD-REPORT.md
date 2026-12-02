# BUILD REPORT — DeskripsiKu (Anna App #1)

Built 26 Nov 2026 for developer account **@margarin**. Local build only —
nothing was submitted or published. Toolchain: Node v24.22.1, uv 0.13.10,
`@anna-ai/cli` 0.1.68 (installed under `~/workspace/tools/anna-cli`),
Python 3.12.3.

## What was built

An Anna App that writes ready-to-paste **Bahasa Indonesia product
descriptions** for Indonesian online sellers.

| Piece | File(s) | Notes |
|---|---|---|
| App manifest | `manifest.json` | Schema 4 (see summary below) |
| Store listing copy | `app.json` | Mirrors the Console Listing tab fields |
| UI bundle | `bundle/index.html`, `bundle/app.js` | Static SPA: form → results with copy buttons |
| Required Executa | `executas/deskripsiku/deskripsiku_plugin.py` + `pyproject.toml` | Python stdio JSON-RPC 2.0 plugin, tools `ping` + `generate_descriptions` |
| Logo | `logo.png` (256×256 PNG, 46 KB) | Generated artwork: amber fountain-pen nib + sparkle swoosh over an indigo price tag (source WebP kept in project root) |
| Privacy policy | `PRIVACY-POLICY.md`, `privacy-policy.html` | HTML version ready to host at the listing's `privacy_url` |
| Test fixtures | `tests/sampling-fixture.jsonl`, `tests/llm-fixture.jsonl` | Offline mocks used in the smoke tests below |

## Manifest summary (`manifest.json`)

- `schema`: 4
- `required_executas`: `[{ "tool_id": "tool-dev-deskripsiku" }]` — the
  bundled local Executa (synthetic dev id; the platform mints the real
  `tool_id` when the Executa is published — see submission steps).
- `system_prompt_addendum` (780 chars): makes `#deskripsiku` chat mentions
  behave as the same copywriter — collect product name / category /
  features / price / marketplace / tone, call `generate_descriptions`,
  present the copy verbatim, speak Bahasa Indonesia, never invent specs.
- `tags`: productivity, e-commerce, copywriting, indonesia, marketplace.
- `ui`: static-spa bundle, one view `main` titled **DeskripsiKu**,
  default 760×700, min 360×480. No `host_api` declarations (none needed:
  the app uses only `tools.invoke`, own-scope `storage`, `window`).
- `dev` block kept from the scaffold (stripped automatically at publish).
- No local absolute paths anywhere in the manifest. ✔

## How generation works

1. The UI collects product name, category, features (one per line),
   optional price, marketplace (Tokopedia / Shopee / TikTok Shop /
   WhatsApp) and tone (formal / santai / persuasif), then calls
   `anna.tools.invoke({ tool_id, method: "generate_descriptions", args })`.
2. The Executa first tries **Anna's own LLM via the sampling reverse-RPC**
   (`sampling/createMessage`, protocol v2 `initialize` handshake,
   `capabilities.sampling` advertised): an Indonesian copywriter system
   prompt + the product brief, `responseFormat` = strict JSON Schema
   (`variants[3]`, `selling_points[]`, `hashtags[]`) with
   `onUnsupported: "json_object"`, maxTokens 2048. Output is parsed and
   validated in the plugin; the result is tagged `source: "ai"` with the
   model name.
3. **Fallback:** if sampling is not negotiated, errors (e.g. no PAT in
   local dev), or returns unparseable output, the plugin generates the
   same structure with a built-in deterministic Indonesian template
   engine (per-tone openers/CTAs × per-marketplace closings, feature-
   derived selling points and hashtags), tagged `source: "template"`.
   The UI shows an honest badge: `AI · <model>` or `Mode template`.
   This guarantees a genuine, useful Qualified App Run in every
   environment, with real AI copy whenever the platform LLM is present.
4. The UI renders the three variants (Singkat / Sedang / Panjang),
   selling points and hashtags, each with a **Salin** (copy) button, and
   persists the last inputs + result to Anna storage
   (`deskripsiku:last`) so the window reopens where the seller left it.

No external API key, paid service, or network call outside Anna is used
anywhere.

## Listing copy (final text, in `app.json`)

- **Name:** DeskripsiKu
- **Slug:** deskripsiku
- **Category:** productivity
- **Tagline (95 chars):** "Product descriptions in Bahasa Indonesia for
  Tokopedia, Shopee, TikTok Shop & WhatsApp sellers."
- **Long description:** the English text in `app.json` (Indonesian-seller
  focus, how it works, who it is for, no-data-collection note).
- **Privacy URL:** https://margarinx2000.github.io/deskripsiku/privacy-policy.html
  — placeholder on an account we control; `privacy-policy.html` in this
  project is the page to publish there (see step 1 below).
- **Homepage URL:** https://github.com/margarinx2000/deskripsiku
  (placeholder — create the repo or replace before submitting).
- **Logo:** `logo.png` (upload via Console; the platform re-encodes to
  256×256 WebP).

## Validation results

- `anna-app validate` → **✓ passed**
- `anna-app validate --strict` → **✓ passed** (bundle uses only
  `anna.tools.invoke`, `anna.storage.set/get`, `anna.window.set_title` —
  all implemented Host API methods)

## Smoke tests actually run (26 Nov 2026)

Executa level (`anna-app executa dev`, real plugin process via `uv run`):

1. `--describe` → full manifest with both tools and parameter schemas. ✔
2. `--invoke generate_descriptions` (coffee example, default mode —
   sampling bridge has no PAT locally) → `success: true`,
   `source: "template"` — fallback engaged exactly as designed. ✔
3. Same invoke with `--mock-sampling tests/sampling-fixture.jsonl` →
   `success: true`, `source: "ai"`, `model: "mock-model"`, canned AI
   JSON parsed into 3 variants + points + hashtags. ✔
4. Same with `--sampling-unsupported-format` (simulated model without
   json_schema support) → downgrade branch worked, `source: "ai"`. ✔
5. Same with `--no-sampling` → `source: "template"`. ✔
6. `--invoke generate_descriptions --args '{}'` →
   `{"success": false, "error": "product_name is required"}`. ✔
7. WhatsApp + santai template run → natural casual copy + WhatsApp CTA. ✔
8. `--invoke ping` → `{"success": true, "data": {"pong": true}}`. ✔

App level:

9. `anna-app dev` harness (offline mode `--mock-llm tests/llm-fixture.jsonl`;
   log in `dev-smoke.log`): bridge ready, Executa `tool-dev-deskripsiku`
   registered, dashboard on http://localhost:5180/ returned 200. First
   attempt failed on the one-time `uvx` runtime download (8 s bridge
   timeout) and the harness requires a PAT unless `--no-llm`/`--mock-llm`
   is given — both are environment facts, not app defects.
10. **Full UI drive in headless Chromium (Playwright)** against the live
    harness: the bundle auto-opened in the dashboard iframe, connected
    (`window.hello` → view "DeskripsiKu" 760×700, `window.set_title`
    fired), the form was filled (Kopi Gayo Arabika 200g / Rp85.000 /
    3 features / Tokopedia / persuasif), **Buat Deskripsi** clicked →
    results rendered: 3 variants, selling points, hashtags, status
    "Selesai — klik Salin untuk memakai teksnya.", badge "Mode template"
    (correct for the offline harness). ✔
11. `mountBundle` ACL test (`@anna-ai/cli/test`): manifest ACL allows
    exactly `tool-dev-deskripsiku`; `tools.invoke` + `storage.set`
    recorded `ok`; an undeclared tool invoke was **DENIED**. ✔
12. `bundle/app.js` syntax-checked with Node (SDK import stubbed). ✔

Not tested (needs the real platform): a live AI generation against
Anna's production LLM (requires `anna-app login` PAT + the app
registered on a nexus) — the sampling wire path itself is proven by
tests 3–4 against the platform's own mock bridge.

## Discrepancies vs. the brief's platform facts

- The brief said the scaffold may emit manifest schema 2; this CLI
  (0.1.68) emits **schema 4** directly — kept as emitted.
- The brief said listing copy lives in `app.json`; per the official
  Listing doc, listing fields are stored on the Console's Listing tab,
  not in the manifest. `app.json` here mirrors the scaffold's local copy
  of those fields (name / tagline / description / category) plus slug,
  privacy_url and homepage_url for the submission steps below.
- Local `anna-app dev` refuses to start without a developer PAT unless
  `--no-llm` or `--mock-llm` is passed (the brief's dashboard flow works
  fully offline with `--mock-llm`).

## Remaining steps to submit for review (NOT done here)

1. **Host the privacy page:** publish `privacy-policy.html` to GitHub
   Pages at `margarinx2000.github.io/deskripsiku/privacy-policy.html`
   (create the `deskripsiku` repo, enable Pages) — or host it elsewhere
   and update `privacy_url` accordingly.
2. **Log in the CLI:** `anna-app login --host <nexus-url>` (device flow,
   saves a PAT) — needed for the publish commands and for a real-LLM
   end-to-end check in `anna-app dev`.
3. **Publish the Executa** so it gets a real catalogue `tool_id`:
   `anna-app executa publish` from `executas/deskripsiku/` (creates
   `.anna/executa.json`). Then replace `tool-dev-deskripsiku` in
   `manifest.json` (`required_executas`) and in `bundle/app.js`
   (`TOOL_ID`) with the minted `tool_id`, and re-run
   `anna-app validate --strict`.
4. **Create the app in the Developer Console** (https://anna.partners →
   developer → Apps → New): slug `deskripsiku`, then fill the **Listing
   tab** from `app.json` (name, category productivity, tagline,
   description, privacy_url, homepage_url) and **upload `logo.png`**
   (Upload logo button). Add 1–6 screenshots of the app window
   (the harness at 760×700 is an easy source).
5. **Create version 1.0.0** with the final `manifest.json` + bundle
   (Console upload flow or `anna-app publish` / `apps push` from this
   directory — it strips the `dev` block automatically; confirm the
   uploaded manifest contains no `/home/` or `/Users/` paths).
6. **Submit for review** from the Console. Review takes **3–5 business
   days**. The app has a Required Executa and a working UI, satisfying
   the submission requirements.
7. After approval: announce to Indonesian seller communities (the
   December MAU push) — a Qualified App Run = a signed-in user
   completing one generation, which the fallback guarantees even before
   any LLM quota is involved.
