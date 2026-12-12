# Tasks - add-overlay-ci-gate
Each task names the spec requirement it fulfils. A task is at most 200 LOC, touches at most 5 files, is independently committable, and leaves the tree in a working state.
## Hard constraints

- The pipeline **never** writes to the repository. `ebuild <file> manifest` writes the
  `Manifest` file and `egencache` mutates `metadata/md5-cache/`; both are therefore
  confined to a scratch copy and never to the tree the pipeline validates.
- The pipeline **never** commits, pushes, or opens a merge request. Commits land
  directly on `master`; a CI writer would race the nightly bump job.
- `metadata/md5-cache/` is **never** staged, written, or gated. It is not maintained
  per commit (see `AGENTS.md`); the webhost regenerates it in bulk.
- The pipeline **gates changed ebuilds only**. The overlay holds 3288 ebuilds across
  52 categories; a whole-tree validation per push is not viable, and the repo already
  carries a large pre-existing `pkgcheck` finding baseline that must never be mistaken
  for a regression.
- Never silence, skip, or `xfail` a test to make the pipeline green. A pre-existing
  failure is recorded as a pre-existing failure, with its name and count.
- Every `pytest` invocation needs `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`. The host's
  `hydra-core` registers a `pytest11` plugin that breaks collection; this is a host
  environment issue, not an overlay defect.
- `rtk grep` truncates long output. Use `rtk grep -c` for counts and read with an
  offset for exact line text.
- Do not modify any ebuild in this change. The subject is the pipeline, not the
  packages.

## 0. Preconditions and baseline
- [ ] 0.1 Record the baseline state of the overlay before any pipeline exists [spec: A pipeline runs on every push to master and every merge request] [unit]

  **Verification:** `git rev-parse --abbrev-ref HEAD` prints `master`, `git rev-parse HEAD` prints a sha, and `ls .gitlab-ci.yml` exits non-zero with `No such file or directory` — that absence is the baseline. The recorded inventory must match `find . -name '*.ebuild' -not -path './.scratch-*' -not -path './.worktrees/*' -not -path './.git/*' | wc -l` and `find . -name '*.ebuild' -not -path './.scratch-*' -not -path './.worktrees/*' -not -path './.git/*' | cut -d/ -f2 | sort -u | wc -l` at that moment — **observed 2026-12-12: 3,704 ebuilds across 61 categories**, cross-checked by `git ls-files '*.ebuild' | wc -l` (also 3,704) and by `find . -name '*.ebuild' -not -path './.*' | wc -l` (also 3,704, with `find . -mindepth 3 -maxdepth 3 -name '*.ebuild' -not -path './.*' | cut -d/ -f2 | sort -u | wc -l` confirming 61 categories). `preflight.md` records 3,288 / 52, so it is stale by 416 ebuilds and 9 categories and must be re-derived rather than copied. **The two `-not -path` exclusions are mandatory:** `./.scratch-*/` and `./.worktrees/` each hold a full overlay checkout (3,716 and 3,704 ebuilds), so an unfiltered `find` reports 11,124 — three copies of the tree, not one — and `ls -1 -d */` over-counts categories because it includes `docs/`, `eclass/`, `licenses/`, `metadata/`, `openspec/`, `profiles/` and `scripts/` (61 + 7 = the 68 it prints).

- [ ] 0.2 Confirm the working tree is clean of unintended changes before starting [spec: The pipeline never writes to the repository] [unit]

  **Verification:** `git status --short` lists no modified ebuild and no `.gitlab-ci.yml`; every `metadata/md5-cache/` entry that appears is recorded as pre-existing churn and left unstaged, with `git diff --cached --name-only | grep -c '^metadata/md5-cache/'` printing `0`.

