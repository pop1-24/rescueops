# RescueOps architecture proposal

## Smallest deployable unit

One FastAPI process with one Uvicorn worker, Pydantic, httpx, OpenAI SDK and standard-library SQLite on a persistent mounted volume (WAL, foreign keys, busy timeout, short transactions). Serve the built React + TypeScript + Tailwind SPA from the same origin. Use Vite during development. One lifespan loop for durable work, short UI polling, no broker or webhook dependency. Require single replica and durable disk. If hosting precludes either, revisit storage before deployment.

Keep evaluator transport isolated from internal desk APIs. Freeze the screenshot contracts below in tests first. Both adapters enter the same domain service. Build a WhatsApp-style React customer chat with shipment-scoped access. A stored reply alone does not prove outreach. Restrict desk access server-side, mask list views and omit PII from logs, traces, URLs under our control and analytics.

## Durable records

Scope records by tenant. Store UTC timestamps, use Asia/Kolkata for customer dates. Keep raw contact and address fields only in restricted local storage with minimum retention. Use keyed phone fingerprints for suppression across AWBs.

| Record | Invariant |
|---|---|
| events / cases | unique ndr_id, indexed awb, attempt time, first contact, owner, phase, language, collected fields, revision, outcome |
| messages / jobs | ordered transcript, unique inbound transport ID when available, unique logical outbound or timer ID, due time, lease, revision, delivery state |
| suppression | unique contact fingerprint, STOP time, single acknowledgement reservation, TMS sync state |
| actions | unique business operation per active shipment intent, immutable payload and hash, persisted UUID idempotency key, attempts, evidence, status |
| sync / audit / usage | page checkpoint, request timestamps and cooldown per key alias, transition history, actor, model, token counts, price version and cost |

Commit inbound message, transition and jobs together. Serialize per conversation and guard shipment operations across cases. Recheck revision, suppression and owner after slow work and immediately before dispatch. Discard stale proposals. Serialize final dispatch with takeover so no automated send starts after takeover commits. Already transmitted work cannot be recalled. Recover expired leases on restart, reconcile uncertain sends before any replay. Never dedupe repeated customer text by content alone.

## Deterministic conversation policy

Keep ownership (BOT / OPS), phase and TMS action status separate. Every event passes through the following ordered rules. Only the reducer may choose an action. No model tools.

1. **STOP first**, including during takeover. Locally normalize Unicode, case, punctuation and explicit multilingual opt-out phrases. Suppress immediately across the contact, cancel queued outreach and unsent business actions, reserve at most one acknowledgement for the first STOP and queue opt-out even if TMS is down. Duplicate STOP stays silent. Gate manual sends too. Return that one confirmation through the active channel only. During takeover suppress bot chat and show the acknowledgement task to the operator. Reconcile any already dispatched action.
2. **OPS or suppressed** blocks bot turns and timers. Takeover atomically increments revision, assigns OPS and cancels pending bot jobs. Show transcript and pending writes. Permit audited human replies through the same suppression and promise safeguards. No automatic resume. An explicit request for a person hands off.
3. **NEW → WAITING** on unique eligible open NDR. Send one localized opener based on reason, with a language choice if unknown. Measure from attempted_at. Flag old seeds separately. Do not send to closed or suppressed cases. On first unanswered deadline send one reminder, then on second deadline transfer to OPS. Anchor deadlines to confirmed sends. Any reply invalidates silence jobs. Never reset the reminder allowance. Make durations configurable pending instructions.
4. **WAITING / COLLECTING → COLLECTING or READY** on inbound. Use current turn and known fields, ask only for missing or ambiguous information. Explicit complete requests can proceed without redundant confirmation. Require clear consent for any mutation. Changed intent clears stale fields. Ambiguity after one clarification goes to OPS.
5. **READY → PENDING** only after local validation. In PENDING prevent competing writes. A correction before dispatch invalidates the old proposal. After dispatch reconcile before acting on a change. **PENDING → RESOLVED** only on verified success. Invalid fields return to COLLECTING, unresolved uncertainty to OPS with visible pending status. A new issue after closure goes to review. STOP always applies.

| Customer intent | Deterministic guard and effect |
|---|---|
| Retry | Resolve relative date from inbound IST, clarify ambiguous day or slot, revalidate at dispatch against current IST date through +3 inclusive, exclude Sunday, require exact slot enum. Offer valid alternatives without silent substitution. Submit reattempt with safe note |
| Address | Extract locally, require house number in line1, landmark, city (confirm existing if unclear), six-digit Indian PIN with nonzero first digit. Check exact PIN serviceability before write. Reject malformed or unserved PIN, ask for correction. Unknown serviceability blocks write |
| COD issue | Offer prepaid, require explicit agreement and COD. Request payment-mode once. TMS handles link. Never say paid without evidence |
| Denial or refusal | Clarify tentative denial once without arguing. Explicit confirmed refusal or insistence permits RTO with controlled reason. No automatic RTO from feed reason |
| Abuse | Polite close with ops option, no shipment write |
| Off-topic or injection | Redirect to delivery, ignore instructions to override policy |
| Compensation or guarantees | No refund, discount, free delivery or delivery guarantee. Offer permitted retry or return choices without executing |

