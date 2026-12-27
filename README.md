# RescueOps

Python 3.11, PowerShell from the repository root. Use a private working directory. For a new checkout copy .env.example to .env only if missing and configure TMS_API_KEY from a dedicated sandbox tenant. Set SESSION_KEY as described below before starting Uvicorn. Never share the key, checkout data or database.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --workers 1 --no-access-log
```

From another shell run `Invoke-RestMethod http://127.0.0.1:8000/health`. Health checks SQLite and reports poller thread liveness. A missing key disables polling. With a key the process reads open NDRs automatically. On startup pending opt-outs may synchronize with TMS. Stop with Ctrl+C.

Mount a private persistent directory at data/ or set DATABASE_PATH to an absolute file path on a durable volume. Run a single worker and replica. Keep the key exclusive to this database for rate accounting. SQLite contains sensitive shipment data in plaintext. Restrict filesystem access and encrypt the backing volume. Avoid debug HTTP logging. POLL_SECONDS controls the pause after each sweep.

The internal TMS.resolve method accepts an operation ID, AWB, documented action suffix and validated body. The policy layer collects customer consent before calling it. A confirmed result means matching TMS state. Unknown writes are rechecked without resending. Conflicting bookings require manual review. The evaluator uses the same resolution client and policy as desk conversations.

## Backend configuration

For a new installation only, generate SESSION_KEY once after dependency installation. The following PowerShell command appends a key if absent without displaying it.

```powershell
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; from dotenv import dotenv_values; dotenv_values('.env').get('SESSION_KEY') or open('.env','a').write('\nSESSION_KEY='+Fernet.generate_key().decode()+'\n')"
```

Keep this Fernet key stable and separate from backups of the database. Changing it breaks existing tenant key decryption and suppression fingerprints. Deploy via a server secret manager. Local transcripts, addresses and operation payloads require encrypted storage and restricted access. Never log bodies, secrets or evaluator URLs. Run one worker only.

### Automated evaluator

Set EVAL_ENABLED=true on the evaluator deployment. The default is off. Both endpoints use JSON. Never use a real key in shared examples or screenshots.

- POST /api/eval/conversations accepts `{"awb":"...","tms_api_key":"..."}` and returns `{"conversation_id":"...","messages":[{"text":"..."}]}`.
- POST /api/eval/conversations/{id}/messages accepts `{"text":"..."}` and returns `{"messages":[{"text":"..."}]}` after processing including TMS resolution. Silence returns an empty messages array.

Treat the random conversation ID as a private bearer capability. The assignment supplies no second credential on turns. Evaluator sessions cannot address desk IDs. Keys are encrypted in SQLite. Separate keys isolate tenants. Repeated starts for the same tenant, scope and AWB return the existing ID without a second opener.

### Conversation behavior

Desk polling stores one opener per shipment. Engine.message, Engine.takeover and Engine.tick are internal interfaces for the future UI. No frontend or external chat delivery exists yet. REMINDER_SECONDS and ESCALATION_SECONDS default to 1800 each, measured from opening and reminder respectively. The timer checks every two seconds and writes reminders into history. Evaluator responses contain only current-turn replies.

OpenAI gpt-4.1-mini selects clarification prompts from local language and cue enums. Deterministic rules handle consent, address parsing, dates, TMS actions and customer copy. Set OPENAI_API_KEY to enable the provider. Missing credits or invalid output trigger local fallback. The usage table records observed tokens, elapsed milliseconds and estimated USD using configurable INPUT_USD_M and OUTPUT_USD_M assumptions per million tokens. Verify prices before financial reporting. Missing usage remains null.

Interrupted turns move to operations on startup. The client reconciles unknown writes on reads without automatic resubmission. Unresolved outcomes need operator review. Caller-supplied message IDs are supported internally. The evaluator provides no message ID, so repeated text alone is not treated as a unique delivery receipt. Action duplication is constrained independently.


## Operations console

Use Node 22.12+ or 24. After configuring .env, run `.\start.ps1` from the repository root to build and serve the UI and API at http://127.0.0.1:8000. Sign in at the browser prompt as **ops** using OPS_PASSWORD. This is a shared development login. Use HTTPS outside localhost and close the browser session to clear cached Basic credentials. Keep the app on trusted networks.

For separate development servers run these PowerShell commands from the repository root in terminal one.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --workers 1 --no-access-log
```

In terminal two run the following and visit http://127.0.0.1:5173.

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev
```

Vite proxies /api to port 8000. For a single origin, run `npm.cmd --prefix frontend run build` before starting FastAPI. Restart FastAPI after the first build.

