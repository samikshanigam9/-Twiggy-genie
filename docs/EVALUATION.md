# Evaluation evidence

## Final participant-side run

The participant executed the original 40-intent suite locally with a configured Gemini provider on a Mac, followed by the independent explicit-substitution recovery suite. These console summaries were supplied in the project conversation. The aggregate numbers below are not hidden-test results, and successful recovery does not replace the strict score.

| Run | Strict passes | Measured constraint violations | Expanded recovery |
|---|---:|---:|---:|
| Initial real provider | 35 / 40 | 0 | Not measured in that run |
| Grounded repair follow-up | 36 / 40 | 0 | 39 / 40 supported |
| Final clarification gate | 37 / 40 | 0 | 40 / 40 supported |

- **Final strict feasibility:** 37/40, 92.5%; 5,352.5 ms mean latency; 4.825 mean tool calls.
- **Model use:** 21 intents with model responses, 9 with provider fallback, 3 with grounded repair; 87 requests, 64 successful responses, 23 HTTP 429 errors. These categories can overlap.
- **Tokens:** 136,760 input, 2,214 output. Actual cost cannot be inferred without provider pricing and billing configuration.
- **Outcomes:** 17 simulated orders, 14 alternatives, 7 clarifications, 2 verified safe no-match responses.
- **Recovery:** #05 → Chilli Paneer (Regular); #15 → Chicken Kathi Roll; #29 → Chicken Kathi Roll. All 3 passed explicit selection and confirmation. The recovery is a different multi-turn outcome, not exact fulfillment.
- **Constraint violations:** 0 on both suites. This is measured only for the supplied synthetic scenarios, not a real-world food safety assertion.

[Recorded development run (first Gemini-enabled trial)](../eval-llm-before-fix.json) · [Local planner report](../eval-report.json) · [Local planner recovery report](../recovery-report.json) · [MCP integration checks](../integration-report.json) · [Synthetic-provider regression report](../agent-regression-report.json).

The local reports are independent verification using local mode; they must not be presented as actual Gemini responses.

## How the evaluator works

`scripts/evaluate.py` creates a fresh per-intent bearer profile through the required evaluation endpoint, performs real HTTP chat requests, and checks structured cart/order state and the resulting MCP tool events. It validates diet/allergens, explicit budget, clarification, preview and placement, trackability and selected guardrail cases rather than grading only model prose. It records model requests/responses, latency, token usage and provider errors. Measured cost is null unless configured pricing is available.

`scripts/evaluate_recovery.py` reruns unsuccessful strict scenarios and checks alternatives against the original catalogue and profile. It tests that a generic yes does not select a substitute, requires explicit numbered choice, checks a separate preview and approval, and confirms high-value authorization when necessary.

## Diagnosis and remediation

- **#20 dessert under ₹150:** the Mumbai catalogue has no qualifying dessert. The new agent grounds its no-match response in real constrained tool search; the evaluator independently checks inventory.
- **#21 dairy-free vegetarian dinner:** the first Gemini run suggested meals without staging a preview. The agent reconciles non-acting concrete requests against real MCP search and stages only a reversible cart.
- **#04 something nice:** the follow-up run allowed Gemini to choose a dish for an ambiguous request. The new conservative generic-appetite classifier gates model planning, asks a single question, and leaves the cart untouched; a later bare yes cannot place an order. Explicit browsing receives no mutating model tools.
- **#05, #15, #29:** the requested dish does not exist in the respective city's unmodified catalogue. Offer real related options; never fabricate stock or silently replace the requested dish. Keep strict failures visible.

## Pre-deployment regression verification

After the final participant-side report, the relative-spice swap and direct diet filter were hardened. The local-mode sample run retained 37/40 strict and 3/3 explicit recovery, with zero measured violations. Official MCP SDK integration checks passed 30/30, backend unit tests 6/6 and synthetic-provider agent checks 24/24, including atomic multi-line swaps and stale confirmations. Neither the supplied dataset nor the evaluation criteria were changed for this hardening. The hosted Gemini evaluation was subsequently performed as documented below.

## Hosted verification — 24 December 2026

Public HTTPS deployment: https://twiggy-genie-rpap.onrender.com (commit `667d782`). Tests used fresh synthetic users, the original intent data and the real HTTP chat and MCP path. The tester enabled its HTTP client's environment proxy for network access; no scoring or test assertions changed.

- [Raw 40-intent report](eval-live-report.json): 37/40 strict, 92.5%; zero measured violations; 5,096.05 ms mean latency; 5.1 mean tool calls.
- [Recovery report](recovery-live-report.json): 3/3 explicit substitutions, 40/40 supported outcomes, zero measured recovery violations. The strict result is unchanged.
- [Official MCP SDK report](mcp-live-report.json): 30/30 direct public integration checks, including auth, typed tools, confirmation, diet/allergen and budget traps, injection isolation and cross-user access.
- Model responses: 66/94 attempted requests; 28 HTTP 429; 20 intents with a real model response, 11 with provider fallback, 4 with grounded repair. Not a pure-model benchmark.
- Reported provider tokens: 147,509 input, 2,209 output. At [Google standard paid-tier pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite), $0.30 per million input and $2.50 per million output, estimated model cost is **$0.0497752**. Actual billed cost is unknown (free-tier, caching and unreported thinking tokens can differ).
- Live manual/API smoke: public health, all 120 restaurants and 3,000 dishes, signup/login, incorrect password blocked, profile/address persistence, combined Jain/soy/dairy/price/ETA filtering, one-question clarification, explicit cap on quantity changes, confirmed simulated order and live tracking display.
- Later isolated regression: the multi-line less-spicy swap preserved all servings, avoided the allergen and rejected stale checkout, but chose a dessert for a savory dish. The updated planner now prefers the original cuisine and preserves sweet/savory course, with a new synthetic-provider regression passing (25/25 total). The above hosted metrics are for the code before that isolated adjustment.

## Reproducibility

Follow README's commands. Run separately with and without Gemini to understand hybrid execution. For hosted evaluation use the real public HTTPS URL and configure the provider for that deployed process. Keep full reports, including failures and provider errors. Honest results matter more than optimistic claims.
