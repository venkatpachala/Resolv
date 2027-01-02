# Repository hygiene follow-up — historical tracked SQLite database

Recorded separately from M3-B publication and M3-C implementation, 2027-01-01.

`data/d2c_agent.db` is a historical tracked SQLite file, 753,664 bytes, Git blob
`031ecfbf1a616fbfd56fd76ddd5568058bc35c1f`. At publication preflight the identical
blob was present on local HEAD, origin/main and the remote integration branch.
It was not introduced or modified by any of the sixteen published M3-B commits.
Its contents were not opened, classified or qualified during this audit.

Status: **owner follow-up required; no removal or history rewrite authorized**.
Do not infer absence of private data from a path/blob comparison. A separately
scoped owner review should establish provenance, contents, active references and
whether replacement by a reproducible fixture is appropriate. Any decision on
historical removal, credential response or rewriting remote history must be
explicitly reviewed first; this record does not authorize those operations.

The current operation preserves the file, all other original worktrees, owner
diagnostics, private qualification evidence and existing databases. This tracked
file must not be described as a newly published disposable qualification DB.
