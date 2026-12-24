# Deployment and submission checklist

This is a full-stack Python service, not a static-only site. The same origin serves the UI, REST endpoints, MCP endpoint and SSE. You need a public HTTPS host, your own API key and a public GitHub repository. Don't expose secrets in the repo or share an API key in chat.

## 1. Run locally

Extract the ZIP, open terminal in twiggy-genie, install requirements and start using README commands. On macOS activate `.venv/bin/activate`. Open localhost:8000 and verify the flow:

1. Create a private demo or register an email/password.
2. Set city, vegetarian diet, no peanuts, budget 500.
3. Ask “order something spicy under 300 that arrives in 30 minutes, no peanuts.”
4. Check the tool trace and actual preview; say “yes.”
5. Track the simulated order. Try “make it two” on a separate staged cart; try a forbidden prawn/egg dish with matching allergy selected.
6. Verify MCP Inspector or run tests/test_mcp.py against local URL.
7. Set a real provider key and rerun evals.

You may use Google's AI Studio key or another provider with an OpenAI-compatible Chat Completions tool-calling endpoint. Verify model availability, quotas and rates for your account. Configure environment variables in shell or hosting dashboard; don't commit it.

## 2. Create your fresh public GitHub repository

Create the repository through GitHub after the brief unlocks. Name e.g. twiggy-genie. Do not upload a preexisting project or commit the runtime database, `.env`, or credentials.

```bash
git init
git add .gitignore .env.example .dockerignore Dockerfile render.yaml requirements.txt README.md ARCHITECTURE.md DEPLOYMENT.md WALKTHROUGH.md app data static scripts tests docs
# Stage evaluation reports intentionally after checking their contents.
git status --short
git commit -m "Implement Twiggy commerce and MCP tool foundation"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/twiggy-genie.git
git push -u origin main
```

Review and understand the code, make your own changes, run tests after each milestone, and keep real commit history. The initial source is AI-assisted; explain that honestly and verify it against the contest rules. Confirm the dataset can be included publicly under the organizer's terms; if necessary document how to acquire and seed it rather than exposing restricted data.

## 3. Host

One simple path: create a Render Web Service from the GitHub repo (or use Docker on a persistent single-instance host).

- Build: `pip install -r requirements.txt`
- Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health endpoint: /health
- Environment: `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `PUBLIC_URL` (your exact HTTPS origin, no trailing slash), optional pricing variables.
- The internal MCP URL defaults to localhost using PORT; do not point it to an incorrect port.
- SQLite defaults to runtime/twiggy.sqlite3; free/ephemeral hosting can lose data on restart. For sustained persistence choose a provider with a persistent mounted disk, set TWIGGY_DB to that path, and use one server worker. A paid plan may be required; review current pricing and hosting terms yourself.
- Free hosts can sleep and have cold starts. Test the actual public link before submitting and keep it up through Jan 31.

After deployment use your actual HTTPS origin (not localhost) for client config:
`https://YOUR_SERVICE/mcp`, health, /api/eval/token, and /docs.

## 4. Verify and submit

Run from local terminal against the live server (the test creates synthetic users/orders):
```bash
python tests/test_mcp.py --url https://YOUR_SERVICE
python scripts/evaluate.py --url https://YOUR_SERVICE --output eval-live-report.json
python scripts/evaluate_recovery.py --url https://YOUR_SERVICE --baseline eval-live-report.json --output recovery-live-report.json
```

Update README with actual measured live LLM report, rerun browser/voice checks, inspect failure details. Never substitute local-mode figures for real LLM numbers. Put screenshots and the architecture document in the repo. Copy your public repo and live URL into the Round 2 portal. Deadline: Dec 27, 11:59 PM IST per latest dashboard. Aim earlier to allow walkthrough.

## Release verification

- Public demo: https://twiggy-genie-rpap.onrender.com; MCP endpoint: https://twiggy-genie-rpap.onrender.com/mcp.
- Gemini and remote MCP verified after correcting the deployment URL and the Gemini base URL; the hosted 30 MCP integration checks and 40 sample intents are recorded in docs/EVALUATION.md.
- Keep the final deployment active and retest any subsequent code change.
- Run a full browser smoke test and check desktop/mobile interactions, speech support and all controls.
- Confirm the latest deployed commit and rerun relevant cases after changes; the existing live report records honest strict, recovery and provider-fallback outcomes.
- Review all source and make sure you can reproduce the walkthrough on your laptop. Do not claim a feature that hasn't been verified.
