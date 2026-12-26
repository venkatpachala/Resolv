# PR8 detached inspection and proposed merge resolution

Verified head: c8be4209f00fad31cf5904b1ff4e399b04e779b2; live main: 6754fbaa32c168d4b216d61741ccdd0c77ae6722. GitHub says conflicting. SHA has not changed.

The suggested ../D2C-design-pr8 directory and existing phase0-named alternatives contain empty .git placeholders, not usable worktrees. Preserved them. Main .git has invalid zero-byte refs/audit/phase0/*; fetch fails with bad object refs/audit/phase0/main. Preserved these too. To avoid repairing unrelated Git state, cloned an independent bare mirror into /home/venkat/projects/D2C-phase0-audit-mirror.git, fetched PR8 into that mirror, and used detached worktrees:

- /home/venkat/projects/D2C-phase0-design-final at PR head, clean.
- /home/venkat/projects/D2C-phase0-conflict-final at main, isolated uncommitted merge proposal.

Executed `git merge --no-commit --no-ff <PR8 SHA>` only in conflict worktree. Exactly one unmerged file: README.md. The conflict is main's `# Resolv — AI Customer Support` heading versus PR8's live landing link plus old centered D2C heading. All design documents merged automatically.

Proposed resolution preserves main heading and Pritam's landing link:

```
# Resolv — AI Customer Support

**Live landing page:** https://resolv-landing-xi.vercel.app
```

All remaining README content, contributor attribution and product design files retained. No squash, cherry-pick, commit, push, PR update or merge into main executed. Stage only inside isolated merge worktree to test resolution. Proposed resulting README delta: evidence/pr8-readme-proposed.patch. This patch is relative to main and is not the entire PR8 diff.

`git diff --cached --check` reports existing PR8 trailing whitespace at docs/product-design/v3/components/chat.html:114; left unchanged rather than editing contributor design during audit. Combined staged merge has 487 changed files, 10129 insertions and 7 deletions. Needs owner-approved integration and contributor whitespace fix before final merge.

Design acquisition evidence: 206 individual HTML screen files (36 shopper, 118 brand owner, 52 ops as PR description); three build.py generators inspected; DOCX documents extracted to evidence/*-workflows.txt. Raw screen HTML and SHA256 inventory preserved in evidence/v3-screen-inventory.json. Shopper not-covered PNG visually inspected; no claim that all 206 PNGs were individually reviewed. V3 visual choices supersede old citation-chip and color specifications; backend evidence remains mandatory. Wireframes and embedded example metrics do not establish implemented behavior or current quality.
