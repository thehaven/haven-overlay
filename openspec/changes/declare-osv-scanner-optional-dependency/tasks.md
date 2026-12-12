# Tasks - declare-osv-scanner-optional-dependency

## Hard constraints

- Do NOT stage `metadata/md5-cache/`. It is not maintained per-commit in this overlay; if egencache rewrites it, revert with `git checkout -- metadata/md5-cache/` and delete untracked entries.
- Do NOT touch `/var/db/repos/haven-overlay/app-vuln/osv-scanner/` - the dependency is already packaged; this change adds an EDGE, not a package.
- Do NOT modify `/storage/home/haven/projects/vuln-scanner` - the upstream repository is a separate repository with its own changes.
- Do NOT claim this change repairs the upstream osv-scanner 2.x invocation. That belongs to the upstream sibling `declare-scanner-engine-dependencies`.
- Never silence, skip or xfail a test to reach green.
- Every pytest invocation needs `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` on this host: the installed hydra-core registers a pytest11 plugin that fails at collection because of the pinned omegaconf/antlr4 combination. That is a host-environment issue, not a defect in this overlay.
- `PYTHON_COMPAT` stays as it is. Do not add `python3_15`.
- Conventional-commit style: `<category>/<pkg>: <verb> <object>`.


## 0. Preconditions and baseline

- [ ] 0.1 Record the upstream sibling state [spec: R1] [unit]

  **Verification:** `ls /storage/home/haven/projects/vuln-scanner/openspec/changes/declare-scanner-engine-dependencies/` exits 0 and lists the sibling's artefacts (verified present on this host), and the recorded state names what the sibling owns — the osv-scanner 2.x command line and the per-engine exit-code contract — in the change's artefacts (`rtk grep -c 'declare-scanner-engine-dependencies' openspec/changes/declare-osv-scanner-optional-dependency/*.md` is ≥1).

- [ ] 0.2 Record the baseline packaging state [spec: R1] [unit]

  **Verification:** `emerge --pretend --color=n dev-util/vuln-scanner` exits 0 (**observed today: `[ebuild UD ] dev-util/vuln-scanner-0.2.0 [9999]`**), and the recorded baseline shows the defect: `rtk grep -n 'IUSE=' dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` prints `+cron +pdf +trivy +grype +depcheck` with no `osv`, `rtk grep -n 'app-vuln/' dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` lists trivy, grype and dependency-check but not osv-scanner, and `portageq best_version / app-vuln/osv-scanner` prints the separately installed atom (`2.7.1` today). Side effect: resolver only.
  **Negative control:** The baseline must be falsifiable in the other direction: after 2.1 and 3.1 the same two greps show `osv` and the edge. A record that cannot be distinguished from the post-fix state is not a baseline.

- [ ] 0.3 Confirm the overlay does not already declare the edge elsewhere [spec: R5] [unit]

  **Verification:** `grep -rc --include='*.ebuild' 'app-vuln/osv-scanner' . | grep -v ':0'` prints nothing today — no ebuild in the tree declares the atom — and after 2.1 it prints exactly one line, `./dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild:1`, so the edge exists in one place and one place only.
  **Negative control:** After 2.1 the same command must list `dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` too. A grep that returns nothing in both states proves nothing, which is why the post-fix hit is the control.

## 1. RED - reproduce the missing edge

