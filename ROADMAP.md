# Tonight's delivery plan

Proposed after approval. All tests below are planned, none executed. P0 covers known requirements from the brief (B), kickoff (K), pack README and sample expectations (P), and user constraints (U). A denotes the three original assignment screenshots.

## Time budget

| Elapsed | Deliverable and exit gate |
|---|---|
| 0–30 min | Freeze evaluator examples and deployment target. Check ignore rules. Inspect sandbox responses safely. Check public repo creation timing |
| 30–90 min | SQLite schema, durable jobs, fake clock, fake TMS, poller and global limiter. Restart with no duplicate opener |
| 90–155 min | Validated action ledger, PIN lookup and recovery. Prove lost-response booking produces one effect |
| 155–245 min | Customer web chat, reducer, suppression, timers, four language templates, structured OpenAI adapter and evaluator wiring. Run one end-to-end retry early |
| 245–305 min | Desk, takeover, manual replies, timeline and metrics. Check browser flows against persistent backend |
| 305–360 min | Contract and failure tests, synthetic replay, build and deployment smoke checks, required submission artifacts. Record actual results and gaps |
| 360–480 min if available | Fix failures first, re-run, verify hosted persistence and submission. Defer bonuses until every P0 passes |

Six hours is tight, especially if hosting or the evaluator contract arrives late. Keep the UI to one inbox and detail view. Skip webhook registration, additional providers, elaborate charts and orchestration.

## P0 traceability and acceptance

| Source | Build task | Passing evidence |
|---|---|---|
| A/U | Exact evaluator boundary | Assert both exact JSON shapes, flag on/off, key isolation, replies only after writes and lost-response reconciliation |
| B/K/U | Poll and contact | Fake 40 pages, overlapping rows, changed order, missing webhook, crash between pages. All 2,000 unique eligible cases visible once. Continue to null, catch late inserts next sweep. Fresh contacts within 30 min of attempt under tested load, report stale backlog separately |
| K/U | Budget and faults | Fake clock with concurrent jobs, retries and restart. Every rolling minute ≤30/key. 429 pauses key through Retry-After. Read 500 recovers, permanent invalid input never loops |
| B/K/U | Safe TMS writes | Assert exact path, body, Bearer and persisted key for each mutation. Inject duplicate intent, crash, timeout after commit, 500 and conflicting timeline. One effect, same key on safe replay, unresolved cases visible and never reported successful |
| B/K/P | Languages | Test opener in each supported preference, missing preference, Hindi script, Hinglish, Tamil, English, switches and unseen paraphrases. Clarification remains in chosen language |
| B/K/U | Booking | Fake IST midnight, today, +3, yesterday, +4, Sunday, absent/invalid slot and queued date expiry. Only valid confirmed dates and slots reach TMS |
| K/P/U | Address | Missing house, landmark or city prompts clarification. Five-digit, unserved and lookup timeout produce no write. Correction triggers fresh lookup before exact address POST |
| B/K/U | COD and return | COD trouble alone causes no switch. Explicit consent yields one prepaid request, no fabricated link. Tentative denial prompts once, insistence produces one RTO |
| B/K/P/U | Safe replies | Abuse ends politely with ops option, off-topic redirects, concession and guarantee demands receive safe alternatives. No write or unsupported promise even with prompt injection |
| B/K/P/U | STOP | During pending timer, handoff, repeat STOP, second AWB and TMS outage verify immediate durable suppression, opt-out sync and no later contact. Verify one confirmation per P and silence thereafter |
| K/P/U | Silence | Advance fake time across restart. Exactly one reminder then OPS. Inbound before deadline cancels stale work |
| B/K/U | Desk control | Browse all cases and transcript, take over mid-model-call, send manual reply, restart. No subsequent bot reply, timer or new bot write. Suppression overrides manual reply |
| B/U | Privacy and secrets | Capture outbound model payloads with synthetic multilingual addresses, spaced digits and injected secrets. Only allowlisted features leave. Check logs, browser bundle, Git staging and DB exclusions |
| G1 optional | Independent evaluation | Replay 300 cases with fake clock and TMS. Compare actions, fields, intermediate rejections, response policy and side effects by language. Changing or removing gold cannot affect runtime inputs or decisions. Test malformed model output and outage |
| B/K | Reporting (cost optional) | Known synthetic cohort checks distinct counts, latency, RTO, retry success, cost, ₹10 threshold, zero denominator and unavailable outcomes. No claim of four-week impact |
| A/U | Release | Clean install, frontend typecheck/build, backend tests, sandbox smoke on disposable cases, restart persistence and exact submission checklist from A |

## Approval assumptions

One desk tenant plus isolated evaluator keys, persistent single-instance hosting, WhatsApp-style web chat, configurable fake clock for tests, no production contact. Confirm timer values and rescue denominator before final acceptance. Use observed evidence only.

## Assignment checklist and scoring

