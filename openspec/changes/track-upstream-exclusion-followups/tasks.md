# Tasks - track-upstream-exclusion-followups

Follow-up register for the upstream-exclusion work: re-author the dependency
specifier drift scan, record the measured `cleanup scan` baseline, land the two
documents already written in `ebuild-updater`, and close six decisions with the
evidence that closed them.

## Hard constraints

- Untracked files in this overlay are not safe. An automated process wiped two
  completed change directories twice on 2026-12-12. Every document authored
  here MUST be committed immediately after review — a finished file left
  untracked is a file that can disappear before the next session sees it.
- No task may state a number it has not measured. Every figure below carries
  the command or file reference that produced it. A figure copied from a
  sibling document is cited, not restated with fresh authority.
- Do NOT create or modify any ebuild, script, test or config file. This change
  produces documents only: the code work it calls for belongs to the change it
  specifies (task 1.1) or to `ebuild-updater` (tasks 1.2, 1.3).
- Do NOT re-add an `AGENTS.md` citation to a path that does not exist. The
  PEP517 paragraph previously pointed at
  `openspec/changes/add-pep517-backend-drift-scan/`, which the tree clean
  destroyed; it now cites `scripts/audit_pep517_backend_drift.py` and this
  change instead.
- Do NOT mark a phase complete on the strength of a session transcript. A `[x]`
  needs a command output from this session or a file that exists now.
- Do NOT quote 138 as a count of `narrow-python-compat` findings. It is a
  declaration count, it is a different quantity, and the reconciliation is
  task 2.2.

## 1. Re-author the dependency specifier drift scan [docs]

- [ ] 1.1 Author `openspec/changes/add-dependency-specifier-drift-scan/` — an
  offline audit plus ratchet that diffs upstream `pyproject.toml` requirement
  specifiers against ebuild dependency atoms, with three separately ratcheted
  finding classes: dropped exclusion (`!=`), dropped or flattened upper bound
  (`<`), and extras with no recorded disposition. Model the audit on
  `scripts/audit_pep517_backend_drift.py` and the ratchet on
  `scripts/tests/patch_files_known_broken.txt` and
  `scripts/tests/prepare_known_broken.txt`. Non-goal: it validates that a
  disposition is recorded, not that the disposition is correct. [docs]

  **Verification:** `ls scripts/audit_pep517_backend_drift.py
  scripts/tests/patch_files_known_broken.txt
  scripts/tests/prepare_known_broken.txt` lists all three before authoring
  starts; the new directory carries a `.openspec.yaml` with `skip_specs: true`
  and a `schema:` value already used by another change here, matching this
  change's shape. **Negative control:** a scan that reports "no exclusions
  dropped" for a fixture line carrying `!=dev-python/ast-grep-cli-0.44.1` is
  not scanning, and one that reports clean for
  `dev-python/headroom-ai/headroom-ai-0.38.0.ebuild:51` with that exclusion
  deleted is not diffing.

- [x] 1.2 **Committed and pushed, unimplemented** — `add-specifier-fidelity`
  exists in `ebuild-updater` at
  `/storage/home/haven/projects/ebuild-updater/openspec/changes/add-specifier-fidelity/`,
  committed as `39f4948` and pushed to `origin/master` on 2026-12-14.
  It carries PEP 508 specifier sets and markers through the pyproject parse so
  the reader, the RDEPEND writer and the drift check stop silently discarding
  exclusions and upper bounds. It is the prerequisite for task 1.1: until the
  specifiers survive the parse, a drift scan has nothing to compare. [docs]

  **Verification:** `git -C /storage/home/haven/projects/ebuild-updater log
  --oneline -1 39f4948` resolves, and `openspec list` run *in that repository*
  lists `add-specifier-fidelity` with 0 of 29 tasks ticked.

- [x] 1.3 **Committed and pushed, unimplemented** —
  `fix-narrow-python-compat-justification` exists in the same repo at
  `/storage/home/haven/projects/ebuild-updater/openspec/changes/fix-narrow-python-compat-justification/`,
  committed as `af8e632` and pushed to `origin/master` on 2026-12-14.
  It stops `cleanup run` widening a `PYTHON_COMPAT` cap that in-tree dependency
  targets genuinely force, deriving the justification from tree data instead of
  rewriting every narrow range unconditionally. It is why task 2.2's 3 findings
  cannot be assumed to be defects. [docs]

  **Verification:** `git -C /storage/home/haven/projects/ebuild-updater log
  --oneline -1 af8e632` resolves, and `openspec list` run in that repository
  lists the change with 0 of 29 tasks ticked. `openspec list` run anywhere under
  `/var/db/repos/haven-overlay` resolves the overlay's own store and will not
  list it.

