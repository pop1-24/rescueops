# Pilot replay results · 27 December 2026

Development data was used for both diagnosis and re-evaluation. These results measure the local deterministic fallback, with no successful model completions. They cannot predict hidden evaluator or production performance.

The initial ten-case smoke run requested gpt-4.1-mini. One eligible call returned HTTP 429. A separate synthetic diagnostic confirmed credit_balance_exhausted. Ten cases completed through fallback (9 outcome matches, 8 strict). No successful token usage, model price measurement or cost per resolution is available.

## Full offline runs

Each run scored all 300 cases from the supplied sample. The fake clock began Monday 21 December 2026 at 10:00 IST, allowing both supplied retry offsets without a Sunday. Five concurrent workers each used isolated temporary SQLite data, synthetic shipment metadata, the real engine, and HTTPX MockTransport for TMS. No replay writes reached the sandbox. Gold was compared only by the scorer after sequential customer turns. Language preference came from metadata. This does not test cold-start language inference.

| Run | Outcome | Strict |
|---|---:|---:|
| Baseline | 282/300 (94.00%) | 266/300 (88.67%) |
| Final | 296/300 (98.67%) | 296/300 (98.67%) |

Baseline errors included colloquial abuse, sports questions with relative dates and landmark parsing. Changes expanded generic intent cues, stripped location postpositions and preserved existing landmarks when a customer corrected only a PIN. Four English abuse cases include the word STOP and were classified as opt-outs instead of polite closures. The global rule takes priority. These remain scored as failures and include four additional opt-out writes relative to gold.

Strict checks require the expected outcome, write sequence, relevant parameters and reply or silence checks. The scorer checks for selected unsupported promise patterns. It does not judge every sentence for meaning or translation quality. There were zero pattern hits, zero duplicate writes and 296 matching write sequences. No integration errors. 21/300 escalated (7%). All 21 silence cases received one reminder then operations escalation. All 15 labeled STOP cases acknowledged once, suppressed a follow-up and wrote opt-out.

| Final group | Outcome and strict matches |
|---|---:|
| English | 90/94 |
| Hinglish | 88/88 |
| Hindi | 69/69 |
| Tamil | 49/49 |
| Customer unreachable | 97/101 |
| Address issue | 70/70 |
| Customer refused | 45/45 |
| Future delivery requested | 47/47 |
| COD not ready | 37/37 |

Outcome buckets were retry 97/97, address 55/55, prepaid 31/31, RTO 26/26, opt-out 15/15, silence 21/21, redirect 18/18, no promise 17/17 and polite closure 16/20. Date and slot each matched 97/97. Line, city, landmark and PIN each matched 55/55. All 11 malformed PINs were rejected before writing. The fake endpoint accepts all syntactically valid PINs. Real unserviceable PIN handling is tested separately.

Final replay wall time per case averaged 287.38 ms, p50 272.87 ms, p95 497.61 ms and p99 613.35 ms. This includes isolated local database setup and teardown, excludes queue wait and uses simulated reminder time. It is not live inference or network latency. The engine skipped 56 eligible provider calls in offline mode. Of 209 matching operational writes including RTO, none prove delivery.

Separate live verification used fresh synthetic shipments, the operator UI and actual development TMS. Independent shipment reads confirmed the requested date and slot and opt-out flag. Operator replies reached the simulator and automation stayed silent after takeover.