- [ ] 0.3 Confirm the test-suite baseline recorded in preflight.md is the current baseline [spec: The overlay test suite gates the pipeline] [unit]

  **Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/ -q --tb=line` produces the same per-file pass/fail set that `preflight.md` records, and any difference is written into `preflight.md` before proceeding. **Observed 2026-12-12:** `pytest scripts/tests/test_opencode_plugin_swarm_ebuild.py -q --tb=no -rf` reports `35 passed`, so the three `test_referenced_patches_and_shims_exist[ebuild_path3..5]` failures recorded in `preflight.md` no longer reproduce and the baseline must be re-derived, not assumed.
  **Negative control:** A baseline entry that no longer reproduces must be deleted, exactly as the patch-files ratchet's stale-entry test does. Accepting a stale allowance leaves the gate unable to fail for that node id while appearing green.

## 1. RED - the pipeline specification is executable and read-only
- [ ] 1.1 Write a test that the pipeline definition is valid YAML with the expected job set [spec: A pipeline runs on every push to master and every merge request] [unit]

  **Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/test_overlay_ci_gate.py -q` exits 1, and the failure names the missing `.gitlab-ci.yml` rather than an error inside the test file — a RED that fails because the test is broken proves nothing.
  **Negative control:** After 2.1 the same command must exit 0. A test that passes before the pipeline exists is not testing the pipeline.

- [ ] 1.2 Write a test that no pipeline job writes to the repository [spec: The pipeline never writes to the repository] [unit]

  **Verification:** The new test asserts that no `script:` line in any job contains `git commit`, `git push`, `ebuild ... manifest` or `egencache` except inside `${CI_PROJECT_DIR}/.scratch-*`, and that no job declares a git credential. It fails today (no file) and passes after 2.1-2.7.
  **Negative control:** Add `script: [git push origin HEAD:master]` to a scratch copy of the pipeline and run the test: it must fail naming that job. Without that control the test could be matching nothing.

- [ ] 1.3 Write a test that the digest gate targets only the changed ebuilds [spec: Changed ebuilds are validated against their recorded digests] [unit]

  **Verification:** The test fails today and passes after 2.3; it asserts the digest job consumes the changed-set artifact rather than a positional `.` or the whole tree, and that an empty changed set succeeds. Locally `git diff --name-only --diff-filter=ACMR HEAD~1 HEAD -- '*.ebuild'` returns nothing for a commit that touched no ebuild, and the job must still pass on it.
  **Negative control:** Replacing the job's target list with `.` must make the test fail — the control that the assertion is about scope, not about the job's existence.

## 2. GREEN - the GitLab CI pipeline definition
- [ ] 2.1 Add .gitlab-ci.yml with the trigger rules and the job skeleton [spec: A pipeline runs on every push to master and every merge request] [unit]

  **Verification:** `python3 -c "import yaml;d=yaml.safe_load(open('.gitlab-ci.yml'));print(sorted(d['stages']))"` exits 0 and prints the stage list; no job lacks a `timeout:` key; and the trigger rules name `master` and cover merge-request events. Local YAML parsing is the substitute for the unavailable GitLab CI-lint API.

- [ ] 2.2 Add the read-only job that derives the changed ebuild set [spec: The pipeline never writes to the repository] [unit]

  **Verification:** The changed-set job writes its list to an artifact file and takes its base sha from `$CI_COMMIT_BEFORE_SHA` on push and `$CI_MERGE_REQUEST_DIFF_BASE_SHA` on merge requests [unverified: the exact CI variables are untested until the first pipeline run]. Locally, `git diff --name-only --diff-filter=ACMR HEAD~1 HEAD -- '*.ebuild'` returns the touched ebuilds and returns nothing for a non-ebuild commit.
  **Negative control:** A commit touching no ebuild must leave the job green with an empty artifact, not red — a derivation that errors on the empty set fails the pipeline for the most common commit type in this repository.

- [ ] 2.3 Add the digest gate job scoped to the changed ebuilds [spec: Changed ebuilds are validated against their recorded digests] [unit]

  **Verification:** The `manifest-verify` job exists, `needs` the changed-set job, and invokes `pkgcheck scan --repo haven-overlay` with exactly the changed atoms; the local equivalent (`scripts/verify-overlay-ci-gate.sh digest`, task 3.1) prints the same target list. A clean non-Python ebuild scans cleanly (verified in preflight: `pkgcheck scan --repo haven-overlay app-vuln/trivy`).
  **Negative control:** A changed `dev-python/*` ebuild must crash pkgcheck (`TypeError: 'ContainmentMatch' object is not iterable` at `pkgcheck/checks/python.py:366`) and the job must report `not-checked` and exit non-zero. A job that treats that crash as clean is the most dangerous failure mode this gate could have.