## 2. Record the measured `cleanup scan` baseline [scan]

- [x] 2.1 Record the scan invocation, its exit code and the six finding
  classes: rdepend-mismatch 3298 (advisory), missing-manifest 113,
  broken-maturin-ebuild 35, duplicate-upstream 32, conflicting-patch 9,
  narrow-python-compat 3. Recorded in `README.md` § Measured `cleanup scan`
  baseline. [scan]

  **Verification:** the command of record is `ebuild-updater cleanup scan
  --distdir /usr/portage-distfiles`, `rc=0`; the counts are transcribed from
  that run into the README table, six rows, no seventh class invented.

- [x] 2.2 Reconcile `narrow-python-compat`: it fired **3 times, not 138**. The
  check is profile-relative — it resolves the target set from the installed
  profile at `cleanup.py:844-845` (`_INSTALLED_TARGETS`, or
  `profile_policy.get_python_targets()` when a policy is supplied) — so 138 is
  a naive count of narrow `PYTHON_COMPAT` declarations across 37 packages, a
  different and larger quantity than findings. [scan]

  **Verification:** `README.md` § `narrow-python-compat` fired 3 times, not 138
  states both numbers and the distinction, and cites `cleanup.py:844-845` for
  the mechanism. **Negative control:** quoting 138 anywhere as a finding count
  contradicts the scan output and fails review at task 3.1.

- [x] 2.3 Record the `!`-regex defect as real but LATENT, not as a false
  finding. `_RDEPEND_ATOM_RE` opens with `^[<>=~]*` (`cleanup.py:515-517`), so
  an exclusion atom is not captured — but no false finding is produced for
  `dev-python/headroom-ai`, because the sibling
  `>=dev-python/ast-grep-cli-0.30.0` atom on the same line satisfies the
  presence check. The risk condition is an exclusion atom with **no** sibling
  positive atom. [scan]

  **Verification:** `sed -n '515,517p'` on `ebuild-updater`'s `cleanup.py`
  shows the `[<>=~]*` class; `dev-python/headroom-ai/headroom-ai-0.38.0.ebuild:51`
  shows both atoms on one line. **Negative control:** the same regex against a
  line carrying only `!=dev-python/ast-grep-cli-0.44.1` captures nothing, which
  is the latent failure stated in the README.

## 3. Review and land [docs]

- [ ] 3.1 Run `@reviewer` over `README.md`, `tasks.md`, `.openspec.yaml` and the
  re-authored `add-dependency-specifier-drift-scan` documents, with evidence
  fidelity as the review dimension: every number traceable to a command or a
  file, every `[x]` traceable to an output from this session. [docs]

  **Verification:** the review returns a verdict naming each document; a
  finding of "number with no command" or "`[x]` with no evidence" is
  actionable, and a clean verdict cites the README table and the Phase 4
  evidence column. **Negative control:** a review that accepts 138 as a finding
  count has not checked the numbers against the scan.

- [ ] 3.2 Resolve every finding the review raises, or record in the same commit
  range why it is refused. [docs]

  **Verification:** `git log --oneline` shows one commit per logical fix, and
  any refusal is recorded in the item text rather than silently dropped.

- [ ] 3.3 Commit the documents immediately after the review passes. Do not
  leave them untracked: this change exists because two completed change
  directories were wiped twice in one day. [docs]

  **Verification:** `git status --porcelain` shows no untracked file under
  `openspec/changes/track-upstream-exclusion-followups/` and no modified
  `AGENTS.md` after the commit.

## 4. Close the repository-housekeeping decisions [decision]

- [x] 4.1 `repair-may-17` deleted; its tip was `91e2afdb3`. [decision]

  **Verification:** `git log --oneline -1 91e2afdb3` →
  `chore(git): resolve merge conflicts by favoring audited repair state`; the
  branch is gone from `git branch -a`.

