# M3-B local upstream synchronization record

Date: 2026-12-31. Owner authorized a new isolated integration branch, preserving accepted BE-02 history.

Original checkout: `/home/venkat/projects/D2C-backend-integration`, branch `feat/be-02-knowledge-infrastructure`. Reviewed documentation was committed there as `5aaa4781b06e2bfa46b3e9a6a24e46dbd5950276` (M2 acceptance/M3 design) and `5550612261c6f4027e383155dbfb266a0054e35a` (M3-A specification/decisions/separate acceptance). The original checkout remains at that second documentation commit, with only the preserved diagnostic untracked.

Backup ref `backup/be02-accepted-before-m3b` points to `5550612261c6f4027e383155dbfb266a0054e35a`. The accepted implementation ancestors `d2128d6`, `2c7b497` and `ee42902` remain reachable without rewriting.

New checkout: `/home/venkat/projects/D2C-be02-m3b`, branch `feat/be-02-m3b-integration`. Owner-authorized shell worktree isolation was used for the primary agent; no delegated agent or remote operation was involved. Merge commit **`3832f3634232b691cc99f001cdd93ec5325917cd`** merges reviewed origin/main **`825ad7d7ac4418d459e9f3c94b7c8bebc5dbc860`** into the accepted local history. Both parents remain ancestors. Merge was conflict-free; no frontend conflict resolution, rebase, force-update, push or main merge occurred.

Inspected all 26 changed upstream paths and the complete gateway/principal/onboarding/registration delta. No upstream change to identity sessions, tenant authorization implementation, knowledge APIs, database migrations or the migration registry was present. Authentication-relevant changes preserve the setup return target and signup/onboarding transitions; legitimate inbox/widget/frontend updates were retained unchanged. No frontend or authentication implementation changes were introduced by M3-B itself.

Origin was refetched before implementation and again at final preservation checks; main stayed at the reviewed tip. Across all 22 fetched refs, db paths and registry text contained no `008_` / `migrations_v8`. 008 was therefore used locally. Refetch/check again before any future publication/deployment; numbering is not a remote reservation.

Before introducing any M3-B code, the combined full Python run passed **913 tests, 21 explicit PostgreSQL-gated skips, 57.65 seconds**. It includes authentication, session, signup/onboarding, knowledge lifecycle, M1 and M2 regressions. The original untracked diagnostic was intentionally not copied into the new checkout; it was preserved/hash-verified rather than counted in that run. Tests used the existing frozen interpreter and temporary SQLite from conftest; no existing database or provider was accessed.

Diagnostic SHA256: `c762f2d5f3f03526017294b8d892653f177d764a70a9a1341097343668e5d636`. Preservation hashes for all preexisting original-checkout tracked files, historical migrations, developer SQLite file and diagnostic remain unchanged. New documentation commits do not change their existing file contents.

## Local commit inventory through security/tests

The later report-containing documentation commit is identified by final HEAD, not recursively embedded in this record.

```text
56b7cc67ac8968df2d552f17cd99b4d93b1a2347 test(knowledge): require exact tenant FK denial after revocation
077a717bbaf2329b35f3596ade0bdcf291600899 fix(knowledge): require denial of large-object catalog capabilities
869f8ddda5885475fad0f07d72c6b329ce6740b0 fix(knowledge): verify direct worker routine and schema privileges
96e4c715417ba97415ee467c7142614ee0fd3489 test(knowledge): qualify SQLite security revision and prepare PostgreSQL gates
8b4577dd6444467002abee3137fbd2e4d422ea84 feat(knowledge): implement read-only pilot worker security schema
3832f3634232b691cc99f001cdd93ec5325917cd merge: synchronize reviewed upstream for BE-02 M3-B
5550612261c6f4027e383155dbfb266a0054e35a docs(knowledge): record accepted M3-A security specification
5aaa4781b06e2bfa46b3e9a6a24e46dbd5950276 docs(knowledge): record M2 acceptance and reviewed M3 design
```

## Reviewed upstream commits

