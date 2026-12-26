---
language: en
license: cdla-sharing-1.0
task_categories: [text-classification]
tags: [research, synthetic, ecommerce]
---
# Resolv Edge historical V1/V2 training and shared validation data

Private initial reproduction distribution. V1 training has 1,000 records; V2 has 1,400 (the first 1,000 preserve V1); shared validation has 150. The existing 200-example held-out test, annotation/review CSVs, private ledgers, customer logs, and internal product data are excluded. Historical manifests still describe and hash the withheld test split; this does not mean its content is distributed.

Each SFT row contains a system/user prompt and assistant completion with the eight-field supervisor target. Metadata supplies stable IDs, source, scenario family, historical review tag and normalized input digest. The JSON schemas are in `annotation-schema.json`. Request/target validity is structural/context qualification, not independent semantic correctness.

V1 comprises 400 selected/remapped Bitext inputs and 600 authored synthetic contextual inputs. V2 adds 400 targeted authored synthetic inputs. Bitext source: `bitext/Bitext-customer-support-llm-chatbot-training-dataset`, pinned revision `430d1a89bd93bd1fa23c16f29dd53e73f0087443`; that upstream dataset describes hybrid synthetic construction. Source instructions were selected and targets mapped to this supervisor contract. Resolv-authored additions are distributed under the same CDLA-Sharing-1.0 terms; retain the included license and attribution notices.

Historical `human_reviewed` tags (400 V1, 800 V2 training) are metadata claims, not independently verified reviewer provenance. Draft/review targets were unchanged; reviewer identity/timestamps/adjudication are not established. Validation labels remain synthetic drafts. Do not promote a status because a schema check passes. Original historical files remain unchanged.

## Integrity and reproduction

This is the separately versioned `v2-release1-notice` derivative. Each JSONL record has a prominent `release_notice` added to satisfy attribution/modification-notice requirements. Original prompt, target and metadata values are unchanged; `release-lineage.json` binds original and derived hashes and records payload equivalence. The active manifests and `SHA256SUMS.txt` bind the actual release bytes. Original manifests are retained under `historical/sft_v1/` and `historical/sft_v2/` and may reference deliberately excluded annotation/test files. Historical training hashes: V1 `9f300b88fc61cc518dc863cecd177162951c753527af3211dced6df823596176`; V2 `ade9b3d9c6f4bd6682f0e652cda5f5c450d7f8c9488f76588dfc7ebf5dcb2ea2`; shared validation `c1696acbe7145995869ff6cb4cfbd4fa3f9888ca214ed3e05450e4a23482ee1d`. These are not the derivative file hashes.

Private hosting controls initial access only. It does not impose an NDA or override recipients' CDLA rights, including redistribution. The owner's no-public-upload instruction limits this release operation; it is not an additional dataset license restriction.

```bash
resolv-edge verify --directory ./data --manifest ./data/manifest.json
resolv-edge benchmark --backend adapter --adapter ./model --dataset ./data/sft_v2/validation.jsonl --output ./runs/validation
```

These are development/research data, not representative real-world incidence estimates. Validation reuse, synthetic templates, uncertain gold labels, singleton scenario-group naming and unestablished independent adjudication limit inference from their scores. The artifact release does not certify production safety. No V3 records or new held-out evaluations are included.