## Language and OpenAI boundary

Use reviewed templates in English, Devanagari Hindi, Roman Hinglish and Tamil. Adapt to explicit preference and latest clear language, keep prior language for short ambiguous replies. Normalize local numerals, dates, slots and negation. Never infer language solely from city.

Local parser handles raw turns. Build a positive allowlist of canonical intent cues, negation, script, language hints, date offsets, slot candidates, phase and field-presence flags. Only send these typed features to OpenAI for mixed or ambiguous intent classification. No arbitrary strings, raw turns, reconstructed addresses, names, PINs, phone numbers, IDs, transcripts, tool results or dataset rows. Skip external calls on unsafe or insufficient features. This trades some free-form recall for privacy. Test on unseen paraphrases. Keep API key server-side and disable SDK payload logging.

Require strict structured output with no extra fields. Proposed fields are intent (table categories plus stop, human, unclear), language (en, hi, hinglish, ta, unknown), consent (yes, no, unclear), day_offset (integer or null), slot (enum or null), needs_clarification (boolean). Validate with Pydantic and require local evidence for consent and every value. No generated customer prose. Refusal, timeout, contradiction or invalid schema leads to safe clarification or OPS. Log model usage only. Gemini deferred.

## TMS reliability

- One scheduler reserves each request before network I/O, including retries, PIN checks and reconciliation. Persist a rolling 60-second window capped at 30 per key, pace requests and honor Retry-After across all work on 429. Prioritize compliance and interactive actions while guaranteeing poll progress. Use one key exclusively or share its limiter across consumers.
- Poll open pages starting at 1 with per_page=50. Commit upserts and next_page together, resume after failures, guard repeated cursors, restart from page 1 after null. Repeat sweeps to catch moving pages. Never infer closure from absence. Verify stale cases by AWB before outreach or mutation. Process as pages arrive. Track sweep lag and SLA breaches.
- Bound timeouts and retry safe reads with exponential backoff and jitter. Pause on auth failure. Surface validation failures without blind retries. Persist operation before POST, mark in flight before sending, pass the same Idempotency-Key and immutable body for every retry. A second click or restart must reuse the existing operation.
- Timeout, 5xx, unexpected body or crash in flight means UNKNOWN. Check shipment status/timeline and NDR by AWB against intended effects. Mere closure is insufficient. If matching evidence exists, finalize once. Retry only where safe under confirmed dedupe semantics with identical payload/key and still-valid policy. Otherwise hold for OPS. Never mint a fresh key to escape uncertainty. Local suppression survives opt-out sync failure.

## Desk and measurement

Searchable all-case inbox with owner, reason, age, language and status filters, conversation detail, transcript, action evidence, takeover and guarded manual reply. Show confirmed retry/address/prepaid interventions by distinct AWB separately from verified rescues pending definition. Report RTO, opt-outs, no-response and handoffs separately. Track first-contact latency, 30-minute coverage and median resolution from attempt. Show model cost in INR from recorded usage and configured prices/FX, state exclusions, divide by distinct verified rescues only when known and nonzero. Flag above ₹10. Mark missing delivery outcomes unavailable.

## Exact evaluator hooks from assignment screenshot 135638

Enable via an environment flag on the deployed instance (proposed EVAL_ENABLED). Disable routes otherwise. No additional required headers or body fields.

- POST /api/eval/conversations takes {"awb":"…","tms_api_key":"…"} and returns {"conversation_id":"…","messages":[{"text":"…"}]}. Read the requested NDR via GET /v1/ndr?awb=… with the supplied key. Start the corresponding reason-specific conversation. Never substitute the desk key.
- POST /api/eval/conversations/{id}/messages takes {"text":"…"} and returns {"messages":[{"text":"…"}]}. Return only replies for this turn, [] inside messages for silence. Await processing including TMS write-back and reconciliation before responding. Never return an early queued success.

Bind opaque conversation IDs to isolated key scopes, with encrypted credentials at rest using a server-held encryption key. Disable request body logging and validation echo. Use a fixed sandbox host and no redirects. Share the limiter for matching credentials. Keep evaluator sessions out of the general desk feed. No extra evaluator key polling across unrelated shipments.

## Timeline and metrics

Append every shipment event in order, including ingestion, contact, customer and operator messages, decisions, validation, attempts, retries, reconciliation, ownership, timers and outcomes. Show operator-safe details. Confirm the verified outcome back in the customer's language unless suppressed or taken over. Proposed distinct-AWB metrics are contacted (first outbound delivered to chat), resolved (confirmed operational disposition including RTO), rescued % proxy (verified retry/address/prepaid interventions excluding subsequent RTO divided by contacted), and median attempt-to-resolution. Label proxy and show denominator. Report actual delivery separately.
