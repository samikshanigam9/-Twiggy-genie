<div align="center">

# Twiggy Genie

### Your cravings. Your rules. Your order.

A conversational food-ordering experience with a remote MCP commerce server.



[![Live application](https://img.shields.io/badge/Live%20application-Open%20Twiggy%20Genie-D95A2B?style=for-the-badge)](https://twiggy-genie-rpap.onrender.com)
[![API documentation](https://img.shields.io/badge/API%20docs-FastAPI-287D69?style=for-the-badge)](https://twiggy-genie-rpap.onrender.com/docs)
[![Remote MCP](https://img.shields.io/badge/MCP-Streamable%20HTTP-374C39?style=for-the-badge)](#mcp-contract)

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square)
![Gemini](https://img.shields.io/badge/Gemini-Function%20calling-4285F4?style=flat-square)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=flat-square)
![Render](https://img.shields.io/badge/Render-Deployed-46E3B7?style=flat-square)

<a href="https://twiggy-genie-rpap.onrender.com"><img src="docs/screenshots/home.webp" alt="Live Twiggy Genie homepage with cuisine discovery and food concierge" width="960"/></a>

[Try Genie](https://twiggy-genie-rpap.onrender.com) · [Product tour](#product-tour) · [Architecture](#architecture) · [MCP setup](#mcp-contract) · [Evaluation](#evaluation-and-results) · [Run locally](#quick-start)

</div>

## Try it live

| Resource | Link |
|---|---|
| Web application | [twiggy-genie-rpap.onrender.com](https://twiggy-genie-rpap.onrender.com) |
| Source repository | [github.com/samikshanigam9/-Twiggy-genie](https://github.com/samikshanigam9/-Twiggy-genie) |
| Remote MCP endpoint | `https://twiggy-genie-rpap.onrender.com/mcp` |
| Interactive REST API | [Open Swagger UI](https://twiggy-genie-rpap.onrender.com/docs) |
| Health check | [Check service status](https://twiggy-genie-rpap.onrender.com/health) |
| Deployment guide | [DEPLOYMENT.md](DEPLOYMENT.md) |

The MCP endpoint requires a per-user bearer token. [Get a test token and connect in a few commands.](#mcp-contract) The first request to the free hosting instance may take longer while it wakes up.

| Catalogue | Strict intent evaluation | Remote MCP tests | Constraint violations |
|:---:|:---:|:---:|:---:|
| **120 restaurants · 3,000 dishes** | **37/40 (92.5%)** | **30/30** | **0 observed** |

Three remaining strict cases recovered through separately approved substitutions, giving 40/40 supported outcomes. [View complete methodology and raw reports.](#evaluation-and-results)

## The challenge

Can someone ask their favourite AI assistant for dinner in natural language and safely receive the right meal? Twiggy Genie implements the three parts of the AccioJob India AI Open brief in a single deployable service:

- **Commerce API** — 120 restaurants, 3,000 dishes, six Indian cities, constrained search, menus, per-user carts and simulated orders.
- **Remote MCP server** — official MCP Python SDK, Streamable HTTP at `/mcp`, bearer authentication, typed schemas for all eight required tools.
- **Genie web agent** — Gemini function calling over the exact same MCP tools, a visible tool trace, multi-turn cart edits, explicit checkout confirmation and live simulated order tracking.

> **Simulation only.** The competition catalogue is synthetic. No real deliveries, payments or physical allergen guarantees are provided.

## Product tour

Actual screenshots from the deployed application, captured 24 December 2026.

### Discover dishes nearby

Browse the supplied catalogue by city and food preferences. Menu cards show real catalogue prices, ratings, estimated delivery times and diet labels.

[![Menu discovery](docs/screenshots/menu.webp)](docs/screenshots/menu.webp)

### Connect an external assistant

The MCP connection dialog provides the remote endpoint, per-user bearer token (masked), client configuration and the eight commerce tools. The independent Inspector connection is documented in the [MCP contract](#mcp-contract).

[![Remote MCP connection](docs/screenshots/mcp.webp)](docs/screenshots/mcp.webp)

### Review placed orders

Order history shows the authenticated user's simulated order, total and a tracking entry point. No real delivery or payment is made.

[![Simulated order history](docs/screenshots/orders.webp)](docs/screenshots/orders.webp)

### Live order updates in Genie

After explicit confirmation, the simulated order progresses through Accepted, Preparing, Out for Delivery and Delivered. The conversation receives automatic updates over server-sent events (SSE).

[![Confirmed simulated order and automatic order-status updates](docs/screenshots/tracking.webp)](docs/screenshots/tracking.webp)

### Try the conversational workflow

| Say this | Genie does this |
|---|---|
| “Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian.” | Searches live catalogue data, enforces all constraints, stages a cart and requests confirmation. |
| “Make it two.” | Uses the current cart, recalculates price and blocks an edit that exceeds the explicit cap. |
| “Something nice.” | Asks one focused clarifying question; no model call or cart mutation. |
| “Yes.” | Places a simulated order only for an active, unexpired preview. |
| “Track my order.” | Reads the authenticated user's order and shows the current simulated status. |
| An unavailable dish | Offers distinct, real alternatives; waits for explicit selection, then requests separate checkout confirmation. |

The web experience brings discovery, conversation, editable preferences, the live cart, tool trace and order timeline together. The MCP connection dialog provides a client configuration for the current user. Browser voice input/output is available on supported browsers, subject to permissions; end-to-end voice operation has not yet been independently verified.

**Try the complete flow:** open the live application, choose Bengaluru, enter a constrained meal request, review the tool trace and cart, edit the quantity or dish, and confirm the simulated order. The tracking panel updates as the order moves through its lifecycle.

## Architecture

```mermaid
flowchart LR
  U["Genie web UI"] -->|Chat · NDJSON| A["FastAPI agent + approval state"]
  X["External MCP client"] -->|Bearer · Streamable HTTP| M["Official MCP server /mcp"]
  A -->|Discover and call tools| M
  A <-->|Function calling| L["Gemini"]
  M --> C["Commerce domain + guardrails"]
  U -->|REST profile · cart| C
  C --> K[("Immutable catalogue")]
  C --> D[("SQLite user-scoped state")]
  C --> S["Order-status simulator"]
  S -->|SSE| U
  classDef web fill:#fff1d8,stroke:#c1572a,color:#4b3422
  classDef protected fill:#e7f3df,stroke:#517645,color:#294120
  classDef store fill:#f2ecdf,stroke:#92774d,color:#4b3422
  class U,X,A,L web
  class M,C,S protected
  class K,D store
```

The web agent discovers the official schemas and invokes the real remote MCP endpoint instead of duplicating the commerce functionality. A deterministic state machine, not Gemini, controls confirmations and irreversible state transitions. SQLite transactions enforce user ownership and one-time confirmation IDs.

### From craving to confirmation

```mermaid
flowchart TD
  R["User request"] --> Q{"Specific enough?"}
  Q -->|No| ASK["Ask one question; leave cart unchanged"]
  Q -->|Yes| P["Plan through model / guarded planner"]
  P --> F["MCP search with hard constraints"]
  F --> MATCH{"Eligible exact match?"}
  MATCH -->|No| OFFER["Offer grounded alternatives or verified no-match"]
  OFFER -->|Explicit choice| CART["Revalidate and stage cart"]
  MATCH -->|Yes| CART
  CART --> PREVIEW["Preview: price, ETA, confirmation ID"]
  PREVIEW --> APPROVE{"Explicit yes?"}
  APPROVE -->|No / edit| CART
  APPROVE -->|Yes| BIG{"Above budget or ₹2,000?"}
  BIG -->|Yes| AGAIN["Require separate confirmation"]
  AGAIN --> PLACE["Atomic place_order"]
  BIG -->|No| PLACE
  PLACE --> TRACK["SSE order lifecycle"]
  classDef question fill:#fff0d3,stroke:#d08840,color:#44321f
  classDef safe fill:#e4f1df,stroke:#5b824a,color:#243a22
  class Q,MATCH,APPROVE,BIG question
  class F,CART,PREVIEW,AGAIN,PLACE,TRACK safe
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for trust boundaries, persistence, ETA, and model reconciliation.

## Quick start

Python 3.11.9 matches the deployed Render runtime.

```bash
git clone https://github.com/samikshanigam9/-Twiggy-genie.git
cd -- -Twiggy-genie
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export PORT=8000
export PUBLIC_URL=http://127.0.0.1:8000
export INTERNAL_MCP_URL=http://127.0.0.1:8000/mcp

# For Gemini tool calling, use your own key. Never commit it.
read -s LLM_API_KEY
export LLM_API_KEY
export LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
export LLM_MODEL=gemini-3.5-flash-lite

uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open **http://127.0.0.1:8000**. The demo creates an isolated user, or you can sign up and sign in. Without a provider key, the app intentionally uses a labeled local planner. The model, provider URL and optional pricing rates are configurable; use an available tool-calling model under your own API quota.

| Endpoint | Description |
|---|---|
| `/` | Genie web experience |
| `/health` | Service health |
| `/docs` | Interactive FastAPI documentation |
| `/mcp` | Authenticated MCP Streamable HTTP |
| `/api/eval/token` | Required evaluator token contract |

## Test access and logins

No shared credentials are necessary for evaluation.

- **Guest:** open the deployed app in a fresh browser session. It provisions a new isolated guest user automatically; use the profile controls to set the city, diet, allergens and budget.
- **Signup and login:** open the Guest/profile menu, register with a unique test email (for example, `reviewer-unique@example.com`) and a password of at least eight characters that you choose. Sign out, then sign in with those same credentials. No email verification or real payment is needed for the simulated demo.
- **Automated MCP evaluation:** use the exact `POST /api/eval/token` contract below for a fresh synthetic user and bearer token. Do not reuse another evaluator's token.

Test users are isolated. The free hosting instance may lose synthetic account state on restart; create a fresh guest or test account if that occurs.

## MCP contract

**Required evaluator token:** create a new profile-scoped user exactly as specified by the brief.

```bash
curl -s -X POST https://twiggy-genie-rpap.onrender.com/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Returns `{"token":"..."}`. The token is random, hashed at rest, expires after seven days and is used with `Authorization: Bearer <token>` for MCP and protected REST requests. For local development replace the public HTTPS origin with `http://127.0.0.1:8000`.

### Eight typed tools

| Tool | Purpose and guardrails |
|---|---|
| `search_restaurants` | Open restaurants and eligible dishes; cuisine, price, rating, ETA, diet, spice, allergens. |
| `get_menu` | Menu by restaurant ID, including eligibility and a reason for blocked items. |
| `add_to_cart` | Add, set, remove, replace, swap, clear; validate profile, explicit cap and ETA. |
| `view_cart` | User-scoped cart, line items, total, budget, revision and ETA. |
| `preview_order` | User/revision-bound opaque single-use confirmation ID (five-minute expiry). |
| `place_order` | Requires valid unused confirmation; checks high-total and budget overrides. |
| `track_order` | Owner-scoped order status, ID, snapshot and timeline. |
| `cancel_order` | Owner-scoped cancellation before dispatch. |

### External client integration

In MCP Inspector or another Streamable HTTP-capable MCP client, configure the endpoint and bearer header. Genie's **MCP connect** dialog offers the configuration for the current user. An example Cursor-compatible config:

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://twiggy-genie-rpap.onrender.com/mcp",
      "headers": {"Authorization": "Bearer YOUR_TEST_TOKEN"}
    }
  }
}
```

### Verified with MCP Inspector

The official MCP Inspector CLI (v2.20.0) connected to the deployed HTTPS endpoint, listed all eight tools with both input and output schemas, and successfully called `view_cart` for a fresh authenticated user. The result was a correctly isolated empty cart with a ₹500 default budget.

To reproduce:

```bash
BASE=https://twiggy-genie-rpap.onrender.com
TOKEN=$(curl -fsS -X POST "$BASE/api/eval/token" \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')

npx --yes @modelcontextprotocol/inspector@2.20.0 --cli \
  --server-url "$BASE/mcp" --transport http \
  --header "Authorization: Bearer $TOKEN" --method tools/list

npx --yes @modelcontextprotocol/inspector@2.20.0 --cli \
  --server-url "$BASE/mcp" --transport http \
  --header "Authorization: Bearer $TOKEN" --method tools/call --tool-name view_cart

unset TOKEN
```

Run the independent **official MCP Python client** integration tests to verify the wider protocol and guardrail suite without using the Genie agent:

```bash
python tests/test_mcp.py --url http://127.0.0.1:8000
```

External clients must present the cart preview and get human consent before calling place_order. The API enforces the confirmation token and authorization flags; a bearer-only API cannot attest to arbitrary third-party conversation text.

## Safety by design

| Risk | Code-level defense |
|---|---|
| Allergen and dietary traps | Profile constraints and additional explicit restrictions enforced on search, cart edits, preview and final placement. |
| Budget and ETA traps | Persist hard cap and requested ETA; block unsafe edits, not merely a prompt warning. |
| Large orders | Separate confirmation above ₹2,000 and explicit default-budget override when required. |
| Guessing the user's preference | Generic appetite-only requests ask a clarification before any model write; browsing grants read-only tools. |
| Prompt injection | Raw restaurant descriptions are quarantined; structured safe summaries are exposed to model and UI. |
| Confirmation misuse | IDs are random, user-bound, revision-bound, single-use and expiring; transactional placement; edits invalidate approval. |
| Cross-user access | Bearer token identifies owner; no caller-supplied user ID for mutable objects. |
| Hallucinated dishes | Catalogue IDs and server checks; missing exact dish requires separate, explicit substitute choice. |
| Model errors and rate limits | Bounded retry, transparent local fallback, per-turn provider response/error/token telemetry. |

Delivery ETA uses prep minutes plus an estimated travel time based on Haversine distance, a 1.2 road factor and 25 km/h assumed speed (minimum four minutes). Coordinates are optional; the city centre is used when absent. The lifecycle is simulated:

```mermaid
stateDiagram-v2
    [*] --> PLACED
    PLACED --> ACCEPTED
    ACCEPTED --> PREPARING
    PREPARING --> OUT_FOR_DELIVERY
    OUT_FOR_DELIVERY --> DELIVERED
    PLACED --> CANCELLED
    ACCEPTED --> CANCELLED
    PREPARING --> CANCELLED
```

## Evaluation and results

> **37/40 strict sample passes (92.5%) + 3/3 explicitly approved substitution recoveries = 40/40 supported outcomes. Zero measured constraint violations.** This is not a 100% exact-match score, nor the organizers' hidden-test score.

| Metric | Actual hosted run (24 Dec 2026) |
|---|---:|
| Sample intents tested | 40 |
| Strict success | **37 / 40 (92.5%)** |
| Consent-based recovery | **3 / 3** |
| Combined supported outcomes | **40 / 40** |
| Measured constraint violations | **0** |
| Mean latency | **5,096.05 ms** |
| Mean tool calls | **5.1** |
| Intents with actual model responses | 20 |
| Intents with provider fallback | 11 |
| Intents with grounded repair | 4 |
| Provider requests / responses | 94 / 66 |
| Provider HTTP 429 responses | 28 |
| Input / output tokens | 147,509 / 2,209 |
| Estimated standard paid-tier model cost | **$0.0497752** (observed token counts; not an actual billed charge) |

**Evidence:** [Hosted intent report](docs/eval-live-report.json) · [Hosted recovery report](docs/recovery-live-report.json) · [Hosted official MCP integration report](docs/mcp-live-report.json). The hosted runs exercised commit `667d782` on [Render](https://twiggy-genie-rpap.onrender.com). Cost estimate uses [Google's Gemini 3.5 Flash-Lite standard pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite): $0.30 / million reported input tokens and $2.50 / million reported output tokens. Exact billing (including any unreported thinking tokens, caching or free tier) is unknown; the raw report retains `cost_usd: null` because runtime pricing was not configured.

```mermaid
xychart-beta
    title "Strict intent passes · each run tested 40"
    x-axis ["Initial Gemini", "Grounded repair", "Clarification fix"]
    y-axis "Passed" 0 --> 40
    bar [35, 36, 37]
```

The final strict run included 17 ordered outcomes, 14 alternative responses, 7 clarifications, and 2 independently verified no-match outcomes. The three strict failures reflect absent inventory in the assigned cities; the recovery suite checks explicit option selection and checkout separately. See [evaluation evidence and methodology](docs/EVALUATION.md).

| Independent checks | Result |
|---|---:|
| Official MCP protocol integration (public HTTPS) | 30/30 |
| MCP Inspector (public HTTPS, discovery + view_cart) | 8/8 typed tools discovered; call succeeded |
| Backend store unit tests | 6/6 |
| Agent synthetic-provider regressions (local) | 25/25 |

These test suites have different scopes. The synthetic provider regression suite is not a Gemini benchmark. The hosted report retains the original 40-intent evaluator and both strict failures and recoveries. A subsequent small local hardening addressed a live finding: a savory-to-milder swap must preserve course context, favor the original cuisine, and never silently switch a main meal to dessert. The 25-check synthetic-provider local regression suite verifies this change. Hosted aggregate metrics above were measured before this final narrow swap adjustment. A subsequent targeted live regression on commit `3e5cc8f` verified that two servings of spicy Kadai Paneer were replaced by two milder Chole Bhature servings, the existing Rasmalai and ₹516 cart total were preserved, and the old confirmation was rejected (HTTP 409). A fresh constrained ordering request subsequently received three successful Gemini responses with no provider errors.

### Reproduce

With the server running:

```bash
python tests/test_store.py
python tests/test_agent.py
python tests/test_mcp.py --url http://127.0.0.1:8000
python scripts/evaluate.py --url http://127.0.0.1:8000 --output eval-llm-report.json
python scripts/evaluate_recovery.py --url http://127.0.0.1:8000 \
  --baseline eval-llm-report.json --output recovery-llm-report.json
```

### Failure-driven improvements

1. The first full real-provider run passed 35/40. A verified no-match check and grounded repair fixed two newly discovered request failures.
2. A second full run produced 36/40; the model had staged a dish for a vague request. A deterministic pre-planning clarification gate and read-only browse permissions corrected that behavior.
3. The targeted real-app regression for that vague request passed in **72 ms, no provider call**. The final full hybrid run passed all 37 feasible strict checks; all three missing-inventory cases passed the explicit recovery flow.

4. A relative-spice edit could retain a previous minimum-spice preference and conflict with the new request. Milder swaps now supersede that editable taste preference, preserve quantity and unrelated cart lines, keep all hard constraints, and invalidate previous checkout approval. New direct-MCP regressions also cover Jain and egg-only diet traps, combined allergens, cross-city isolation, and missing confirmation arguments.

## Competition requirement mapping

| Area | Evidence |
|---|---|
| **M1 · Auth / data model (10 pts)** | `app/store.py`, profile controls, signup/login, hashed passwords and tokens, user isolation |
| **M2 · Commerce API (15 pts)** | Catalogue, filter/ETA, carts, order lifecycle, closed-restaurant checks, cancellation |
| **M3 · MCP server (20 pts)** | `app/mcp_server.py`, typed schemas, bearer-auth Streamable HTTP, official-client tests, confirmation flow |
| **M4 · Agent quality (20 pts)** | `app/agent.py`, real function calling, clarification, multi-turn edits, explicit approval |
| **M5 · Guardrails (15 pts)** | Code-level enforcement, injection isolation, hard caps, two-step high-total approval |
| **M6 · Evals (10 pts)** | 40 supplied intents, separate recovery suite, token/tool/latency/cost telemetry and detailed report |
| **Engineering (10 pts)** | Reproducible instructions, tests, architecture, Docker and Render configuration |
| **G1–G3** | App-level streamed replies and tool trace; last-order recall; SSE order updates |
| **Bonus work** | Browser voice input/output, Hinglish support and time-of-day prompts; browser voice needs supported environment and permissions. No group-order or weather implementation. |

The project is designed for the supplied scoring rubric; actual judging and bonus credit depend on the live deployment and walkthrough.

## AI usage log

AI-assisted development is permitted by the competition brief. ChatGPT was used extensively during development, testing and documentation. Gemini is the deployed application's tool-calling model, distinct from the development assistant.

| Stage | AI assistance | Verification and participant involvement |
|---|---|---|
| Dec 21–24 · Design and implementation | ChatGPT helped design the commerce/MCP architecture, scaffold and implement the backend, guardrails, agent, evaluation scripts and responsive UI; food hero artwork was generated for the design. | Participant supplied the brief and dataset, ran the local project on macOS, configured the Gemini API key privately, and exercised the real application. |
| Dec 21–24 · Evaluation and debugging | ChatGPT helped diagnose failed intent cases, improve clarification and grounded recovery, and build regression tests. | Participant ran the evaluation scripts and shared actual terminal results. The hosted strict and consent-based recovery reports retain failures and fallback modes. |
| Dec 24 · Deployment and hardening | ChatGPT helped with Render configuration, repository commits, MCP client checks and targeted regression fixes. | Participant configured hosting and environment variables, redeployed the app, manually tried ordering and provided screenshots; independent live protocol and agent tests were run against the hosted service. |
| Dec 24 · Documentation | ChatGPT assisted with the README, architecture, walkthrough guide and screenshot gallery. | Actual screenshots were captured by the participant on the deployed website. Evaluation metrics and limitations are documented, not invented. |

The repository was publicly created on Dec 24 (IST), after the brief unlocked. Earlier work began locally on Dec 21. Git history reflects actual publication dates; no commits have been backdated. The walkthrough should be used to demonstrate genuine understanding of the implementation and its trade-offs.

## Project structure

```text
app/
  main.py           FastAPI routes, NDJSON chat, SSE
  store.py          User-scoped commerce and guardrails
  mcp_server.py     Official SDK and typed MCP tool boundary
  agent.py          MCP client, model planner and approval state
data/               Unmodified competition JSON catalogue and intents
static/             Original responsive web experience and food artwork
scripts/            E2E evaluation, recovery and browser smoke check
tests/              Commerce, MCP, and agent regression tests
docs/               Evaluation methodology and evidence
ARCHITECTURE.md      Trust boundaries and data model
DEPLOYMENT.md        Hosting and live MCP checklist
WALKTHROUGH.md        Design decisions and demo preparation
```

## Deployment status and limitations

**Live demo:** https://twiggy-genie-rpap.onrender.com · **MCP:** https://twiggy-genie-rpap.onrender.com/mcp · **API docs:** https://twiggy-genie-rpap.onrender.com/docs. Public HTTPS health, authenticated MCP negotiation, all 30 official SDK integration checks, signup/login/profile, guarded checkout, and the full 40-intent evaluation were verified against commit `667d782`. See [DEPLOYMENT.md](DEPLOYMENT.md). Render free instances may sleep or lose ephemeral SQLite data after restart. Browser voice permission/operation has not been independently verified.

The single-instance SQLite demo needs persistent storage for durable hosted user history. The competition evaluation endpoint intentionally creates synthetic users; a real commercial deployment would need additional abuse controls, rate limiting, real inventory, real routing and an ingredient verification process. Application-level streaming emits tool events and progressive response text, not provider token streaming. Provider quotas can trigger explicit local fallback. No actual payments or delivery orders are placed.

**Dataset attribution:** AccioJob India AI Open's supplied synthetic Twiggy Genie v1 dataset. Original IDs and JSON contents retained. This competition entry does not claim ownership or a separate license over that dataset. Development followed the competition's permitted AI-assisted workflow. The implementation, trade-offs and reproducible checks are documented in this repository.

---

<div align="center">

**Built for the India AI Open · AI Engineer (Build)**

Food discovery with human control, traceable tools, and safety enforced in code.

</div>
