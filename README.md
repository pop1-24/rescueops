# RescueOps

Failed COD deliveries can become costly returns before the desk reaches a customer. RescueOps polls paginated NDRs, starts multilingual chats and records validated changes in the transport system. FastAPI serves React, TypeScript and Tailwind with one SQLite-backed worker.

**[Open RescueOps on Railway](https://rescueops-production.up.railway.app/)** · [Health check](https://rescueops-production.up.railway.app/health)

The console requires an operator login. Reviewers can use the same HTTPS base URL for the evaluator endpoints below.

[Discovery](docs/discovery.md) · [Requirements](docs/requirements.md) · [Demo](docs/demo.md) · [Evaluation](docs/evaluation.md)

## Windows setup

Use Python 3.11 and Node 24. From PowerShell at the repository root run

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; from dotenv import set_key,dotenv_values; dotenv_values('.env').get('SESSION_KEY') or set_key('.env','SESSION_KEY',Fernet.generate_key().decode())"
npm.cmd --prefix frontend ci
```

Set OPS_PASSWORD to a strong ASCII password, TMS_API_KEY to a dedicated [sandbox](https://d2fx6o52qv8n2b.cloudfront.net/) key and GEMINI_API_KEY for Gemini. OpenAI is optional via LLM_PROVIDER=openai and OPENAI_API_KEY. Keep SESSION_KEY stable across restarts. Missing model credentials enable local fallback.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --workers 1 --no-access-log
```

Open http://127.0.0.1:8000 as **ops**. For subsequent runs use .\start.ps1. Optional settings include POLL_ENABLED, POLL_SECONDS, REMINDER_SECONDS, ESCALATION_SECONDS, INPUT_USD_M and OUTPUT_USD_M.

## Safety and recovery

SQLite WAL persists chats, suppression, cursors and the action ledger. A shared per-key rolling budget limits TMS traffic. Persisted operation IDs and idempotency keys prevent duplicate bookings. Lost responses trigger shipment reconciliation. Ambiguous writes await review without blind resubmission.

Only allowlisted features reach the classifier. Local rules validate dates, serviceability and consent. STOP suppresses contact and takeover stops automation. Tenant keys are encrypted. Keep transcripts and databases on restricted storage. Free-text masking is heuristic. Use synthetic data in the simulator.

## Evaluation contract

Set EVAL_ENABLED=true only for authorized evaluation over HTTPS. Keep conversation IDs private. Operator login is separate.

- POST /api/eval/conversations accepts `{"awb":"...","tms_api_key":"..."}` and returns `{"conversation_id":"...","messages":[{"text":"..."}]}`.
- POST /api/eval/conversations/{id}/messages accepts `{"text":"..."}` and returns `{"messages":[{"text":"..."}]}` after write processing. Silence returns an empty messages array.

## Final verification and hosting

Run `.\.venv\Scripts\python.exe -m evaluation.replay --workers 5 --date 2026-12-21` with the privately supplied pilot_pack/sample_conversations.jsonl. Default replay uses no network. Optional --openai mode requires funded OpenAI credentials. Aggregate reports remain local.

- 77 tests passed and the production build succeeded. Chrome covered the queue, filters, takeover, manual replies, booking and STOP.
- Earlier deterministic development replay matched 296/300 strictly (98.67%). Four STOP policy conflicts remain. This does not measure live AI accuracy.
- Four separate evaluator conversations produced valid Gemini 3.1 Flash-Lite results for Hindi, Tamil and Hinglish (1,531 / 1,704 / 1,031 ms). English fell back locally. The successful calls recorded 109 input and 43 output tokens. Estimated standard paid-tier equivalent $0.00009175 using [Google pricing](https://ai.google.dev/gemini-api/docs/pricing). Actual billing unknown. The sandbox verified the requested slot. OpenAI reported exhausted credits.

Bonus work includes ten brand profiles, offline replay, cost estimates, PIN serviceability and native Hindi and Tamil replies. Set LLM_PROVIDER to gemini and configure GEMINI_API_KEY. Optional price overrides are GEMINI_INPUT_USD_M and GEMINI_OUTPUT_USD_M.

Use Railway with the root Dockerfile, a persistent /data volume, DATABASE_PATH=/data/rescueops.sqlite3 and one replica. The container uses HOST and PORT with one Uvicorn worker. Set runtime secrets in the host settings, enable the evaluator only during authorized evaluation, generate an HTTPS domain and verify /health and restart persistence. For broader rollout add individual operator identities, retention controls, protected backups and load tests.
