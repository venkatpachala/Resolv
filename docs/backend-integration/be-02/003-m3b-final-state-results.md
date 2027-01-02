# M3-B authorized final-state verification — completed

Status: **PASSED; presented for final owner acceptance, not accepted yet**.
Implementation **3140a5f73f292be0f3b2402e6f0846386d835468**; approved plan at
 documentation commit `ce1fe8ae2bdd9e0803da116e956b508e0202095f`.

The owner explicitly authorized the [read-only final-state plan](003-m3b-final-state-verification-plan.md).
No one-shot migration, binding, lifecycle, negative or tamper stage was rerun.
No worker login was attempted. This is final observation, not additional unique
pytest coverage and not production/session-manager qualification.

## Execution, authentication and safeguards

- New administrative attestation generated and validated at **2027-01-01T17:43:09.838360+00:00**.
- Final inspection ran **2027-01-01T17:45:11.054481+00:00 →
  2027-01-01T17:45:16.248590+00:00**, sequentially across the two pilot databases.
- Every operator observation matched postgres current/session user, exact database,
  **port 55433**, **system identifier 7725449361572733740**, and read-only mode.
- The existing root-owned capsule's manifest/dependency/import checks ran first.
  Its unchanged collector was called on an explicitly READ ONLY connection;
  neither capsule files nor collection/validation contracts were modified.
- Operator snapshots used default_transaction_read_only=on, REPEATABLE READ
  READ ONLY, bounded 20s statements/2s locks/30s transactions, then ROLLBACK.
- Existing independent backend identity certification was reused for all four
  venkat verifier connections. Its PID/nonce SELECT ran through a diagnostic-only
  transport that enforced real pinned READ ONLY operator transactions. Only that
  exact SELECT shape was admitted; no fake catalogs, proof results or source
  changes. Private proof records remain with the raw evidence.
- Both independently authenticated venkat connections per database had
  current_user=session_user=venkat, transaction_read_only=on, NOSUPERUSER and
  NOBYPASSRLS. The schema verifier's separate connection received the same
  read-only engine defaults and certification hook as the standalone verifier.
- All observer transactions ended in ROLLBACK. Four operator snapshots and the
  attestation explicitly recorded rollback completion. Each venkat engine recorded
  two SQLAlchemy rollback events. Commit guards recorded **zero attempts**.
- No source text, PDFs, chunks_json, vector values, canonical payloads, auth
  records or password hashes were read. Row observations were limited to bounded
  aggregate counts on the 14 reviewed knowledge tables and registry audit fields.

Fresh attestation validated the exact **10 HBA rules**, **21 private/worker roles**
(three private roles plus eighteen synthetic identities) and **90 role/database
privilege entries**. Administrative reads do not substitute for worker RLS tests;
those remain the previously owner-executed stage evidence.

## Exact final migration and verifier results

Both servers reported PostgreSQL **18.7 (Ubuntu 18.7-0ubuntu0.26.04.1)**.
Pgvector **0.8.1 in public** and zero large objects were observed in both.
Both ledgers contained exactly the following supported ordered revisions:

- `001_pilot`
- `002_conversation_provenance`
- `003_integrity_and_documents`
- `004_security_lifecycle`
- `005_owner_identity`
- `006_knowledge_infrastructure`
- `007_knowledge_processing_ownership`
- `008_knowledge_worker_security`

| Database | Ledger | `verify_schema(...008)` | Standalone `verify_worker_security` | Before/after logical state |
|---|---|---|---|---|
| `resolv_be02_m3_fresh` | 001–008 exact | Passed | Passed | Identical |
| `resolv_be02_m3_upgrade` | 001–008 exact | Passed | Passed | Identical |

The verifiers checked actual catalogs, including preserved historical schema,
native registry attributes/FKs, exact policy families, role/column/routine/default
privileges, helper and guard security/ownership/definitions and trigger metadata.
No assertion was removed or changed. CHECK-expression and exhaustive index-drift
limitations remain as previously documented; a pass does not erase those limits.

## Final registry and credential-state observations

| Fresh fixture login | Tenant/generation | Registry state | LOGIN flag |
|---|---|---|---|
| `resolv_m3f_a1` | A / 1 | Revoked tombstone retained | true |
| `resolv_m3f_a2` | A / 2 | Revoked tombstone retained | true |
| `resolv_m3f_a3` | A / 3 | Revoked tombstone retained | true |
| `resolv_m3f_a4` | A / 4 | Revoked tombstone retained | false |
| `resolv_m3f_b1` | B / 1 | Active binding retained | true |

Tenant labels A/B refer only to the existing synthetic m3-tenant-a/b fixtures.
The upgrade registry was **empty**, as expected from its upgrade-only path.
All nine upgrade worker identities remain NOLOGIN. The fresh unbound login is
LOGIN-capable but has no registry binding. No credential value was accessed.