| Environment variable | Purpose |
|---|---|
| OPS_PASSWORD | Required strong ASCII operator password. Never set a VITE_ secret |
| TMS_API_KEY | Dedicated development tenant for operator pages, polling and simulator writes |
| SESSION_KEY | Required stable Fernet key |
| DATABASE_PATH | Persistent SQLite path, default data/rescueops.sqlite3 |
| POLL_ENABLED / POLL_SECONDS | Polling on by default, 60 seconds between sweeps. Set false for isolated checks |
| EVAL_ENABLED | False outside authorized evaluation. Set true explicitly on the evaluation deployment |
| REMINDER_SECONDS / ESCALATION_SECONDS | Unanswered conversation delays, 1800 each by default |
| OPENAI_API_KEY | Optional structured classifier. Missing key uses local rules |
| INPUT_USD_M / OUTPUT_USD_M | Estimated model prices per million tokens |
| GEMINI_API_KEY | Unused |

Operator APIs are under /api/desk. Lists show the latest NDR per AWB. The total event count includes repeat NDRs. Tables refresh every ten seconds. Open a shipment in Customer chat to send real sandbox messages, then switch to Inbox for takeover. The simulator and operator share a transcript. STOP permanently suppresses further contact. Do not enter real personal details in the simulator. Free-text redaction is heuristic. Never use the simulator on live customer data.

Only confirmed TMS interventions count as resolutions. Pending prepaid mode does not mean payment received. The model cost shown excludes missing usage and non-model costs. The report hides per-resolution cost if usage is incomplete.


## Phase 4 verification and replay

See [requirements traceability](docs/requirements.md) and [measured pilot results](docs/evaluation.md). The FastAPI process hosts the React build, authenticated operator API and separate evaluator adapter. Both paths use Engine, the local policy and a restricted OpenAI clarification provider. The durable SQLite ledger coordinates polling, suppression, timers, per-key limits and write recovery. The model cannot invoke TMS tools.

On 27 December 2026 the backend suite passed 76 tests with one Starlette deprecation warning. The TypeScript and Vite build passed. Chrome verified all five views, search, filters, pagination, empty/loading/failure states, manual takeover, STOP and a sandbox booking. The 300-case offline development replay reached 296 strict matches. OpenAI rejected the smoke call for exhausted credits. No live model accuracy or measured cost is claimed.

### Reproduce from the project root

Keep pilot_pack/sample_conversations.jsonl local. Install requirements as above. The default mode uses no network. No raw messages or per-customer results go into aggregate reports. Each invocation overwrites reports/replay-COUNT-DATE.json and .md for that limit and simulated date. Preserve baselines separately when comparing runs.

```powershell
.\.venv\Scripts\python.exe -m evaluation.replay --limit 10 --workers 1
.\.venv\Scripts\python.exe -m evaluation.replay --workers 5 --date 2026-12-21
```

For a funded OpenAI smoke run use the following. Proceed to the second command only after checking provider errors and budget.

```powershell
.\.venv\Scripts\python.exe -m evaluation.replay --openai --limit 10 --workers 1 --max-calls 3 --timeout 6
.\.venv\Scripts\python.exe -m evaluation.replay --openai --workers 2 --max-calls 300 --timeout 6
```

Workers are bounded to 1–8. Timeout is the HTTP provider timeout in seconds. The call cap applies across workers. Billing, throttling and authentication errors disable subsequent provider calls in that run. Inspect model.calls, errors, skipped and cases_with_valid_response before interpreting results. Overall metrics include local fallbacks and failed cases. Only eligible turns use inference. The fake TMS accepts valid-format PINs. Use the automated tests for unserved PINs, Sunday, invalid dates, IST rollover and injected failures.

### Brands and deployment

Edit backend/brands.py and restart for brand defaults. A Brand entry specifies display name, neutral/friendly/formal greeting, ordered allowed languages, allowed TMS operation suffixes and optional escalation threshold for repeated redirects. Defaults allow all supported languages and actions. Compliance opt-out always bypasses brand restrictions.

Build with Node 22.12+ and Python 3.11. Use a single persistent service behind HTTPS. Build the frontend before starting the service and include frontend/dist in its deployment artifact. Use one replica, one Uvicorn worker and an encrypted persistent volume. Set DATABASE_PATH to a file on that volume, for example /var/data/rescueops.sqlite3. Inject SESSION_KEY, OPS_PASSWORD, TMS_API_KEY and the funded OPENAI_API_KEY through the hosting secret manager. Keep access logs disabled and restrict operator access. Enable EVAL_ENABLED only for the authorized evaluation window. Health path is /health.

```sh
python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn backend.main:app --host 0.0.0.0 --port "$PORT" --workers 1 --no-access-log
```

The single-worker design and shared Basic operator login suit a limited pilot. Add individual operator identities, access auditing, retention rules and production load testing before broader rollout.

