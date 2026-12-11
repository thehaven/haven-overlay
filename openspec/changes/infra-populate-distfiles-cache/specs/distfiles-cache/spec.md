## ADDED Requirements

### Requirement: The fetch plan names only exact-version atoms

The plan SHALL be built from committed `DIST` entries, one single-quoted `'=category/package-version'` atom per line. Sets, bare categories, open-ended ranges and undigested atoms SHALL be refused.

**Expected state:** the plan exists in `${DISTDIR}` and every line is an exact quoted atom.
**Verification command:** `grep -cvE "^'=.*-[0-9]" "$(portageq distdir)/.haven-fetch-plan-"*`
**Rollback command:** `rm "$(portageq distdir)/.haven-fetch-plan-"*`
[CMP]

#### Scenario: A set or open-ended atom is refused before anything is fetched

- **WHEN** a plan line reading `@world` or `>=dev-util/opencode-plugin-quota-6.0.0` is submitted to the runner
- **THEN** the runner exits 2, prints `REFUSED: '<line>' is not an exact '=cat/pkg-ver' atom`, and `${DISTDIR}`'s file count is unchanged

#### Scenario: Ebuilds with nothing to fetch are excluded, not fetched optimistically

- **WHEN** the plan is generated across the 3,700 ebuilds of the overlay
- **THEN** it contains no line for any of the 281 manifests with no `DIST` entries and none for the 227 `git-r3` ebuilds, and the run summary counts both classes by name

### Requirement: A dry run precedes every fetch

The runner SHALL run `emerge --pretend --fetchonly --oneshot '<atom>'` for every plan line and record the output before the first real fetch. The dry run performs the repository layout fetch and may write into `${DISTDIR}`.

**Expected state:** one pretend section per plan line, in plan order.
**Verification command:** `grep -c "^=== '=" "$(portageq distdir)/.haven-fetch-pretend-"*` equals the plan's line count
**Rollback command:** `rm "$(portageq distdir)/.haven-fetch-pretend-"*`
[CMP]

#### Scenario: An atom with nothing left to fetch is recorded, not fetched

- **WHEN** an atom's dry-run output names no file that is absent from `${DISTDIR}`
- **THEN** the runner records it as `already-present`, runs no real fetch for it, and exits 0

### Requirement: Fetching is idempotent

A second run of an unchanged plan SHALL fetch nothing, leave the `${DISTDIR}` file count unchanged, and exit 0.

**Expected state:** the second run's report section records `fetched 0`.
**Verification command:** `ls -1 "$(portageq distdir)" | wc -l`, compared before and after
**Rollback command:** none required — an idempotent run changes nothing

#### Scenario: Re-running the plan fetches nothing and reports so

- **WHEN** the plan is executed a second time without changes
- **THEN** the run exits 0, its report section contains `fetched 0`, and the `${DISTDIR}` file count equals the first run's post-state

### Requirement: Fetching does not disturb installed packages

The runner SHALL record the sha256 of `/var/lib/portage/world` and the count of installed package directories before and after the run, and SHALL fail when either changes.

**Expected state:** both values are identical before and after.
**Verification command:** `sha256sum /var/lib/portage/world; find /var/db/pkg -mindepth 2 -maxdepth 2 -type d | wc -l`
**Rollback command:** none required — a conforming run installs and removes nothing
[CMP]

#### Scenario: A changed world file fails the run

- **WHEN** the world hash or the installed-package count differs between the before and after capture
- **THEN** the run exits 3, prints `INSTALLED-STATE-CHANGED: <world|pkgdb>` naming which value moved, and the report marks the run **failed**

### Requirement: Every attempt is recorded outside the repository with credentials redacted

The runner SHALL append one tab-separated row per distfile to `${DISTDIR}/.haven-fetch-report.tsv`. Neither that file, the plan, nor any committed artefact SHALL contain a URL with userinfo.

**Expected state:** the report is outside the repository and no URL in it carries a password.
**Verification command:** `grep -cE '://[^/@[:space:]]+:[^/@[:space:]]+@' "$(portageq distdir)/.haven-fetch-report.tsv"` returns 0
**Rollback command:** `rm "$(portageq distdir)/.haven-fetch-report.tsv"`
[SEC] [CMP]

#### Scenario: A mirror credential never reaches a file

- **WHEN** a fetch log line contains `https://user:secret@mirror.invalid/distfiles/x.tar.gz`
- **THEN** the report records `https://***@mirror.invalid/distfiles/x.tar.gz`, and the runner exits 4 with `UNREDACTED-URL` if a `user:password@` pair survives

#### Scenario: The run leaves the repository clean

- **WHEN** the runner completes any run, successful or not
- **THEN** `git status --porcelain` in the overlay prints nothing, because the plan, the pretend log and the report all live in `${DISTDIR}`

### Requirement: Post-change coverage is measured, not assumed

After the fetch the runner SHALL re-run `python3 scripts/tests/test_ebuild_prepare.py --list` and record the candidate count and per-reason skip counts.

**Expected state:** at least 1,100 candidates and at most 100 stale-version skips.
**Verification command:** `python3 scripts/tests/test_ebuild_prepare.py --list | tail -6`
**Rollback command:** `rm` the files the report marks `fetched`, then re-run `--list`
[CMP]

#### Scenario: A shortfall fails the change rather than being rounded away

- **WHEN** the post-fetch candidate count is below 1,100 or the stale-version skip class is above 100
- **THEN** the run exits 5 and prints `COVERAGE-SHORTFALL: candidates=<n> (target 1100), stale-skips=<n> (target 100)` with the measured numbers