- [ ] 2.4 Add the overlay test-suite job that gates the pipeline [spec: The overlay test suite gates the pipeline] [unit]

  **Verification:** The `overlay-tests` job exists, carries a `timeout:` longer than the recorded suite runtime (>3 min, so ≥15m), has network egress, and its allow-list contains exactly the node ids `preflight.md` records, plus an explicit deselect for `scripts/tests/test_pep517_backend_drift.py` whose skip is printed in the job log (GATE condition 1).
  **Negative control:** A new failing test must fail the job: add one failing assertion in a scratch worktree, run the job's script locally, and require a non-zero exit naming only that test. A job that passes a new failure has an over-broad allow-list.

- [ ] 2.5 Add the verify-script job that runs the scripts/verify-*.sh family [spec: The verify script family gates the pipeline] [unit]

  **Verification:** The `verify-scripts` job exists and invokes each member of `ls scripts/verify-*.sh`; the job log records one line per script with its exit status.
  **Negative control:** Point the job at a scratch worktree where one script is replaced by `exit 1`: the job must fail and its log must name that script. A job that reports but never fails is a report, not a gate.

- [ ] 2.6 Add the advisory blocklist job, conditional on the sibling change landing [spec: The advisory blocklist gate runs once the sibling change lands] [unit]

  **Verification:** `blocklist-gate` exists and is a no-op until the sibling change lands: it is guarded by `exists:` on `scripts/verify-vuln-blocklist.sh` (or `when: manual` plus `allow_failure: true`) and says so in a comment. Today that script does not exist (`ls scripts/verify-vuln-blocklist.sh` fails), so the job must not appear or must not gate.
  **Negative control:** Create a stub `scripts/verify-vuln-blocklist.sh` that exits 1 in a scratch worktree: an `exists:`-guarded job must then appear and fail. A job that stays absent proves the condition is not wired to the script.

- [ ] 2.7 Add the metadata-cache reporting job that never gates [spec: The metadata cache is reported and never gates] [unit]

  **Verification:** `md5-cache-report` carries `allow_failure: true`, runs `egencache` only inside a scratch copy, and leaves the repository's `metadata/md5-cache/` byte-identical — `git status --porcelain -- metadata/md5-cache/` is unchanged before and after the job runs.
  **Negative control:** Make the reporting step fail deliberately (e.g. a non-existent repo name in a scratch copy) and confirm the pipeline stays green: that is what "never gates" means. A reporting job that can turn the pipeline red fails this task.

## 3. GREEN - the local gate runner
- [ ] 3.1 Add the local gate runner script that the pipeline calls [spec: Changed ebuilds are validated against their recorded digests] [unit]

  **Verification:** `sh -n scripts/verify-overlay-ci-gate.sh` exits 0, `shellcheck -S warning scripts/verify-overlay-ci-gate.sh` exits 0, and `scripts/verify-overlay-ci-gate.sh --help` exits 0 listing every mode the pipeline calls.
  **Negative control:** A pkgcheck crash must produce a non-zero exit with `not-checked` in the output — run `digest` against a `dev-python/*` ebuild and require that, never a silent pass. The script must contain no `ebuild ... manifest`, `egencache`, `git commit` or `git push` in an executable line.

- [ ] 3.2 Add the local runner mode that executes the overlay test suite [spec: The overlay test suite gates the pipeline] [unit]

  **Verification:** `scripts/verify-overlay-ci-gate.sh tests` exits 0 on the recorded baseline, prints the allowed node ids as baseline, prints `test_pep517_backend_drift.py` as skipped or hung, and separates any new failure by node id.
  **Negative control:** Add a deliberate failing test in a scratch worktree: the mode must exit non-zero naming only that test, and must return to 0 once it is removed. Both directions are required.

- [ ] 3.3 Add the local runner mode that executes the verify-script family [spec: The verify script family gates the pipeline] [unit]

  **Verification:** `scripts/verify-overlay-ci-gate.sh verify-scripts` prints one line per script in the family — the count equals `ls scripts/verify-*.sh | wc -l` — and exits non-zero when any reports a finding, zero when none does.
  **Negative control:** Break one script in a scratch worktree (`exit 1`) and require a non-zero exit naming it; a mode that reports status without propagating it fails here.

- [ ] 3.4 Add the local runner mode for the advisory blocklist gate [spec: The advisory blocklist gate runs once the sibling change lands] [unit]

  **Verification:** `scripts/verify-overlay-ci-gate.sh blocklist` exits 0 with a recorded `absent/skipped` line while `scripts/verify-vuln-blocklist.sh` does not exist, and with it present it exits non-zero on drift. `git diff --exit-code profiles/package.mask` is clean after the run, proving the mode does not regenerate the mask.
  **Negative control:** A stub verifier that exits 1 must make the mode exit non-zero naming it while the mask stays untouched — reporting and repairing must remain separate.