- [x] 4.2 `origin/add-mem0-mcp-ebuilds` deleted. [decision]

  **Verification:** `git ls-remote --heads origin` returns only
  `225cd824a115332f27354dd3dce78e3358cb62f4 refs/heads/master`. The local
  tracking ref `refs/remotes/origin/add-mem0-mcp-ebuilds` survives until
  `git remote prune origin` runs; it is not a branch on the remote.

- [x] 4.3 `origin/cleanup/golang-eclass-migration` deleted. [decision]

  **Verification:** the same `git ls-remote --heads origin` output, which lists
  no `refs/heads/cleanup/*`. The tracking ref is stale for the same reason as
  4.2.

- [x] 4.4 `origin/bugfix/hermes-cli-import-conflict` deleted earlier;
  superseded, not lost. It patched `hermes-2026.5.16.ebuild`, which is absent
  from the tree, and `app-misc/hermes/hermes-2026.9.24.ebuild:196-208` performs
  the same namespace-collision fix inline. [decision]

  **Verification:** `find . -name 'hermes-2026.5.16.ebuild'` returns nothing,
  and `sed -n '196,208p' app-misc/hermes/hermes-2026.9.24.ebuild` shows the
  `hermes_cli.py` → `hermes_cli/chat_runner.py` move and the `__getattr__`
  proxy that replaces the patch.

- [x] 4.5 Three stashes dropped. The only one with content held a real ebuild
  (`dev-python/hermes-observability/hermes-observability-0.1.0.ebuild`), but
  its production module imported `from unittest.mock import Mock`, so it was
  not committed: shipping a mock in production code is a defect, not a stash
  to preserve. [decision]

  **Verification:** `git stash list` is empty; `ls dev-python/hermes-observability`
  returns "No such file or directory", confirming the ebuild never landed.
  **Negative control:** an empty `git stash list` alone does not prove the
  content was judged — the verdict and its reason are the record.

- [x] 4.6 Cryptography conflict RESOLVED BY UPGRADE, now applied. Installed
  `pyopenssl-26.4.0` required `>=dev-python/cryptography-49.0.0` and
  `<dev-python/cryptography-51`; ::gentoo `pyopenssl-26.5.1` requires
  `>=dev-python/cryptography-49.0.0` and `<dev-python/cryptography-52`.
  `emerge --pretend --update --oneshot` on that pair resolved to
  `[ebuild     U  ] dev-python/cryptography-51.0.1 [50.0.2]` and
  `[ebuild     U  ] dev-python/pyopenssl-26.5.1 [26.4.0]` with
  `backtrack: 0/20`. No pin and no unmask required. [decision]

  **Verification:** `grep -n cryptography` on
  `/usr/portage/dev-python/pyopenssl/pyopenssl-26.4.0.ebuild` shows the `<51`
  bound and the same command on `pyopenssl-26.5.1.ebuild` shows `<52`; both
  upgrades are present under `/var/db/pkg/dev-python/` as
  `cryptography-51.0.1` and `pyopenssl-26.5.1`.

- [ ] 4.7 The orjson mask is not informational: see Phase 5. This item closes
  when 5.1–5.4 close, not before. [decision]

  **Verification:** tasks 5.1–5.4 are `[x]` and the dated check from 5.4
  exists and fails past 2027-01-09. The mask itself lives in ::gentoo, not in
  this overlay: `sed -n '39,48p' /usr/portage/profiles/package.mask`, so there
  is nothing to change in `profiles/package.mask` here.

## 5. Decide the orjson exposure [decision]/[unit]

**SECURITY, dated.** `dev-python/orjson` is masked by ::gentoo at
`/usr/portage/profiles/package.mask:39-48` — "severe RCE combined with
extremely unprofessional upstream (lack of) response", `Bug #988247`, removal
on **2027-01-09**. The mask comment is dated 2026-12-10. The host carries a
masked installed instance, `dev-python/orjson-3.11.9::gentoo`
(`/var/db/pkg/dev-python/orjson-3.11.9`).

