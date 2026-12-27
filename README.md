# RescueOps · Phase 1

Python 3.11, PowerShell from the repository root. Use a private working directory. For a new checkout copy .env.example to .env only if missing and configure TMS_API_KEY from a dedicated sandbox tenant. Never share the key, checkout data or database.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --workers 1 --no-access-log
```

From another shell run `Invoke-RestMethod http://127.0.0.1:8000/health`. Health checks SQLite and reports poller thread liveness. A missing key disables polling. With a key the process reads open NDRs automatically. It performs no automatic resolution writes. Stop with Ctrl+C.

Mount a private persistent directory at data/ or set DATABASE_PATH to an absolute file path on a durable volume. Run a single worker and replica. Keep the key exclusive to this database for rate accounting. SQLite contains sensitive shipment data in plaintext. Restrict filesystem access and encrypt the backing volume. Avoid debug HTTP logging. POLL_SECONDS controls the pause after each sweep.

The internal TMS.resolve method accepts an operation ID, AWB, documented action suffix and validated body. The later policy layer must collect customer consent before calling it. A confirmed result means matching TMS state. Unknown writes are rechecked without resending. Conflicting bookings require manual review. No public mutation or evaluator routes exist in this phase.