- [ ] 3.5 Add the local runner mode that reports the metadata cache without gating [spec: The metadata cache is reported and never gates] [unit]

  **Verification:** `scripts/verify-overlay-ci-gate.sh md5-cache` exits 0 and prints the cache difference as information only; `test ! -e metadata/md5-cache` still holds (the mode does not create it), or, where the directory exists, `find metadata/md5-cache -type f -print0 | sort -z | xargs -0 -r md5sum | md5sum` and `git status --porcelain -- metadata/md5-cache/` are identical before and after.
  **Negative control:** With a difference deliberately injected into a scratch worktree the mode must still exit 0 and print it — a reporting mode that exits non-zero on a difference has become a gate, contrary to the requirement.

- [ ] 3.6 Prove the local runner never mutates the repository [spec: The pipeline never writes to the repository] [unit]

  **Verification:** After running every mode in sequence from a clean tree, `git status --porcelain` is empty and `git diff --stat` is empty, and `git ls-files -s | md5sum` is identical before and after, so no mode wrote to the repository. `test ! -e metadata/md5-cache` still holds, so none created the cache either.
  **Negative control:** The control is a mode with an injected fault: it must change the exit code but not the tree. A mode whose failure path writes a log or cache into the repository fails this task.

## 4. Documentation and conventions
- [ ] 4.1 Document the pipeline in the overlay cheatsheet [spec: A pipeline runs on every push to master and every merge request] [unit]

  **Verification:** `rtk grep -c 'verify-overlay-ci-gate.sh' docs/gentoo-ebuild-cheatsheet.md` is ≥1, and the section states that the pipeline never pushes and never gates on `metadata/md5-cache/` (`rtk grep -c 'never pushes'` is ≥1).

- [ ] 4.2 Document the known pkgcheck baseline and the crash in the cheatsheet [spec: Changed ebuilds are validated against their recorded digests] [unit]

  **Verification:** `rtk grep -c 'pkgcheck' docs/gentoo-ebuild-cheatsheet.md` is ≥1, the crash is named (`rtk grep -c 'ContainmentMatch'` is 1), and the scoping rule is stated (`rtk grep -c 'changed ebuild'` is ≥1) with a crash described as not-checked, never as clean.

- [ ] 4.3 Record the metadata-cache convention in the cheatsheet [spec: The metadata cache is reported and never gates] [unit]

  **Verification:** `rtk grep -c 'egencache' docs/gentoo-ebuild-cheatsheet.md` is ≥1, the absence of a dry-run mode is stated (`rtk grep -c 'dry-run'` is ≥1), and the section cross-references `AGENTS.md` rather than duplicating it (`rtk grep -c 'AGENTS.md'` is ≥1).

## 5. Live validation
- [ ] 5.1 Validate the pipeline YAML locally and record that GitLab lint was not possible [spec: A pipeline runs on every push to master and every merge request] [integration]

  **Verification:** `python3 -c "import yaml;d=yaml.safe_load(open('.gitlab-ci.yml'));print(sorted(d))"` exits 0, the trigger rules name `master` and cover merge requests, and the record states that `curl -s -o /dev/null -w '%{http_code}' https://gitlab-ee.thehavennet.org.uk/api/v4/ci/lint` returned `404` without a token [unverified: recorded 2026-10-23 in `preflight.md`, not re-probed here].

- [ ] 5.2 Run the digest gate against a real changed ebuild and observe the expected pkgcheck behaviour [spec: Changed ebuilds are validated against their recorded digests] [integration]

  **Verification:** `scripts/verify-overlay-ci-gate.sh digest` against a real changed non-Python ebuild exits 0 with the pkgcheck output recorded; against a changed `dev-python/*` ebuild it reports the crash as `not-checked` and exits non-zero.
  **Negative control:** The `dev-python` run is the control: the gate must not have reported clean when pkgcheck crashed. If the recorded output says clean, the classification is wrong.