OID/name associations, immutable home database prefixes, contiguous generation
chains and predecessor OIDs matched. Role expiry equaled stored binding expiry.
All four revoked rows retained terminal timestamps, venkat revocation identity
and rotation_complete reason; no duplicate generations or overlap violations.
At observation time B1's stored expiry was still in the future. These are
point-in-time observations, not an extension of credential validity.

LOGIN and binding revocation are separate controls: A1–A3 remain LOGIN-capable
but revoked, while A4 is also NOLOGIN after the qualified termination barrier.
No role was reactivated, expiry extended, tombstone removed or generation reused.
This observation made no fresh A1 authentication/scope attempt; the previously
post-revocation deselected A1 visibility case remains documented honestly.

## Effective privileges and RLS

For each database the observer captured and checked:

- **570 relation-principal rows**, with no worker table-wide privilege.
- **2,030 protected column-principal rows**, granting SELECT only for the exact
  reviewed metadata projection, with write/reference/grant-option denials.
- **220 routine-principal rows**, allowing the private scope helper and denying
  guard/large-object capabilities, including `lo_creat`.
- **20 schema-principal rows**, with no worker schema CREATE.

These counts cover the reader plus nine home-database logins. The existing
verifier additionally checks the full effective column privilege/grant-option,
sequence, ownership-inheritance and default-ACL requirements. Exact ENABLE/FORCE
RLS and original+restrictive policy inventory passed on all fourteen relations.
The operator's aggregate counts observed the existing synthetic fixture graphs;
no count or record was changed. Such fixture state is not worker execution.

## Preservation and evidence hashes

Each database's complete captured logical state compared equal before and after
its observation window. The comparison includes migration ledger, namespace,
relation/column/routine/constraint/index/trigger/policy metadata and ACLs, registry
rows, role flags/memberships, extension state and bounded tenant aggregate counts.
The snapshot excludes only observation envelope timestamps and backend proofs.
No cross-database atomic-snapshot or physical WAL/statistics equality is claimed.

For each row below the before and after canonical SHA256 are identical:

| Database | Logical-state SHA256, before = after |
|---|---|
| `resolv_be02_m3_fresh` | `ddf5acf9f25cfc2c656294033f074ba2265ce277ed014cd00c4ebc0fc6a30d6b` |
| `resolv_be02_m3_upgrade` | `9b6cc9d1a39dec06bc0c75fe7f77d1da1612c5b862a455bacd1a55745db46ccb` |

Raw envelopes have different file hashes because observation timestamps differ.
They and the fresh attestation remain outside Git in the new private directory:

`~/.local/state/resolv-m3b-diagnostics/final-state.9ahboxe4/`

Every raw file is mode 0600, under a mode-0700 directory. No raw report, credential,
attestation or diagnostic runner is committed. The derived index records hashes:

| Private file | Bytes | SHA256 |
|---|---:|---|
| `administrative-attestation.json` | 23356 | `d70ed825158faaf0d8db2304acb0d840af6c57517bd4d831b91324f784a08575` |
| `attestation-execution.json` | 348 | `53e2240b50d1135348b3dbee49d9ad238ccef38c34687f30e24dc6bf19f32dcd` |
| `execution-context.json` | 326 | `576d52733d6b4d5e4c32070c0a2f5f0da5a3c637ef7bd93b49488a2240622b1e` |
| `inspection-result.json` | 6348 | `0d828ea4883e5aa005132bd7c0712196d0493973a943200a8fbb6a6216e7634a` |
| `inspection-start.json` | 366 | `f51a8ccd152f320e104841dd5784b7dc748348c7130a03f5dfca43a3bf247277` |
| `resolv_be02_m3_fresh-after.json` | 1709179 | `0be9a984f177e85539adab0660f8683311a22dfe7e817058bc6ca1eea6404817` |
| `resolv_be02_m3_fresh-before.json` | 1709179 | `d6dcead843b68449b5ed87be8ea34cf2f907fc0b28aa2ee0beff7a092d4e19a6` |
| `resolv_be02_m3_upgrade-after.json` | 1705596 | `dd037bc8fcf5279e1fbf1a27f86726d4be38e9c4df594daa0fc24030f2f41ad1` |
| `resolv_be02_m3_upgrade-before.json` | 1705596 | `fae2427d78914ffdedd88c6f816afb1c8c837a9f19ec9d8c7a4b64cea87a418c` |

## Closure decision and retained limitations

The authorized final-state plan passed without a discrepancy or remediation.
The [completed qualification report](003-m3b-final-qualification.md) now includes
this observation. Its **83-case reconciliation remains unchanged**: 81 unique
logged passes, one owner-reported fresh case without a saved transcript, one
superseded original upgrade case. These read-only verifier calls add no unique
pytest cases. The earlier 1,556-pass offline result is not relabeled as rerun here.

Final owner acceptance is still **pending** in the
[draft acceptance record](003-m3b-owner-acceptance-draft.md). This pass enables no
worker, payload/provider access, job mutation, readiness, purge, activation,
production deployment or M3-C implementation. Historical failures, all accepted
commits, both pilot databases, credentials, fixtures and tombstones are preserved.
