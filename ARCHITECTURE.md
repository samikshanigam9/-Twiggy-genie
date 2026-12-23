# Architecture & safety model

## System boundaries

```mermaid
flowchart TD
  U[Genie Web UI] -->|Authenticated REST and NDJSON| A[FastAPI agent]
  E[External MCP client] -->|Bearer; Streamable HTTP| M[Official MCP server /mcp]
  A -->|Discover schemas and call tools via MCP client| M
  A <-->|Tool plans; no credentials| L[Configurable LLM]
  M --> C[Commerce service]
  U -->|Profile/cart/track REST| C
  C --> D[(SQLite user-scoped mutable data)]
  C --> K[Immutable supplied restaurant and dish JSON]
  C --> S[Time-based status simulator]
  S -->|SSE| U
```

Genie does not call the commerce functions instead of MCP for agent actions: the application starts a real authenticated MCP client session and discovers the eight typed tools. Profile and UI-specific cart display endpoints use the same commerce service. The deterministic state machine owns confirmation, while the LLM plans search/edit actions.

## Trust boundaries

1. Bearer credentials: a random unguessable token is hashed in storage. MCP verifies it for every request. Token identifies user; tool parameters never accept a user ID from callers.
2. Immutable catalogue: official IDs retained, raw descriptions never injected into prompts/tool output. Names and typed values are data, not executable instructions.
3. Request constraints: a user's profile is the lower bound on dietary/allergen safety. A prompt cannot loosen it. Extra diet/allergen restrictions and requested hard cap/ETA apply in addition to profile, remain attached to cart, and are checked again before order.
4. Preview and approval: cart revision increments on every mutation. An opaque ID binds to user, revision, expiry and used flag. Atomic order transaction checks all, inserts one order and invalidates the ID; replay and cross-user access fail.
5. Amount > ₹2,000: web agent requires a first yes, then a second explicit yes for the larger total. Default-budget excess also requires explicit override. The tool checks corresponding flags, independent of LLM wording.
6. No real money or delivery. Physical ingredient contamination is outside synthetic dataset scope.

## Data model

| Table | Key fields |
|---|---|
| users | unique user id, email, salted password hash, validated profile JSON |
| tokens | hashed token, user foreign key, expiry |
| carts | user id PK, dish quantities, monotonic revision, hard caps, extra restrictions |
| confirmations | random ID, user foreign key, cart revision, expiry, used flag |
| orders | unique order ID, owner foreign key, immutable item/address snapshot, created time, cancellation |
| chat | user id, conversation/approval state |

Immutable restaurants/dishes are indexed in memory on startup (3,000 is small). SQLite transactions use BEGIN IMMEDIATE and a per-process lock; scale-up would use PostgreSQL, row locks, database indexes, migrations and distributed task workers. This deployment is deliberately single-instance and single-worker. The eval token endpoint is intentionally public for organizers, so rate limiting and quotas would be required in a commercial deployment.

## Agent behavior

- Explicit "yes" is recognized by code. If no current confirmation is waiting, ask for a cart, not placement.
- When there is a current cart, edits invalidate any previous confirmation. A new preview is created. A relative-spice swap resolves the intended cart line (or asks one question if ambiguous), finds a strictly milder eligible alternative through MCP, and atomically replaces that line while retaining its quantity, unrelated lines, dietary restrictions, allergens, cap and ETA.
- If request is vague, ask one specific clarifying question. A known precise dish/cuisine request uses the search tools. If no exact safe match exists, search related terms without loosening allergens, diet, hard total or ETA. Offer distinct, grounded recipes with quantities, quote, ETA and an option number. Persist offers against the user’s current cart revision with a five-minute lifetime. A generic yes cannot select an option. An explicit selection rechecks menu and price before adding, and creates a separate checkout preview. If no options are safe, ask to choose a different dish.
- Model tool functions are restricted to search, menu, add/edit cart and view. Only application code calls preview and place, or handles explicitly requested tracking/cancellation.
- Local parser supports offline use, no claim that it equals an LLM. LLM-enabled planner can use natural language and schema-discovered calls; key and pricing required for live evaluation.
- Output safety: UI renders text via textContent rather than inserting tool or user HTML.
- Provider sees profile/constraints and sanitized menu data but not bearer tokens, password hashes or confirmation tokens. For real deployments minimize personally identifiable profile content, use secrets management and audit logs.

## ETA & simulator

Haversine gives approximate straight-line distance; 1.2 road-distance factor and a travel speed of 25 km/h estimate drive/travel minutes, plus dish prep time. For multiple items the maximum estimated item ETA is shown; routing and multi-stop delivery are simplified. If coordinates aren't supplied the central city location is used. A time-based simulator transitions through PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED. The persisted creation time makes status reproducible without a background thread, and SSE observes changes.

### Model reconciliation and observability

If a model returns prose without changing the cart for a concrete food request, the guarded planner checks actual MCP search results against persistent constraints. It stages a reversible cart only for a concrete request, never automatically places an order, and leaves explicit browsing untouched. No inventory match becomes an explicit no-match response with a next-step question. An empty verified dessert outcome is independently checked against the dataset in evaluation. The agent records successful provider responses, attempted requests, token counts, error categories and grounded repair separately from deterministic checkout and provider fallback. Transient errors get at most one bounded retry; the local fallback is visibly labeled.

### Pre-planning clarification gate

Generic appetite-only requests with no extracted preferences are routed to a deterministic clarification before any provider tool planning. This does not modify the cart and invalidates any previous chat checkout approval. Unrecognized natural-language requests still use the model; this is a conservative lexical gate, not a complete semantic classifier. For explicit browsing the model receives only search, menu and cart-view tools; an attempted write is rejected even if the model requests one.