- [ ] 5.3 Run the test-suite mode and confirm it distinguishes the baseline from a new failure [spec: The overlay test suite gates the pipeline] [integration]

  **Verification:** `scripts/verify-overlay-ci-gate.sh tests` exits 0 with the baseline node ids listed as baseline and no new failure, and the recorded counts match 0.3's re-derived baseline.
  **Negative control:** With one deliberate extra failure introduced the mode exits non-zero naming only the new test, and returns to 0 once it is removed — proving baseline and new failure are distinguished.

- [ ] 5.4 Run the verify-script mode and confirm each script's status is reported [spec: The verify script family gates the pipeline] [integration]

  **Verification:** `scripts/verify-overlay-ci-gate.sh verify-scripts` output contains one line per script in the family and its status; the line count equals `ls scripts/verify-*.sh | wc -l`.
  **Negative control:** Replace one script with `exit 1` in a scratch worktree: the mode must exit non-zero naming it. A mode that prints statuses but returns 0 regardless fails this control.

- [ ] 5.5 Run the metadata-cache mode and confirm the repository is byte-identical afterwards [spec: The metadata cache is reported and never gates] [integration]

  **Verification:** Before and after `scripts/verify-overlay-ci-gate.sh md5-cache`, `git status --porcelain` is identical and `test ! -e metadata/md5-cache` still holds — or, where the directory exists, its `find metadata/md5-cache -type f -print0 | sort -z | xargs -0 -r md5sum | md5sum` digest is identical — and the mode exits 0 with the difference printed as information.
  **Negative control:** With a difference injected in a scratch worktree the mode must still exit 0 and print it; a non-zero exit would make the cache a gate.

## 6. Regression sweep
- [ ] 6.1 Run the full overlay test suite and record the outcome against the baseline [spec: The overlay test suite gates the pipeline] [unit]

  **Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/ -q --tb=line` reports the same pass/fail set as 0.3's re-derived baseline, with any new failure named by node id and fixed rather than skipped (`git diff master..HEAD -- scripts/tests/` adds no `skip`, `xfail` or `pytest.mark.skip` to an existing test).
  **Negative control:** A new failure must change the result: introduce one in a scratch worktree and require the recorded set to differ. A sweep that reports "same as baseline" regardless has compared nothing.

- [ ] 6.2 Prove the final diff contains no write path and no metadata cache churn [spec: The pipeline never writes to the repository] [unit]

  **Verification:** `git diff --name-only master..HEAD` lists only `.gitlab-ci.yml`, `scripts/verify-overlay-ci-gate.sh`, `scripts/tests/test_overlay_ci_gate.py`, `docs/gentoo-ebuild-cheatsheet.md` and `openspec/changes/add-overlay-ci-gate/*`; `git diff --name-only master..HEAD -- 'metadata/md5-cache/' '*.ebuild' '*/Manifest'` is empty.
  **Negative control:** Run the same filter against a commit range known to touch ebuilds (`git diff --name-only master~20..master -- '*.ebuild'` is non-empty) so the empty result above is a real absence, not a filter that never matches.

- [ ] 6.3 Record that no CI evidence exists yet and that the first push is the real test [spec: The metadata cache is reported and never gates] [unit]

  **Verification:** The record exists (`rtk grep -n 'first push' openspec/changes/add-overlay-ci-gate/plan.md` returns it) and no artefact invents a run: `grep -cE 'pipeline #[0-9]+|job #[0-9]+' openspec/changes/add-overlay-ci-gate/*.md` is `0`, so no CI evidence is claimed before a push has actually run.
  **Negative control:** Add a fabricated run id to a scratch copy and the same grep returns non-zero — the control that the check can detect the claim it forbids.

## Rollback

Every task is a separate, independently revertible commit.

| Group | Reverts | Residual state |
|---|---|---|
| 0 Preconditions | none needed | baseline record only |
| 1 RED | revert last | tests only, no behaviour change |
| 2 Pipeline | revert together with group 3 | no pipeline, no local runner |
| 3 Local runner | revert together with group 2 | the scripts the pipeline called |
| 4 Documentation | independently revertible | docs only |
| 5 Live validation | no persisted state | nothing |
| 6 Regression sweep | no persisted state | nothing |

**Revert group 3 before group 2.** A pipeline that calls a runner script which
no longer exists is a pipeline that fails for the wrong reason. The safe
partial rollback is to revert the whole change with a single `git revert`,
because the pipeline never writes to the repository and therefore cannot leave
corrupt state behind. There is no database, cache or persisted state to
unwind, and `metadata/md5-cache/` is never touched by any task.
