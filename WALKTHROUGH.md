# 20-minute walkthrough preparation

You must independently understand and verify your submission. Do not memorize an invented script; use the evidence in the code and your actual runs.

## Demo flow (5 minutes)

1. Explain the goal: natural-language, safe ordering from both Genie and any Streamable HTTP MCP client with bearer headers.
2. Show profile (vegetarian, peanut allergy, budget ₹500), then ask for a spicy vegetarian meal below ₹300 within 30 min. Show actual tool trace and cart.
3. Edit quantity / request a less spicy replacement. Notice the cart changes and needs a new preview.
4. Confirm a safe order and show simulated status updates. Show invalid or unsafe dish blocked.
5. Connect an MCP client with a fresh test token, list eight schemas, search and preview an order. Show direct place with a forged or stale confirmation is rejected.

## Architecture (5 minutes)

- `app/main.py` mounts the official SDK at /mcp and serves REST/static/SSE.
- `app/agent.py` uses a real HTTP MCP client to discover schemas. The LLM proposes only permitted tools; the state machine authorizes payment-like side effects.
- `app/mcp_server.py` validates input, supplies typed output and derives identity from bearer token.
- `app/store.py` is the sole mutation boundary. Enforces diet, allergens, closed restaurant, city, ETA and hard caps, owns SQLite transaction.
- Immutable catalogue + mutable user data; preview revision prevents time-of-check/time-of-use mismatch; order snapshot preserves purchased items, price and address.

## Likely questions

**Why not put confirmation in the prompt?** A model can be mistaken or manipulated. A server-generated opaque, single-use, user-bound, cart-revision-bound, expiring ID is checked atomically at place_order. Prompts alone cannot enforce this invariant. Genie also checks the direct user's explicit yes; external clients must follow the authorization contract.

**How does the agent decide to ask versus act?** The state machine handles yes/no, context-sensitive cart edits and tracking. An LLM plans search/menu/cart function calls in configured mode. A vague request such as “something nice” or “make it two” with no existing item needs one focused clarification. A precise safe order request can stage a cart, never place before approval. When none of the dataset dishes matches, ask or offer alternatives, never invent.

**What happens with prompt injection?** Raw descriptions are deliberately omitted from tool responses and replaced with safe summaries derived from typed fields. Data doesn't grant permissions. Even if tool/model text were malicious, server and confirmation constraints are checked on every mutation.

**What is a real failure you encountered?** In the first local HTTP/MCP testing run, a restaurant-name regex matched “at” inside “that arrives in 30 minutes,” making the agent search for a phantom restaurant. Restricting it to a whole-word “from” pattern fixed the problem; the spicy-meal eval then passed. Reproduce this in your own test run before describing it as your verified observation.

**What doesn't pass?** The strict 40-intent local report had 37 passes. No exact paneer biryani exists in Pune and no chicken biryani in Delhi/Pune; the safe result is to decline or offer alternatives. Show actual catalogue query and transparent failure record rather than claiming perfect accuracy. After adding the substitution flow, the separate recovery report shows 3/3 explicitly accepted alternatives, yielding 40/40 supported multi-turn outcomes but still 37/40 exact strict outcomes. Demo an unavailable biryani, say “yes” (Genie refuses to pick), choose an offered option by number, preview, then confirm; for the large group order demonstrate the second confirmation. The live LLM mode must be measured independently.

**What would you do before production?** Postgres with indexed relational catalog and row-level locks, separate auth/OAuth provider, rate limits, monitoring, actual routing and delivery estimates, cross-contact allergen controls, payment processor idempotency and verified customer authorization, multi-tenant isolation and privacy review. Remove/protect eval token creation. Browser test, model abuse testing and load testing.

**What does the ETA formula mean?** Haversine straight-line distance, scaled to road distance, travel minutes plus prep, not a routing service. City center fallback when the user has no coordinates.

**Why SQLite and vanilla JavaScript?** One-service reproducible deployment with minimal dependencies; SQLite transaction guarantees and a responsive UI without an npm build. For production, move to Postgres and an independently built frontend if scale/team requirements justify it.

## Rubric check (before final ranking)

| Area | Points | Evidence to demonstrate |
|---|---:|---|
| Auth + data model | 10 | Login, test token, user isolation, database |
| Commerce | 15 | Search, filters, ETA, menu, cart, status, closed rules |
| MCP | 20 | Actual Inspector/SDK, typed schemas, bearer, confirmation |
| Agent | 20 | Model-enabled tool trace, multi-turn edit, clarification, yes gate |
| Guardrails | 15 | Direct diet/allergen attack, stale ID, budget, injection |
| Evals | 10 | Run script on live URL, explain failures and measured cost |
| Engineering | 10 | Working HTTPS site, README, architecture, tests |
| Bonus | up to 30, project score capped at 100 | SSE tracking, recall, speech support, local time suggestions |

Your final Round 2 score combines project (50%) and AI walkthrough (50%). A complete submission plus independently understood work matters more than claiming perfection.

### Real model evaluation regression

The first Gemini-enabled run on the participant's Mac passed 35/40 strict checks with zero measured violations, but 19 intents included local provider fallback. The report did not capture the HTTP failure reason. Case #20 had no qualifying dessert, and #21 ended with recommendations instead of a reversible preview. The fix is a guarded reconciliation search for concrete non-browsing requests, real cart preview, and explicit no-match handling. The provider retry is bounded; model attempts, responses, errors and tokens are now measured per turn. Synthetic provider regression tests pass 9/9; never describe these as real Gemini tests. Rerun the two cases and all 40 with the live key before claiming updated real-model results.

### Clarification failure and fix

The second real Gemini-enabled run was 36/40 strict plus 3/3 consent-based recovery (39 supported outcomes), zero measured violations; 12 HTTP 429 responses were recorded. An ambiguous request led Gemini to search and add a dish, failing the clarification requirement even though checkout confirmation was still mandatory. A general pre-planning gate now asks one focused question when the user gives only generic appetite words and no preferences, with no model call or cart mutation. Explicit browsing has read-only model capabilities. The expanded 20-check synthetic-provider integration suite passed; final real-Gemini results must be rerun and reported separately.

### Final participant-side verification

37/40 strict and 3/3 separately recovered, 40/40 supported outcomes with zero measured violations. The run included 21 intents with real model responses and 9 provider-fallback intents (23 HTTP 429 responses); latency 5,352.5 ms and 4.825 tool calls on average. Never describe this as a purely Gemini-powered 40/40 exact-match result. Use the failure traces and actual source to demonstrate reasoning. Public deployment and test are separate steps.

### Final pre-deployment hardening

The relative-spice swap now supersedes the older taste preference without relaxing hard safety constraints. It preserves quantity and other cart lines, and a stale preview cannot authorize the revised cart. The official-client integration checks passed 30/30, store tests 6/6 and synthetic-provider agent regressions 24/24. The local planner still scored 37/40 strict and 3/3 recovery. These are local test results, not a new live Gemini run.


### Hosted verification and follow-up quality improvement

The public service was tested at commit `667d782`: 30/30 official MCP SDK checks, 37/40 strict intents plus 3/3 explicit recovery, zero measured violations, mean latency 5,096.05 ms and 5.1 tool calls. 66/94 provider requests succeeded (28 rate limits); no model-success inflation. The final local follow-up preserves sweet/savory meal category when replacing a dish for less spice, and the synthetic-provider checks now pass 25/25. Explain that raw hosted metrics predate this narrow improvement and verify it live after redeploy.