```text
825ad7d7ac4418d459e9f3c94b7c8bebc5dbc860 Merge pull request #35 from pritamexe2k4-cmyk/fix/setup-session-return
ec09da91e676f131930975378b4a6937f314ed6d Merge pull request #33 from pritamexe2k4-cmyk/feat/setup-golive
f84e70f9c537943de16e491eb6c92856f8432022 Merge pull request #32 from pritamexe2k4-cmyk/feat/account-session
ed450f2ddeaab077d454080c65735b8d0cdf0e51 Merge pull request #31 from pritamexe2k4-cmyk/feat/handoff-form
d7acf53037d9173e3cd7827c29734aa86825c633 Merge main into feat/handoff-form
e87a4d6de5270305f4816447af0ffd5386f1fd07 Merge pull request #34 from pritamexe2k4-cmyk/feat/resolve-confirm
c0c04dee1b9b0e668793cd46c6ee9bf8211772dc Merge pull request #30 from pritamexe2k4-cmyk/feat/inbox
f5760c65a1b6807fbd2587f51922af3a9276c78b fix(widget): only the submission that is out can clear its guard
85b552f6e1b938a0e822bb0deb80a2b86facd48f test(browser): run the policy change check with the other browser suites
d05a17a1e929908306637c54d6ffd11e3521cd9b test(browser): a live merchant with a changed policy can turn the chat off
bd1b3a172865311f9de520b969527d44e08308c1 test(setup): cover signing in again, revoked sessions, other console pages and unsafe targets
2d2e4e1602479fac41734e5e78045ca35be0ee0b test(browser): wait for the brand page to load, and cover leaving setup and finding the test key
084f455ac858e4ac1d7561ee901a44cf6fb66fa7 test(signup): cover resume, the JSON contract and reaching the test key through the console
b00367d93b99ef1d155904d51587d39d0227713f test(setup): cover the whole policy change lifecycle on a live chat
5be784f90f81b5bfa7b1051f939840d370d208dc fix(widget): keep a way back to the contact form and say what happened
49aaf12769a5236c1416b8e45a8904528f51f180 fix(console): keep the resolve question on the conversation it asked about
9dfec39a1207cb192f524b6d498348aa4dfc5a58 fix(console): keep the inbox on the conversation shown, and list its sources
29dba3558ca692b6a870b39c50ff31d513bc3bd7 fix(auth): return to the setup brand step after a session expires
fae24e711181711a9403dabe4fafa43abd0d5c6f test(postgres): expect /app after form email verification
e0642ddba629428c74a452b65098150eea35e74f feat(console): ask before resolving a conversation
59a43c836d3122e30956db9de0c97a236872783a fix(setup): say when a policy change voids the Test, keep a live chat reachable
ddc5658c21980384f0fa6ce40515910f1da31bcc fix(signup): land new merchants in setup, not the key page
b339d895fae52f2a98dbf6f7cf8f804eb8be98b2 feat(widget): contact form when a conversation goes to the team
74b723d81943658a0b9ba7dea9a059fdd1621c82 feat(console): inbox with take over, reply, resolve and reopen over the desk API
```

## Reviewed upstream file inventory

```text
M	docs/product-integration/batch1b/api-contracts.md
M	evaluation/check_postgres_phase3.py
M	gateway/owner_ui.py
M	gateway/routers/console.py
M	gateway/routers/onboarding.py
M	gateway/routers/registration.py
M	resolv/web/static/css/widget.css
M	resolv/web/static/css/workspace.css
A	resolv/web/static/js/inbox.js
M	resolv/web/static/js/setup-steps.js
M	resolv/web/static/js/widget-chat.js
A	resolv/web/static/js/widget-steps.js
M	resolv/web/templates/inbox.html
M	resolv/web/templates/setup_brand.html
M	resolv/web/templates/setup_install.html
M	resolv/web/templates/setup_test.html
M	resolv/web/templates/shopper_widget.html
M	security/principals.py
M	tests/api/test_owner_signup.py
A	tests/api/test_setup_policy_change.py
A	tests/api/test_setup_session_return.py
M	tests/browser-v3/auth.mjs
M	tests/browser-v3/onboarding.mjs
M	tests/browser-v3/package.json
A	tests/browser-v3/policy-change.mjs
M	tests/browser-v3/product.mjs
```

No hosted database, production credential, original qualification database or developer database was connected to or changed. No cluster on port 55433 was provisioned or started. See [M3-B implementation/evidence](003-m3b-implementation.md) and [owner-only provisioning proposal](003-m3b-provisioning.md).
