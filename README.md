<div align="center">

# ✳ Twiggy Genie

### Cravings, understood.

**A safe, conversational food-ordering agent and remote MCP commerce server.**

India AI Open · Round 2 · AI Engineer (Build) · Samiksha Nigam

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square)
![Gemini](https://img.shields.io/badge/Gemini-tool%20calling-4285F4?style=flat-square)
![MCP](https://img.shields.io/badge/MCP-Streamable%20HTTP-292929?style=flat-square)
![SQLite](https://img.shields.io/badge/SQLite-persistence-003B57?style=flat-square)

<img src="static/food-hero.webp" alt="Original Twiggy Genie Indian food hero artwork" width="720"/>

*Original food artwork used in the Genie web experience; not a live deployment screenshot.*

[Live demo](https://twiggy-genie-rpap.onrender.com) · [Quick start](#quick-start) · [Architecture](#architecture) · [MCP contract](#mcp-contract) · [Safety](#safety-by-design) · [Evaluation](#evaluation-and-results) · [Deployment](DEPLOYMENT.md)

</div>

## The challenge

Can someone ask their favourite AI assistant for dinner in natural language and safely receive the right meal? Twiggy Genie implements the three parts of the AccioJob India AI Open brief in a single deployable service:

- **Commerce API** — 120 restaurants, 3,000 dishes, six Indian cities, constrained search, menus, per-user carts and simulated orders.
- **Remote MCP server** — official MCP Python SDK, Streamable HTTP at `/mcp`, bearer authentication, typed schemas for all eight required tools.
- **Genie web agent** — Gemini function calling over the exact same MCP tools, a visible tool trace, multi-turn cart edits, explicit checkout confirmation and live simulated order tracking.

> **Simulation only.** The competition catalogue is synthetic. No real deliveries, payments or physical allergen guarantees are provided.

## Experience Genie

| Say this | Genie does this |
|---|---|
| “Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian.” | Searches live catalogue data, enforces all constraints, stages a cart and requests confirmation. |
| “Make it two.” | Uses the current cart, recalculates price and blocks an edit that exceeds the explicit cap. |
| “Something nice.” | Asks one focused clarifying question; no model call or cart mutation. |
| “Yes.” | Places a simulated order only for an active, unexpired preview. |
| “Track my order.” | Reads the authenticated user's order and shows the current simulated status. |
| An unavailable dish | Offers distinct, real alternatives; waits for explicit selection, then requests separate checkout confirmation. |

The interface features an original food-themed landing page, discovery cards, a streaming conversation, an editable profile, live cart, trace, order timeline, and a dialog for copying an MCP client configuration. Speech input/output is implemented for supported browsers; it has not been independently verified end to end.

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

Python 3.11.9 was used on the participant's Mac and configured on the hosted Render instance.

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

## MCP contract

**Required evaluator token:** create a new profile-scoped user exactly as specified by the brief.

```bash
curl -s -X POST http://127.0.0.1:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Returns `{"token":"..."}`. The token is random, hashed at rest, expires after seven days and is used with `Authorization: Bearer <token>` for MCP and protected REST requests. For live deployment replace localhost with the public HTTPS origin.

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
      "url": "http://127.0.0.1:8000/mcp",
      "headers": {"Authorization": "Bearer YOUR_TEST_TOKEN"}
    }
  }
}
```

Run the independent **official MCP Python client** integration tests to verify the protocol without using the Genie agent:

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
| Backend store unit tests | 6/6 |
| Agent synthetic-provider regressions (local) | 25/25 |

These test suites have different scopes. The synthetic provider regression suite is not a Gemini benchmark. The hosted report retains the original 40-intent evaluator and both strict failures and recoveries. A subsequent small local hardening addressed a live finding: a savory-to-milder swap must preserve course context, favor the original cuisine, and never silently switch a main meal to dessert. The 25-check synthetic-provider local regression suite verifies this change. Hosted aggregate metrics above were measured before this final narrow swap adjustment.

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

**Dataset attribution:** AccioJob India AI Open's supplied synthetic Twiggy Genie v1 dataset. Original IDs and JSON contents retained. This competition entry does not claim ownership or a separate license over that dataset. AI-assisted development was permitted by the brief; the participant should be able to explain and reproduce the shipped code.

---

<div align="center">

**Built for the India AI Open · AI Engineer (Build)**

Food discovery with human control, traceable tools, and safety enforced in code.

</div>
