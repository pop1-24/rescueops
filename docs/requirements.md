# Assignment traceability · 27 December 2026

Reviewed against the original overview, mandatory requirements and scoring screenshots. Evidence describes local development and the sandbox. No production rollout or hidden evaluator results are claimed.

| Item | Deliverable | Evidence and remaining gaps |
|---|---|---|
| M1 Discovery, 10 | [Discovery note](discovery.md) | Users, current workflow, scope, exclusions, risks and success measures |
| M2 Integration, 15 | backend/tms.py, db.py | tests/test_tms.py covers pagination, shared 30/min budget, 429, transient errors, retry identity, restart and lost responses. One live feed page verified during browser testing |
| M3 Conversation agent, 20 | backend/engine.py, policy.py, provider.py and Customer chat | All five reasons and nine outcomes replayed. Native scripts, correction, one reminder and escalation verified. Live OpenAI unavailable. Free-text coverage is heuristic |
| M4 Write-back, 15 | TMS operations ledger and event timeline | Verified retry and opt-out via independent shipment reads. Synthetic tests exercise payment, address and RTO. Unknown writes remain subject to reconciliation |
| M5 Console, 15 | Dashboard, Shipments, Inbox, Customer chat, Reports | Local Chrome tested filters, search, paging, operator takeover, manual send and bot silence. Recovery proxy excludes returns. No delivery evidence |
| M6 Safety, 10 | Feature allowlist, controlled replies, suppression, masked desk, encrypted keys | tests/test_chat.py and test_desk.py exercise authentication, injection, promises, opt-out and privacy. Free-text masking is heuristic. Protect the local database |
| Engineering, 15 | README, start.ps1, backend/main.py, tests | 76 passing tests and production build. Deployment and final public repository review remain open |
| G1 Replay and cost | evaluation/replay.py and Reports | [Aggregate summary](evaluation.md). Token-based USD estimate supported. Actual model cost and INR per delivered rescue unavailable without funded usage, FX and delivery evidence |
| G2 Brand configuration | backend/brands.py | Ten seed brands. Display, tone, allowed languages and actions, escalation after redirects. Synthetic overrides tested. Defaults are pilot assumptions |
| Bonus PIN | TMS.serviceable | Format and serviceability checked before update. Real endpoint observed in Phase 1. Offline replay assumes valid PINs served |
| Bonus native scripts | policy.py and engine.py | Hindi and Tamil templates and localized slots, Hinglish, language-switch test |
| Bonus voice | Deferred by request | No outbound calls |
| Evaluator | backend/main.py | POST /api/eval/conversations and POST /api/eval/conversations/{id}/messages. Exact schemas tested with flag on and off. Deploy with EVAL_ENABLED=true for authorized evaluation |
| Submission | Private GitHub checkpoint | Keep private through review. Public visibility and production deployment require separate approval |

For the walkthrough, inspect an incorrect booking in the timeline, pause automation, verify the TMS state and explain the correction path to operations. Never create a second booking just to clear uncertainty. Week-one rollout indicators are in discovery.