- [ ] 1.1 Write the failing coverage test for executed binaries [spec: R1] [unit]

  **Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/test_vuln_scanner_ebuild.py -q` exits 1 with an assertion naming `osv-scanner` as an invoked binary with no matching `app-vuln/*` RDEPEND edge; the verbatim failure is recorded. Red is required at this commit.
  **Negative control:** After 2.1 the same command must pass that assertion, and deleting the edge from a scratch copy of the ebuild must turn it red again — a test that cannot go red proves nothing.

- [ ] 1.2 Write the failing USE-flag-to-dependency test [spec: R1] [unit]

  **Verification:** The same command exits 1 with the failure naming `osv` as an IUSE flag with no matching optional edge, while the three existing engine flags (trivy, grype, depcheck) satisfy the assertion — so the failure is specific to `osv`, not a broken test.
  **Negative control:** A bare `app-vuln/osv-scanner` without the `osv? ( ... )` gate must fail the reverse assertion, so the test cannot be satisfied by an unconditional dependency.

- [ ] 1.3 Write the failing default-on test [spec: R2] [unit]

  **Verification:** The same command exits 1 with the failure naming `osv` as present but not default-enabled (`+osv` missing), having checked the three existing flags and found them correctly defaulted.
  **Negative control:** After 3.1 the assertion passes; flipping `+osv` back to `osv` in a scratch copy must make it fail again naming the default — mere presence is not the claim.

- [ ] 1.4 Write the failing unknown-flag test [spec: R5] [unit]

  **Verification:** The new unknown-flag assertion PASSES at this commit (recorded verbatim): every USE flag in IUSE maps to an engine the upstream orchestrator knows, and the only failing assertions in the run are those of 1.1-1.3.
  **Negative control:** Add a stray `+bogus` to IUSE, run the test, confirm it fails naming `bogus`, then `git checkout -- dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild`. A test that passes with a stray flag is a tautology.

## 2. GREEN - the dependency edge and its version floor

- [ ] 2.1 Add the app-vuln/osv-scanner RDEPEND edge [spec: R1] [unit]

  **Verification:** `rtk grep -n 'osv? ( app-vuln/osv-scanner' dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` prints exactly one line, inside the same contiguous block as the trivy, grype and depcheck edges; the test file now passes 1.1 and 1.2 and still fails 1.3 only.
  **Negative control:** The reverse assertion in 1.2 fails for an unconditional edge — the control that the gate is expressed as a USE-conditional, matching the ebuild's own pattern.

- [ ] 2.2 Record the version floor for the edge [spec: R1] [unit]

  **Verification:** `rtk grep -n 'app-vuln/osv-scanner' dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` shows `>=app-vuln/osv-scanner-1.9.1` with the reasoning comment on the same entry, and `ls -1 app-vuln/osv-scanner/*.ebuild` still contains `osv-scanner-1.9.1.ebuild` — the floor names a version the overlay actually ships.
  **Negative control:** A floor above the oldest shipped shape (e.g. `>=app-vuln/osv-scanner-2.0.0`) must be rejected by 2.3's assertion; the shipped 1.9.1 ebuild is what makes that control concrete.

- [ ] 2.3 Assert the floor does not exclude a supported shape [spec: R4] [unit]

  **Verification:** The test asserts the floor against every version `ls -1 app-vuln/osv-scanner/*.ebuild` yields (1.9.1 through 2.7.1 today), and the run passes everything except 1.3, which is still red until 3.1.
  **Negative control:** Temporarily raising the floor to `>=app-vuln/osv-scanner-2.0.0` must make the assertion fail naming 1.9.1 — the control that a floor which excludes a shipped, sibling-supported version is caught.

## 3. GREEN - the USE flag default and the operational coupling

- [ ] 3.1 Add the osv USE flag defaulting on [spec: R2] [unit]

  **Verification:** `rtk grep -n 'IUSE=' dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` prints `+cron +pdf +trivy +grype +depcheck +osv`, and `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/test_vuln_scanner_ebuild.py -q` now exits 0.
  **Negative control:** A flag added to IUSE with no matching edge, or an edge with no flag, must fail 1.2's reverse assertion — that pairing is what stops the flag from being decorative.

- [ ] 3.2 Document the -osv coupling in the ebuild [spec: R3] [unit]

  **Verification:** `grep -n -A 4 'osv' dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` shows the comment block naming `/etc/vuln-scanner/config.toml` and the `[scanners] osv = false` coupling, and `rtk grep -c 'osv = false' dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` is `1`.
  **Negative control:** No runtime assertion is possible from this repository while the upstream invocation is broken (see 3.3 and `report.md`'s note), so the observable is a comment carrying both the file path and the config key; a comment naming only one of the two fails this check.

- [ ] 3.3 Record the upstream sibling dependency without claiming to fix it [spec: R6] [unit]

  **Verification:** `rtk grep -n 'declare-scanner-engine-dependencies' dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` prints the comment stating that this change declares the dependency and does not make the engine work, and `rtk grep -c 'experimental-all-packages' dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` is `0`, proving no workaround invocation was smuggled in.
  **Negative control:** Adding a workaround invocation (the v2 `scan source` form or the v1 flag) makes the second count non-zero and fails this task — the control that the ebuild stays a packaging change.

## 4. Documentation and packaging conventions

- [ ] 4.1 Confirm the ebuild still parses and satisfies its own conventions [spec: R5] [unit]

  **Verification:** `ebuild dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild manifest` exits 0 with no syntax error; **side effect: it rewrites `dev-util/vuln-scanner/Manifest`** — inspect `git diff --stat -- dev-util/vuln-scanner/Manifest` and `git checkout --` it when the digest set is unchanged. `stat -c '%a %U' dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` prints `644` and the overlay owner, and `grep -F -c '\$' dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` is `0` (no backslash-dollar in a variable assignment).
  **Negative control:** Introducing one (`S="\${WORKDIR}/x"`) must show up in that grep and then fail `ebuild ... manifest` in the prepare phase with "The source directory ... doesn't exist" — the documented failure this convention prevents.

- [ ] 4.2 Confirm the Python compatibility line is untouched [spec: R5] [unit]

  **Verification:** `rtk grep -n 'PYTHON_COMPAT' dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` prints `PYTHON_COMPAT=( python3_{11..14} )` unchanged, and `git diff master..HEAD -- dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild | rtk grep -c 'PYTHON_COMPAT'` is `0` — the line does not appear in the diff at all.
  **Negative control:** Any added or removed line containing `PYTHON_COMPAT`, including a "harmless" widening, fails that count; a clean diff is the only pass state.

- [ ] 4.3 Confirm no md5-cache churn is introduced [spec: R5] [unit]

  **Verification:** `git diff --name-only -- metadata/md5-cache/` and `git status --porcelain -- metadata/md5-cache/` are both empty, and `git diff --cached --name-only | rtk grep -c '^metadata/md5-cache/'` is `0`.
  **Negative control:** `sudo egencache --repo=haven-overlay --update` makes `git status --porcelain -- metadata/md5-cache/` non-empty — the control that the check can see churn, and the reason the cache is never regenerated in the tree being committed.

## 5. Build, install and smoke

- [ ] 5.1 Build the package with the new edge [spec: R1] [integration]

  **Verification:** `emerge --pretend --color=n '=dev-util/vuln-scanner-0.2.0'` exits 0 and resolves (**observed today: `[ebuild UD ] dev-util/vuln-scanner-0.2.0 [9999]`**; side effect: resolver only, it may write `/var/cache/edb/dep` and never `metadata/md5-cache/`). The build itself is `sudo ebuild dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild clean install` (root; writes to the live system) followed by `ls -d /var/db/pkg/dev-util/vuln-scanner-0.2.0`. Only `vuln-scanner-9999` is installed today, so the installed-state half cannot pass until that build is actually performed — record that rather than assuming it.
  **Negative control:** With the edge present the default resolution must be satisfiable only through `app-vuln/osv-scanner`; with `USE='-osv'` the edge disappears (test 1.2's reverse assertion and 5.4). That pair is the control that the engine is pulled by the edge and not by luck.

- [ ] 5.2 Prove the engine binary is reachable through the dependency [spec: R1] [smoke]

  **Verification:** `portageq match / '>=app-vuln/osv-scanner-1.9.1'` prints a matching installed atom (`app-vuln/osv-scanner-2.7.1` today), `portageq best_version / app-vuln/osv-scanner` prints the installed version, and `command -v osv-scanner` resolves to `/usr/bin/osv-scanner`; the edge itself is asserted by 2.1, 2.2 and 1.2.
  **Negative control:** The binary being on `PATH` is not the claim — that it is a declared, satisfiable dependency is. The control is 5.4: with `USE='-osv'` the edge disappears, so the default case tracks the flag rather than an unrelated atom.

- [ ] 5.3 Confirm the default build still runs the osv engine [spec: R4] [smoke]

  **Verification:** `rtk grep -n 'osv' /etc/vuln-scanner/config.toml` shows no `osv = false`, so the upstream `.get("osv", True)` default still runs the engine, and the ebuild's `+osv` is what installs it. A full scan cannot be the proof: the installed 2.x CLI rejects the upstream v1 invocation flag (`report.md`'s note), and that defect is owned by the sibling change.
  **Negative control:** The control is negative and recorded: with the binary absent the orchestrator swallows the failure and reports a clean run (`report.md` step 6), so a "scan completed" status proves nothing here and must not be accepted as evidence.

- [ ] 5.4 Prove the -osv build is documented and observable [spec: R3] [smoke]

  **Verification:** `USE='-osv' emerge --pretend --color=n '=dev-util/vuln-scanner-0.2.0'` exits 0 and resolves, and the ebuild comment documents that an operator building with `-osv` must also set `[scanners] osv = false` in `/etc/vuln-scanner/config.toml` (`rtk grep -c 'osv = false' dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` is `1`). For the USE expansion itself, `USE='-osv' ebuild dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild depend` must omit `app-vuln/osv-scanner` [unverified: `ebuild ... depend` may require root or the portage user on this host].
  **Negative control:** The default run must include the edge while the `-osv` run omits it; a `-osv` build that still pulls the engine means the flag is documented but not wired, which is the defect this change removes.

## 6. Regression sweep

- [ ] 6.1 Run the overlay's full ebuild test suite [spec: R5] [unit]

  **Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/ -q` exits with the same pass/fail set as the baseline recorded before 1.1 (record both counts), and the new `scripts/tests/test_vuln_scanner_ebuild.py` is collected and green.
  **Negative control:** A new failure must change the set: introduce one in a scratch worktree and require a non-zero exit naming it. A sweep that reports the baseline unchanged without comparing has gated nothing.

- [ ] 6.2 Re-run the whole reproduction from report.md [spec: R1] [integration]

  **Verification:** Re-running `report.md`'s steps 1 and 5 now shows the post-fix state (`osv` in IUSE, `osv? ( app-vuln/osv-scanner )` in RDEPEND, and the vuln-scanner ebuild appearing in the `app-vuln/osv-scanner` grep), while steps 2, 3, 6 and 7 reproduce unchanged; `git -C /storage/home/haven/projects/vuln-scanner status --porcelain` is empty, proving the upstream repository was not modified.
  **Negative control:** The unchanged upstream status is the control for R6: any modification under `/storage/home/haven/projects/vuln-scanner` fails this task, because the invocation defect is the sibling's to fix.

- [ ] 6.3 Confirm the change's declared scope [spec: R6] [unit]

  **Verification:** `git diff --name-only master..HEAD` lists only `dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild`, `scripts/tests/test_vuln_scanner_ebuild.py` and `openspec/changes/declare-osv-scanner-optional-dependency/*`; `git diff --name-only master..HEAD -- metadata/md5-cache/` is empty and `rtk grep -c 'experimental-all-packages' dev-util/vuln-scanner/vuln-scanner-0.2.0.ebuild` is `0`.
  **Negative control:** A second ebuild, a `Manifest` or a `metadata/md5-cache/` path in that diff fails the task; the control is that the command can print such a path (`git diff --name-only master~5..master -- '*.ebuild'` is non-empty).

## Rollback

Each group is an independently revertible commit. Revert in this order:

| Group | Revert | Residual state |
|---|---|---|
| 1 RED | last | None - tests only. Reverting restores the undetected state. |
| 2 dependency edge | with group 3 | The RDEPEND edge is removed but the USE flag may remain; revert 3 first. |
| 3 USE flag and coupling | first of the GREEN groups | The engine is no longer declared; reverts to the accidental-availability state. |
| 4 documentation | independently | Comments only. |
| 5 build/install/smoke | independently | No persisted state in the overlay. |
| 6 regression sweep | independently | No persisted state in the overlay. |

A full revert returns the ebuild to the state recorded in task 0.2. That state is the defect being fixed: an engine whose presence is an accident of an unrelated atom. There is no migration, cache or persisted state to unwind.
