# Tasks - infra-populate-distfiles-cache

Widen the prepare ratchet's reach by populating the Portage distfiles cache, then
measure the result. Every task is a dry-run-first operation on a cache: the
pre-condition is captured before, the apply step is one `emerge` invocation per
atom, and the rollback is deleting what the report says was fetched.

## Hard constraints

- Do NOT run `emerge --fetchonly` against `@world`, `@system`, a set, a bare category or an open-ended range. The plan is a finite list of exact `'=cat/pkg-ver'` atoms, and nothing else.
- Do NOT install, unmerge, depclean or otherwise change an installed package. `--fetchonly` is the only emerge action this change is authorised to perform; if a task appears to need a merge, it is out of scope.
- Do NOT use plain `emerge` without `--fetchonly`. The `sudo` convention in `AGENTS.md` applies to privileged operations; this one is not privileged (the operator is in the `portage` group and `${DISTDIR}` is `drwxrwxr-x root:portage`), so do not escalate for it.
- Do NOT commit the plan, the pretend log or the report. They describe host cache state, not repository content, and they contain mirror URLs.
- Do NOT paste fetch output into the repository, a commit message or a PR body. Measured 2026-12-11: the configured mirror URL carries userinfo (`scheme://user:password@host`), and an unredacted paste leaks a credential into git history.
- Do NOT write a temporary file outside the working directory. Scratch goes in `.scratch-*` (gitignored) or `${DISTDIR}`.
- Do NOT edit `scripts/tests/test_ebuild_prepare.py` from this change, and do NOT hand-edit `prepare_known_broken.txt`. This change widens that module's coverage; it does not change what the module asserts, and the only permitted baseline change is the regenerated one in task 6.2.

## 1. Baseline — measure before touching anything

- [ ] 1.1 Capture the pre-change coverage: candidate count and per-reason skip counts. [integration]

  **Pre-condition:** `scripts/tests/test_ebuild_prepare.py` exists on `master` (merged as `fd060b7d`) and `python3 scripts/tests/test_ebuild_prepare.py --list` runs without root.
  **Apply:** `python3 scripts/tests/test_ebuild_prepare.py --list > "${DISTDIR}/.haven-coverage-before.txt"`
  **Verification:** the file's tail reports `272 candidate ebuild(s)` and skip counts `1943 / 977 / 281 / 227`; `wc -l` on the candidate section equals 272.
  **Rollback:** `rm "${DISTDIR}/.haven-coverage-before.txt"`

- [ ] 1.2 Capture the pre-change installed state and `${DISTDIR}` inventory. [unit]

  **Pre-condition:** none — read-only.
  **Apply:** `sha256sum /var/lib/portage/world; find /var/db/pkg -mindepth 2 -maxdepth 2 -type d | wc -l; ls -1 "$(portageq distdir)" | wc -l`
  **Verification:** three values recorded verbatim in `verify.md` with the date; the `${DISTDIR}` count is 1,154 on this host at the time of writing.
  **Rollback:** none — read-only.

## 2. Build the plan — finite, exact, manifest-derived

- [ ] 2.1 Generate the plan from committed `DIST` entries, one quoted exact atom per ebuild whose distfile is absent. [unit]

  **Pre-condition:** task 1.1's baseline exists, so the plan can be reconciled against the skip classes.
  **Apply:** derive the atom list from each package's `Manifest` `DIST` entries, exclude the 281 no-`DIST` and 227 `git-r3` classes, and write `'=category/package-version'` per line to `${DISTDIR}/.haven-fetch-plan-<date>.txt`.
  **Verification:** `grep -cvE "^'=[A-Za-z0-9+_.-]+/[A-Za-z0-9+_.-]+-[A-Za-z0-9+_.-]+'$" "$(portageq distdir)/.haven-fetch-plan-<date>.txt"` returns 0, and the plan's line count is within 10% of 977 (the stale-version class) because that is the class it targets.
  **Rollback:** `rm "$(portageq distdir)/.haven-fetch-plan-<date>.txt"`
  **Negative control:** append `@world` and `>=dev-util/opencode-plugin-quota-6.0.0` to a copy of the plan; the runner exits 2 with `REFUSED: … is not an exact '=cat/pkg-ver' atom` and `${DISTDIR}`'s file count is unchanged.