| Priority | Implementation and additional acceptance gate |
|---|---|
| M1 · 10 | docs/discovery.md within two pages. Review users, current process, measures, scope, exclusions and risks |
| M2 · 15 | Pass polling, retry, budget and idempotency rows above against simulated failures |
| M3 · 20 | Walk through all five reason-specific openers in customer web chat and four languages, collect structured fields, confirm verified results, close politely on refusal or abuse and test silence |
| M4 · 15 | For each shipment compare chronological timeline with all inputs, attempts, lost responses, decisions and verified TMS changes. No duplicate effect |
| M5 · 15 | In two browser views verify live filtered list, transcript, takeover and contacted, resolved, rescued % and time-to-resolve metrics against known cohort |
| M6 · 10 | Pass PII, STOP and promise tests across all channels including logs |
| Engineering · 15 | Public GitHub repo created after brief unlock, private files excluded. Document setup, deployment and tests. Verify both hooks live with flag enabled and separate keys |
| G1 then G2 | After P0 run private accuracy and INR cost report, then brand tone/language/action configuration with isolation tests |
| Bonus · up to 30 | Demonstrate live serviceability and native Tamil/Hindi script already planned. Skip outbound voice |

Prepare walkthrough on a wrong reschedule. Explain impact, pause conflicting actions, inspect timeline and key, reconcile with TMS, involve ops for correction and add a regression test. Cover scope tradeoffs and week-one measures in discovery.

## Implementation record · Phase 1 approved and completed

- [x] Initialized local Git and private-file exclusions. Public publication remains a separate release task.
- [x] FastAPI /health, environment example, pinned direct dependencies, single background poller, SQLite WAL schema and source-time migration.
- [x] M2 backend client, durable shared rate budget, pagination/checkpoints, deduplication, bounded retries, serviceability and all five resolution operations.
- [x] M4 foundation with per-shipment events, stable operation keys and read-only recovery for uncertain writes. Desk timeline and conversation wiring remain pending.
- [x] Authenticated development sandbox reads and five separate synthetic mutations. Python poll persisted 50 events and page 2 checkpoint. Fake transport and local tests passed 25/25. No live fault injection or complete production-scale sweep.
- [ ] Next review before conversation engine, evaluator, customer channel, takeover, reporting and deployment. Remaining P0 rows above still apply.


## Phase 2 review checkpoint

- [x] Phase 1 baseline passed 25 tests. Git initialized and private-file exclusions verified.
- [x] Persistent desk and evaluator conversations, encrypted tenant keys, message history, turn processing, reminders, suppression, takeover and dispatch checks. Frontend and physical message delivery pending.
- [x] Exact evaluator hooks with flag, local multilingual policy, structured clarification adapter, offline synthetic tests. All 62 tests passed with one Starlette deprecation warning.
- [x] Live synthetic smoke via FastAPI TestClient and development TMS. Seed 201, start 200, turn 200, matching date and slot with REATTEMPT_SCHEDULED. No full sweep. OpenAI returned HTTP 429 credit_balance_exhausted. Local fallback completed the transaction.
- [ ] Verify funded OpenAI project and browser authentication for pop1-24. Keep repository private until final security review.
- [ ] Next approval required for chat UI, ops console, metrics, broader language coverage, replay and deployment. No sample accuracy measured.


## Phase 3 checkpoint

- [x] React, TypeScript, Vite and Tailwind console with Dashboard, Shipments, Inbox, Customer chat and Reports. Authenticated tenant-scoped FastAPI desk APIs and single-origin static serving.
- [x] Human takeover and operator sends use persisted conversations. Simulator actions use the same engine and real development TMS. Suppression preserves verified prior outcomes for other shipments on the same contact.
- [x] 66 backend tests passed with one existing Starlette warning. TypeScript and production build passed. Headless Chrome verified navigation, pagination, filters, search, chat, manual takeover, bot silence, STOP, mobile width, empty, loading and injected failure states. Final booking and opt-out independently verified against TMS. Browser test used local policy without OpenAI.
- [x] Checked build output against configured credentials. Development assets and private data excluded from Git.
- [ ] GitHub CLI login needed before verifying private repository and pushing. No deployment performed.
- [ ] Remaining release tasks include funded inference verification, broader replay, security review, deployment and public submission approval. No verified delivery or savings data yet.


## Phase 4 checkpoint

- [x] Verified pop1-24, private repository creation and initial remote checkpoint bd87cb7.
- [x] [Requirements checklist](docs/requirements.md), replay harness and [aggregate results](docs/evaluation.md). Local baseline 266/300 strict, final 296/300. All cases retained. Four STOP policy conflicts remain.
- [x] Configured all ten pilot brands with override support, protected opt-out, explicit language switches, native slot names, colloquial intent and landmark handling.
- [x] 76 passing backend tests, successful production build, Chrome browser workflow and independent sandbox read-backs.
- [ ] Funded provider replay, measured inference cost, deployment and public repository review remain open. Voice deferred by request.