- [x] 5.1 Confirm the exposure list by package, not by count. `grep -rl
  'dev-python/orjson' --include='*.ebuild' .` returns **42** files: dspy 5,
  jiter 7, langgraph-api 10 (0.18.2–0.20.2, atom at line 37), langgraph-sdk 10
  (0.4.8–0.4.17), langsmith 10 (0.16.1–0.16.12). Every atom reads
  `dev-python/orjson[${PYTHON_USEDEP}]`. [scan]

  **Verification:** the grep above, then `cut -d/ -f2 | sort | uniq -c` for the
  category split and one directory listing per package for the version range;
  the five counts must sum to 42. **Negative control:** a count that does not
  sum to 42 means a package was missed or double-counted — reconcile before
  proceeding.

  **Measured 2026-12-13.** `grep -rl 'dev-python/orjson'
  --include='*.ebuild' . | wc -l` → 42. Split: 5 dspy, 7 jiter, 10
  langgraph-api, 10 langgraph-sdk, 10 langsmith (sum 42). Ranges: dspy
  3.3.0–3.5.0, jiter 0.12.0–0.19.0, langgraph-api 0.18.2–0.20.2 (0.19.3 →
  0.20.1, 0.20.0 absent), langgraph-sdk 0.4.8–0.4.17 (contiguous), langsmith
  0.16.1–0.16.12 (0.16.5 and 0.16.11 absent). All 42 atoms are
  `dev-python/orjson[${PYTHON_USEDEP}]`; `sed -n '37p'
  dev-python/langgraph-api/langgraph-api-0.20.2.ebuild` is the line-37 atom;
  the seven jiter ebuilds place it on the `RDEPEND="` line (jiter-0.12.0:140,
  0.14.0:156, 0.15.0:162, 0.16.0:157, 0.17.0:157, 0.18.0:157, 0.19.0:157),
  the other 35 on an indented line.

- [ ] 5.2 Determine whether ::gentoo replaces orjson before the removal date,
  or whether upstream langgraph/langsmith have released orjson-free versions.
  Cite the versions checked. [decision]

  **Verification:** a written finding listing each upstream release examined and
  the version at which the dependency disappears, or a statement that no such
  version exists on the date checked. **Negative control:** "probably fine" is
  not a finding; an unchecked upstream is recorded as unchecked.

- [ ] 5.3 If a replacement exists, bump the affected ebuilds; otherwise decide
  between a local orjson ebuild, a patch and accepting the breakage. Record the
  decision and its date. [decision]

  **Verification:** the decision names one of the three options, its date, and
  the evidence from 5.2 that rules out the others.

- [ ] 5.4 Add a dated check that fails once 2027-01-09 has passed while any
  ebuild still references `dev-python/orjson`. [unit]

  **Verification:** with the system date stubbed past 2027-01-09 and one
  referencing ebuild present, the check fails and names that ebuild; with the
  reference removed it passes. **Negative control:** with the date before the
  deadline the check passes even when the reference is present, so it cannot
  fail early and cannot be deleted to reach green.

## 6. Resolve the stalled change [decision]

- [ ] 6.1 `openspec/changes/replace-aws-api-mcp-with-aws-mcp-server` has had no
  file progress since 2026-10-24 — 49 days as of 2026-12-12. Resume it, park it
  (`parked:` in its `.openspec.yaml`) or archive it, and record which. [decision]

  **Verification:** `git log -1 --format='%h %ad' --date=short --
  openspec/changes/replace-aws-api-mcp-with-aws-mcp-server/` →
  `d0209ed43 2026-10-24`, and `ls -la` on the directory shows the same date on
  every file. The decision is recorded in the item text with its date.

## Open questions

- [ ] Q6 AUTH — RESOLVED, keep for the audit trail. The question's premise was
  measured false: `git status --short` was empty at the start of the session
  that raised it, the branch diff contained exactly two files —
  `dev-python/sphinx-click/sphinx-click-6.2.0.ebuild` and
  `profiles/package.mask` — with no `files/*.patch`, and the work was already
  committed as `511c9f77` and `62296456`, merged as `47cdc2cf6`. Nothing was
  lost and there was nothing left to stage.

  **Verification:** `git log --oneline -1 511c9f77 62296456 47cdc2cf6` →
  `511c9f77e security/dev-python/ast-grep-cli: mask 0.44.1 (upstream-excluded
  build)`, `62296456e dev-python/sphinx-click: cap PYTHON_COMPAT at
  python3_{13..15}`, `47cdc2cf6 merge: ast-grep-cli 0.44.1 security mask +
  sphinx-click PYTHON_COMPAT cap`. **Negative control:** a `files/*.patch` in
  the branch diff would have made the premise true; the diff contained none.
