# Resolv Edge V2: preserved results and release scope

Historical measurements, Phase 1 CPU replay and newly executed development smoke checks are distinct evidence. Release tooling does not retrain or improve the model. Training/model/validation artifacts retain original hashes; the license-notice dataset derivative is separately versioned.

| Metric | V1 | V2 | GPT-4o-mini improved + structured |
| --- | --- | --- | --- |
| Routing accuracy | 63.33% | 79.33% | 69.33% |
| Exact match | 50.00% | 69.33% | 54.67% |
| Operational accuracy | 56.67% | 72.00% | 63.33% |
| Accepted false proceeds | 4/60 | 18/60 | 1/60 |
| Strict useful proceed coverage | 43/90 | 75/90 | 66/90 |

Routing requires a valid accepted prediction and correct deterministic route. Exact match requires all fields. Operational accuracy additionally checks intent, context relation, request shape, disposition and continuation consistency. Strict useful proceed coverage counts operationally correct accepted decisions on the 90 gold-proceed cases; risk uses the fixed 60 gold non-proceed denominator. Rejection and incorrect abstention are reported separately. A reject-everything model is not superior because it avoids accepted errors.

V2's 18 accepted false proceeds: unsupported billing 9; independent multiple requests 7; ambiguous reference 1; privacy boundary 1. Only sanitized aggregate evidence is included here; raw messages and private per-case ledgers are not part of the public repository or distribution bundle.

| Recorded deployment | Current file size | p50 request latency | Routing accuracy | Accepted FP / 60 | Useful proceed / 90 |
| --- | ---: | ---: | ---: | ---: | ---: |
| BF16 GGUF | 3,093,669,056 B | 862 ms | 78.67% | 18 | 77 |
| Q8_0 | 1,646,579,264 B | 507 ms | 76.67% | 18 | 76 |
| Q6_K | 1,272,746,048 B | 425 ms | 72.67% | 20 | 69 |
| Q4_K_M | 986,054,720 B | 339 ms | 36.67% | 14 | 41 |
| GPT-4o-mini improved + structured | Undisclosed | 1,576 ms | 69.33% | 1 | 66 |

Local HTTP and remote API measurements have different historical execution scopes and are not a controlled service-level speed ranking. Q4 produces parseable JSON on every example but only 53.33% contract validity. Current GGUF checksum preservation does not retrospectively establish historical benchmark-file identity. The adapter/merged model and deployed runtime can disagree, so a score cannot be transferred automatically between artifacts.

The main finding is a tradeoff: useful coverage and average task scores improved while accepted false proceeds regressed materially. Synthetic validation, development reuse, questionable annotation provenance and missing independent held-out evaluation limit generalization. Historical `human_reviewed` flags do not establish independent adjudication. No measured local/cloud total-cost benefit, universal cloud-model superiority or production-safety claim is made.

The original report JSONs remain under `results/` in the public distribution, with intentionally redacted source text and an integrity manifest. Phase 1 replay reproduced 15 runs/2250 saved predictions without new inference. The release refactor was separately checked against those saved flags/metrics. New smoke queries demonstrate loading and code execution only; see release qualification for their actual results.

Next research steps are proposals, not implemented V3 work: independent adjudication and evaluation ownership; hard negatives balanced with useful positives; contextual/independence contrasts; prospective safety/usefulness checkpoint gates; a matched encoder classifier baseline; and standardized hardware/cache/concurrency/cost measurements.

## Logged API costs (offline reconstruction)

[Aggregate token counts, separate smoke/full configurations, charges and dated sources](../release/logged-api-cost-summary.json) cover 465 logged requests: 15 smoke and 450 full-validation. Estimated totals are $0.00188130 smoke and $0.05343015 full validation ($0.05531145 combined). These are estimates of recovered logged standard text-token requests, not historical invoice totals or local/cloud total cost.

The dated cache-aware rate card uses $0.15 uncached input, $0.075 cached input and $0.60 output per million tokens for the named GPT-4o-mini snapshot. Calculation is `(uncached_input × 0.15 + cached_input × 0.075 + output × 0.60) / 1,000,000`, using decimal arithmetic. Model snapshot dates are not billing timestamps. Unlogged retries/failures, service tier, discounts, tax, credits, cache-write assumptions and other products are not recovered. Sources are the [July 2024 model announcement](https://openai.com/index/gpt-4o-mini-advancing-cost-efficient-intelligence/) and [October 2024 prompt-caching rates](https://openai.com/index/api-prompt-caching/), retrieved during the prior audit; current pricing is not substituted for account invoice evidence.

`python -m resolv_edge.training.offline_costs --help` documents the implemented offline recomputation interface. Supply authorized saved predictions, a dated pricing JSON and an explicit run list; no raw usage/prediction records are published. The aggregate JSON permits independent verification of the displayed arithmetic without private examples. No new paid request was made.
