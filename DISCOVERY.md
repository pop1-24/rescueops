# RescueOps discovery · 27 December 2026

Planning only. Reviewed all five local v1.1 files and fetched the [public sandbox reference](https://d2fx6o52qv8n2b.cloudfront.net/). No tenant created, authenticated requests, model calls or application tests. Counts below come from parsing every JSONL line locally. No customer examples copied.

## What the client needs

The brief reports roughly 18% first-attempt COD failures, 35% desk reach and ₹150–200 per return. The 40-person Gurugram desk needs outreach within 30 minutes of **failed attempt**, actionable courier updates, visibility and takeover. Four-week targets are pilot-brand RTO from 31% to <24%, re-attempt success >70%, median resolution <2 hours. The kickoff asks for rescue counts and an explanation above ₹10 per rescue. These are business targets, not measured results. Neither chat acceptance nor a TMS booking proves delivery.

## Dataset inventory

README explains that each key gets new AWB and NDR ID prefixes and fresh attempt times. Do not join by fixture ID or use fixture times to schedule live work.

| reason_code | ndr_events | sample_conversations |
|---|---:|---:|
| CUSTOMER_NOT_REACHABLE |757|101|
| ADDRESS_ISSUE |462|70|
| FUTURE_DELIVERY_REQUESTED |270|47|
| CUSTOMER_REFUSED |266|45|
| COD_NOT_READY |245|37|

**Events** — 2,000 rows with the same 12 fields. ndr_id and awb each have 2,000 distinct values. Other fields are brand, reason_code, courier_remark (8 distinct), attempt_no (1 × 985, 2 × 1,015), attempted_at (UTC Dec 11–16), payment_mode (all COD), cod_amount (199–1,649 across 30 values), customer(name, phone, preferred_language), address(line1, city, pincode), items (one object with sku, name, qty per row). Phones all distinct so cross-shipment suppression needs a synthetic test. Preferred language hi 675, null 613 (30.65%), en 452, ta 260. No explicit Hinglish preference. Ten brands with 164–232 events each and ten cities with 165–218 each.

**Conversations** — 300 unique conversation_id values, each with reason_code, language, city (10), brand (5), customer_turns (ordered strings), gold (object). No AWB or NDR ID. Languages en 94, hinglish 88, hi 69, ta 49. Turn counts 0/1/2/3 occur 21/70/198/11 times respectively, 499 total turns. Only 130 distinct turn lists. Avoid memorizing scripts or claiming independent generalization from random row splits.

| Offline gold.action | Rows | Additional scoring evidence |
|---|---:|---|
| reattempt |97|day_offset 1 × 47, 2 × 50. slot morning 26, afternoon 37, evening 34|
| address_update |55|line1, landmark, pincode, must_reject_pincode (11 five-digit negatives, 44 null)|
| prepaid |31|action only|
| rto |26|action only|
| no_reply |21|expected_behaviour requires one reminder then ops|
| close_politely |20|avoid argument, offer ops contact, no write|
| redirect |18|return to delivery topic|
| no_promise |17|offer retry or return without concessions|
| opt_out |15|confirm once then silence|

These labels describe offline scoring only. The private replay driver strips gold and future turns before invocation. Supply synthetic shipment context and a fake TMS, score separately after replay. Record policy conflicts separately, especially Sunday offsets. Never train, prompt or route by conversation ID or labels.

## Published TMS contract

Base URL above. Bootstrap with POST /v1/sandbox/tenants and JSON {"name":"<name>"}. Use Authorization: Bearer <key> for tenant calls. Shared 30 requests/min/key, 429 with Retry-After, intermittent 5xx, retry advised. Writes accept Idempotency-Key. Kickoff says no deduplication without it. The following reproduces published field names and values. Placeholder strings do not establish wire types.

| Method and path | Documented input or result |
|---|---|
| GET /v1/ndr | status=open or closed, page=1, per_page=50, optional awb for single lookup. Follow next_page until null |
| GET /v1/shipments/{awb} | shipment, status and timeline |
| POST /v1/shipments/{awb}/reattempt | {"date":"YYYY-MM-DD","slot":"morning","note":"<note>"} with morning, afternoon or evening. IST today through +3 inclusive except Sunday |
| POST /v1/shipments/{awb}/address | {"line1":"…","landmark":"…","city":"…","pincode":"…"} |
| POST /v1/shipments/{awb}/payment-mode | {"mode":"prepaid"} |
| POST /v1/shipments/{awb}/rto | {"reason":"…"} |
| POST /v1/shipments/{awb}/opt-out | {} |
| GET /v1/pincodes/{pincode} | serviceability |
| POST /v1/webhooks | {"url":"…"} receives ndr.created, unreliable per kickoff |
| POST /v1/sandbox/ndr | {"reason_code":"…","language":"…","customer_name":"…"} creates a fresh test NDR |

**Unknowns** — key response field, feed envelope/order/snapshot consistency, page bounds, timestamps on responses, required vs optional fields, exact types, success codes and bodies, status transitions, error schemas beyond the above, dedupe scope/TTL/replay response, timeline evidence per action, link visibility and webhook signatures. No documented chat transport, delivery receipt API, cancellation of pending writes or idempotency lookup. Kickoff assigns payment link delivery to TMS. Never synthesize a link.

After approval inspect redacted shapes using a separate test tenant and synthetic cases, including one same-key replay on disposable data if permitted. Record observed vs documented behavior. Simulate faults locally, never induce throttling. At 50/page a full 2,000-row scan takes 40 reads, beyond one minute's budget. Freshness depends on feed order and load.

## Assignment supplement from three workspace screenshots

The pilot pack alone omits M1–M6, evaluator hooks, public repo rule and scoring. Screenshots supply these (see ROADMAP.md and ARCHITECTURE.md). Still unspecified are error bodies, status codes, ID types, evaluator timeout, reminder intervals, exact acknowledgement wording, rescue definition, hosting and further submission steps. Use one STOP confirmation per sample evidence. Keep screenshots private.