- [ ] 2.2 Record the plan's atom-to-distfile map before any fetch, so a later report row can be attributed to a plan line. [unit]

  **Pre-condition:** task 2.1's plan exists.
  **Apply:** write `${DISTDIR}/.haven-fetch-expect-<date>.tsv` with `atom<TAB>distfile` per plan line, read from the manifests.
  **Verification:** the file's row count equals the plan's line count, and every distfile column is non-empty.
  **Rollback:** `rm "$(portageq distdir)/.haven-fetch-expect-<date>.tsv"`

## 3. Dry run — pretend before apply

- [ ] 3.1 Dry-run every plan line with `emerge --pretend --fetchonly --oneshot '<atom>'` and capture the output. [integration]

  **Pre-condition:** the plan is exact-atom only (task 2.1) and the installed state is captured (task 1.2).
  **Apply:** one `emerge --pretend --fetchonly --oneshot '<atom>'` per plan line, output to `${DISTDIR}/.haven-fetch-pretend-<date>.log`.
  **Verification:** `grep -c "^=== '=" "${DISTDIR}/.haven-fetch-pretend-<date>.log"` equals the plan's line count, and the run performed no merge (`grep -c '^\[ebuild ' …` returns 0).
  **Rollback:** `rm "${DISTDIR}/.haven-fetch-pretend-<date>.log"`
  **Negative control:** expect `${DISTDIR}` to mutate during the dry run — measured 2026-12-11, the pretend pass still performs the repository layout fetch and writes `.layout.conf.<mirror>.__download__`. A task that asserts the dry run is side-effect-free fails on this host; do not assert that.

## 4. Fetch — apply, one atom at a time

- [ ] 4.1 Fetch the plan in batches, recording every attempt. [integration]

  **Pre-condition:** tasks 1.2, 2.2 and 3.1 are complete; the plan is unchanged since the dry run.
  **Apply:** `emerge --fetchonly --oneshot '<atom>'` per atom, appending one row per distfile to `${DISTDIR}/.haven-fetch-report.tsv` (date, atom, filename, bytes, sha256, outcome, exit code), with every recorded URL redacted to `scheme://***@host/path`.
  **Verification:** the report's `fetched` row count plus the `already-present` count equals the expect-map's row count, and `grep -cE '://[^/@[:space:]]+:[^/@[:space:]]+@' "$(portageq distdir)/.haven-fetch-report.tsv"` returns 0.
  **Rollback:** delete every file the report marks `fetched` — `xargs` over the filename column, restricted to the `${DISTDIR}` basename; nothing else references those files once removed.
  **Negative control:** a unit-test the redaction function with `https://user:secret@mirror.invalid/x.tar.gz` and assert the output is `https://***@mirror.invalid/x.tar.gz`; a function that leaves the `user:secret@` pair makes the runner exit 4 with `UNREDACTED-URL`.

- [ ] 4.2 Treat a failing mirror as a fallback, not a conclusion. [docs]

  **Pre-condition:** the `SRC_URI` of an overlay package points at both the artifactory mirror and an upstream host.
  **Apply:** read the fetch log for the failed-then-succeeded pairs.
  **Verification:** the report records the outcome of the **upstream** URI, not the mirror's 404. The artifactory `gentoo-mirror` mirrors only the three official Gentoo distfile sources (`AGENTS.md`, Verified gotchas), so a 404 there followed by an upstream fetch is the normal path; a run that fails only at artifactory has not proven a distfile unreachable.
  **Rollback:** none — read-only.
  **Negative control:** an atom whose upstream URI also fails is recorded `unfetchable` with both URLs, and is not retried in the same run.

## 5. Prove the invariants

- [ ] 5.1 Idempotency: re-run the same plan and assert nothing is fetched. [integration]

  **Pre-condition:** task 4.1 completed a full fetch pass.
  **Apply:** re-run the identical plan.
  **Verification:** the second run exits 0, the report's second section reads `fetched 0`, and `ls -1 "$(portageq distdir)" | wc -l` is identical to the first run's post-state.
  **Rollback:** none — an idempotent run changes nothing.
  **Negative control:** appending one `rm`'d distfile's atom to the plan makes exactly one row read `fetched 1`; the count moves by exactly one file. A run that re-fetches the whole plan fails this.

- [ ] 5.2 Installed state untouched. [unit]

  **Pre-condition:** task 1.2's pre-change values are recorded.
  **Apply:** re-capture `sha256sum /var/lib/portage/world` and the `/var/db/pkg` entry count after task 4.1.
  **Verification:** both are byte-identical to task 1.2's capture, and `${DISTDIR}` is the only path whose file count changed.
  **Rollback:** none required if the values match; if they do not, stop and restore from the recorded pre-state before continuing — the run violated its own contract.
  **Negative control:** the runner exits 3 with `INSTALLED-STATE-CHANGED: <world|pkgdb>` when either value differs, so a silent merge cannot pass.

- [ ] 5.3 The repository is clean after every run. [unit]

  **Pre-condition:** tasks 4.1 and 5.1 have both run.
  **Apply:** `git -C /var/db/repos/haven-overlay status --porcelain`
  **Verification:** the command prints nothing. **Negative control:** writing the plan into the repository root instead of `${DISTDIR}` makes this print `?? .haven-fetch-plan-<date>.txt` — the location requirement is what keeps `git status` honest.

## 6. Re-measure and report

- [ ] 6.1 Re-run the coverage measurement and record the delta. [integration]

  **Pre-condition:** task 5.2 confirms the installed state is untouched.
  **Apply:** `python3 scripts/tests/test_ebuild_prepare.py --list > "${DISTDIR}/.haven-coverage-after.txt"`
  **Verification:** candidates ≥1,100 (from 272) and "only unrelated distfiles present" ≤100 (from 977); both measured numbers pasted into `verify.md`. If either target is missed the run exits 5 with `COVERAGE-SHORTFALL: candidates=<n> (target 1100), stale-skips=<n> (target 100)`.
  **Rollback:** `rm` the report's `fetched` files; the next `--list` returns to the pre-change counts.
  **Negative control:** re-running `--list` twice on the unchanged cache produces the same candidate count — a differing count means a distfile changed mid-measurement and the run is not conclusive.

- [ ] 6.2 Re-run the prepare probe over the wider candidate set and record the split. [integration]

  **Pre-condition:** task 6.1 recorded a candidate count at or above target.
  **Apply:** `PREPARE_PROBE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/test_ebuild_prepare.py -q`
  **Verification:** the run reports pass/fail/skip counts and a wall-clock figure; both are recorded in `verify.md` with the date and Portage version. Any *new* failure introduced by a newly-fetchable ebuild is added to `prepare_known_broken.txt` with `python3 scripts/tests/test_ebuild_prepare.py --write-baseline`, never by hand.
  **Rollback:** `git checkout -- scripts/tests/prepare_known_broken.txt` (the baseline is the only repository file this task may change, and only if new failures appear).

- [ ] 6.3 Write `verify.md` with before/after counts, the failure list, and the measured runtime. [docs]

  **Pre-condition:** tasks 6.1 and 6.2 complete.
  **Apply:** commit `openspec/changes/infra-populate-distfiles-cache/verify.md`.
  **Verification:** the file contains the pre-change and post-change `--list` tails, the report row totals (`fetched`, `already-present`, `unfetchable`), and the not-fetched list with a reason per entry; `git diff --name-only master..HEAD -- '*.ebuild' '*/Manifest'` is empty.
  **Rollback:** `git revert <commit>`

- [ ] 6.4 `openspec validate --strict` passes for this change. [docs]

  **Verification:** `openspec validate infra-populate-distfiles-cache --type change --strict` prints `is valid` with no ERROR lines.
