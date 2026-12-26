# Phase3A Git checkpoints

Local branch feat/backend-release; no push or merge. Evidence: evidence/phase3a/git-checkpoints.json.

1. Base6754fbaa32c168d4b216d61741ccdd0c77ae6722.
2. d360db65c2190abb4131aa84cf19d5dbe11fd9bb — `chore(backend): checkpoint accepted release phases 1-2B`.
3. 805e986a9eea0f3f6ce5f611d79e733e9a59faf0 — `feat(security): implement authentication, authorization and security lifecycle`.

The first commit was built from the preserved pre-Phase3 archive bytes, not the mixed worktree. Its103 changed paths are enumerated with the second commit's separate inventory. The proposal had113 candidates, of which10 were unchanged relative to base and therefore did not enter the changed-file diff.

An isolated GIT_INDEX_FILE, git hash-object/update-index/write-tree/commit-tree and an atomic branch update were used. Original index was preserved privately. Current index was synchronized to the new HEAD without checkout/reset or worktree writes. Every preexisting file's byte hash was verified unchanged afterward, including the modified tracked runtime database, which remains unstaged.

The resulting second tree contains769 files. This is not a claim that the tree contains only changed backend files: unchanged frontend, baseline datasets, BM25 files and the tracked demo database are inherited from main. Their paths are explicitly listed as inherited exclusions in the evidence. No changes to those files were included in either checkpoint. Source-only secret scanning covered both complete resulting trees for known live staging secrets, private-key markers and inline remote database credentials; public placeholder URLs were classified separately. This is bounded scanning, not proof of absence of all possible historical secrets.

Private env files, archives, dumps, raw diagnostics, model/dataset additions and research environments are excluded from new commit changes. Public example configuration is reviewed separately from credential-bearing configuration. No current Phase3 changes were discarded. Phase3A corrections, runners and new reports remain reviewable in the working tree rather than being silently included in the already accepted Phase3 checkpoint.
