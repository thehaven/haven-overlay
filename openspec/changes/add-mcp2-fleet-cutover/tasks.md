# Tasks

Each task states how to verify completion and what a **negative** result would mean, so a passing
check is evidence rather than an absence of output. Phase 0 is recorded as done against its commit;
Phase 1 is in progress. No task in Phase 0–3 removes either mask line.

## Phase 0 — Dependency truth (DONE, `3b83cb09`)

- [x] 0.1 Make `dev-python/mcp-2.2.0` and `mcp-2.3.0` declare the 2.x dependency set: exact-pinned
  `~dev-python/mcp-types-2.x`, `>=dev-python/httpx2`, and drop `httpx`, `httpx-sse` and
  `pydantic-settings`.

  **Verification:** `grep -n 'mcp-types\|httpx' dev-python/mcp/mcp-2.3.0.ebuild` shows the
  `mcp-types` pin and `httpx2`, and no `httpx-sse` or `pydantic-settings` atom. **Negative
  control:** the same grep against `mcp-1.28.1.ebuild` still shows `httpx`, `httpx-sse` and
  `pydantic-settings`, proving the grep distinguishes the majors rather than matching nothing.

  (DONE 2026-12-08, `3b83cb09` — the 2.x sdists contain zero source references to
  `pydantic-settings`, so the dropped atoms were never exercised.)

- [x] 0.2 Make `dev-python/fastmcp` 4.x mirror `fastmcp-slim[client,server]`: `httpx2>=2.5.0`,
  `mcp>=2.2.0 <3.0.0`, `starlette>=1.0.1`, `pydantic>=2.12`, plus `griffelib`, `joserfc` and
  `certifi`.

  **Verification:** `sed -n '/^RDEPEND=/,/^)/p' dev-python/fastmcp/fastmcp-4.1.3.ebuild` shows each
  of those atoms. **Negative control:** `fastmcp-3.4.7.ebuild` must still declare
  `>=dev-python/mcp-1.24.0` with `<dev-python/mcp-2.0` and `httpx`, so the changed file is not
  simply the pattern the grep always finds.

  (DONE 2026-12-08, `3b83cb09` — `fastmcp-4.1.3` now declares `>=dev-python/mcp-2.2.0` with
  `<dev-python/mcp-3.0.0`, which is what makes the (fastmcp 4.x, mcp 2.x) pair the only valid one.)

- [x] 0.3 Correct the generator bug that wrote the package's own version into the `cyclopts` and
  `platformdirs` floors.

  **Verification:** the floors in the fastmcp 4.x ebuilds read `>=dev-python/cyclopts-4.0.0` and
  `>=dev-python/platformdirs-4.0.0`, not the packaged fastmcp version. **Negative control:** a
  floor equal to the fastmcp version (for example `>=dev-python/cyclopts-4.1.3`) fails the check,
  which is the exact defect the task repairs.

  (DONE 2026-12-08, `3b83cb09`.)

- [x] 0.4 Cap `PYTHON_COMPAT` at `python3_{12..14}` in `dev-python/mcp`, `dev-python/mcp-types` and
  `dev-python/fastmcp`.

  **SUPERSEDED 2026-12-09 — do not re-apply this cap.** `3b83cb09` applied it, and `027d06a4`
  (`chore(cleanup): repair 132 ebuilds`) rewrote all 18 ebuilds in those directories back to
  `python3_{12..15}`. The operator then retired the cap rather than defending it: `3aefa55f` makes
  `python3_{12..15}` the canonical range, and AGENTS.md "Python ebuild conventions" records that
  `ebuild-updater cleanup` files a narrow `PYTHON_COMPAT` as a `narrow-python-compat` defect and
  rewrites it, so a cap buys churn rather than stability. There is no live verification for this
  entry; the historical `grep -H 'PYTHON_COMPAT='` over the three directories now returns
  `python3_{12..15}` for every file, which is the correct state.

- [x] 0.5 Confirm `pkgcheck` is clean on the three directories.

  **Verification:** `pkgcheck scan dev-python/mcp dev-python/mcp-types dev-python/fastmcp` exits 0.
  **Negative control:** an ebuild with a missing `RDEPEND` atom must make the same command exit
  non-zero. Widening `PYTHON_COMPAT` is not a negative control here: pkgcheck does not enforce the
  range, and the range is canonical rather than capped (tasks 0.4 and 1.1, both superseded).

  (DONE 2026-12-08, `3b83cb09` — recorded as green in the Phase 0 commit. Re-run while preparing this
  change: `pkgcheck scan dev-python/mcp dev-python/mcp-types dev-python/fastmcp` exits 0, with
  warnings only (`BadDescription`, `RedundantVersion`, `VariableOrderWrong` on the fastmcp 4.x
  ebuilds). Note that pkgcheck does not enforce `PYTHON_COMPAT` ranges at all, which is why task 1.1
  proposed a purpose-built guard — a proposal the operator retired on 2026-12-09.)

## Phase 1 — The mesh port (IN PROGRESS)

- [x] 1.1 **SUPERSEDED 2026-12-09 — withdraw the `PYTHON_COMPAT` cap; there is nothing to restore
  and no guard to write.** The task proposed restoring the cap in `dev-python/mcp`,
  `dev-python/mcp-types` and `dev-python/fastmcp` and adding a test that fails when a bulk repair
  widens it again.

  The cap was applied by `3b83cb09` and reverted across all 18 ebuilds by `027d06a4`
  (`chore(cleanup): repair 132 ebuilds`), which is why a guard was proposed at all. The operator
  then retired the constraint instead of defending it: `3aefa55f` makes `python3_{12..15}` the
  canonical range, and AGENTS.md "Python ebuild conventions" records that `ebuild-updater cleanup`
  files any ebuild whose `PYTHON_COMPAT` omits a supported target as a `narrow-python-compat` defect
  and rewrites it to the full range — so a re-applied cap is reverted by design and a guard on it
  would fail the next cleanup run.

  The `PYTHON_COMPAT` clause is withdrawn: no ebuild in the three directories is to be capped, no
  guard test is added, and no verification or negative control applies. The task is retained rather
  than deleted so the `3b83cb09` → `027d06a4` regression is not rediscovered and the cap is not
  re-proposed.

- [ ] 1.2 Port `app-admin/mcp-mesh` to dual compatibility as one patch, `files/mcp-mesh-0.25.1-mcp2-compat.patch`,
  importing only APIs present in both `1.28.1` and `2.3.0`.

  **Verification:** the patch applies to the `mcp-mesh-v0.25.1.tar.gz` sdist and changes the
  `src/mcp_mesh/mcp_frontend.py:34` `mcp.server.fastmcp` import and `:35` `mcp.types` import without
  introducing a version branch that is only correct for one major. **Negative control:** apply the
  patch and check that no unconditional `mcp.server.mcpserver` or `_lowlevel_server` reference
  remains reachable on 1.28.1 — an unpatched call site must be detected, not assumed absent.

- [ ] 1.3 Compensate the four API deltas rather than swapping the import name: the Streamable HTTP
  transport parameters (`streamable_http_path`, `event_store`, `retry_interval`, `transport_security`)
  now belong to `streamable_http_app()`; `_mcp_server` became `_lowlevel_server`; `get_capabilities`
  gained `extensions` and `protocol_version`; `list_tools` re-registration semantics changed.

  **Verification:** construct the front end under `mcp 1.28.1` with all four compensations present,
  and record which of the four the construction actually exercises. The patch is its own evidence
  that four were needed rather than one: it wraps the import in a `try` on `mcp.server.mcpserver`
  with a `mcp.server.fastmcp` fallback, binds the transport parameters through
  `functools.partial` on `streamable_http_app`, resolves `_lowlevel_server` with a `_mcp_server`
  fallback, and forwards keyword arguments through `get_capabilities`. **Negative control:** revert
  each compensation individually and confirm the construction fails or misbehaves under the major
  that needs it — if reverting a compensation changes nothing, the compensation is unproven and the
  reason for it is unverified.

- [ ] 1.4 Prove the port on `mcp 1.28.1`: the server constructs and exposes 12 tools.

  **Verification:** run the construction check against `mcp 1.28.1` and record the tool count. **Negative
  control:** the same check against the unpatched 0.25.1 source under the same interpreter must fail
  or expose a different surface, proving the check observes the patch.

- [ ] 1.5 Prove the same patch on `mcp 2.3.0`: the server constructs and exposes 12 tools.

  **Verification:** run the identical check against `mcp 2.3.0` and record the tool count. **Negative
  control:** run it against the unpatched source on `2.3.0` and confirm it dies at the
  `ModuleNotFoundError` raised by the tombstone `mcp.server.fastmcp` module — this is what
  distinguishes "the patch works" from "the test never imported the old path".

  Both 1.4 and 1.5 must pass before 3.1 may be signed off. A proof on one major is not a
  dual-compatibility proof.

- [ ] 1.6 Package the port as a revision of `app-admin/mcp-mesh`, keeping the `<dev-python/mcp-2`
  bound in that revision.

  **Verification:** `grep -n 'dev-python/mcp' app-admin/mcp-mesh/<new revision>.ebuild` shows the
  bare atom and the `<dev-python/mcp-2` line still present, and the ebuild references the compat
  patch in `PATCHES`. **Negative control:** the retired versions must be unchanged, so the change is
  a new revision rather than a rewrite of installed history.

  The bound is retained deliberately, and this is the design point rather than an oversight: the
  patched revision has to install on a fleet that is still on mcp 1.x, so it cannot declare mcp 2.x
  as its only option. Removing the bound is a Phase 5 step (task 5.2) tied to the mask lift, not a
  Phase 1 step.

- [ ] 1.7 Confirm the patched revision still parses and passes `pkgcheck`.

  **Verification:** `ebuild app-admin/mcp-mesh/<new revision>.ebuild info` reaches `pkg_info()`, and
  `pkgcheck scan app-admin/mcp-mesh` exits 0. **Negative control:** a revision that names the patch
  without installing it into `files/` must fail the scan — the same defect as
  `serena-agent-2.1.0` in task 2.6.

## Phase 2 — Inventory and honest declarations

- [ ] 2.1 Reproduce the consumer denominator and record the command with the number.

  **Verification:** `grep -rl 'dev-python/mcp' --include='*.ebuild' .` returns 181 files;
  excluding `dev-python/mcp/mcp-2.2.0.ebuild` and `mcp-2.3.0.ebuild` (which name
  `dev-python/mcp-types`) returns 179, spanning 33 packages. **Negative control:** the count must
  change by exactly one when a known consumer ebuild is renamed, proving the query is counting
  ebuild files rather than something incidental.

- [ ] 2.2 Classify the 179 consumer files against that denominator, and record coverage as a number.

  **Verification:** every class entry names the ebuild file it came from and the evidence used
  (upstream `pyproject.toml` at the packaged tag, or a source import). The report states how many of
  the 179 are classified. **Negative control:** re-run the survey's own criteria against a file known
  to be unclassified; if it lands in a class without new evidence, the classification method is
  reproducing the original survey's defect and must be discarded.

  The prior survey's A/B/C/D split (5/1/8/21) covers 35 and stays **[unverified]** until this task
  reproduces it. Do not reconcile the two numbers by assumption.

- [ ] 2.3 Give every package that must stay on one major an explicit upper bound.

  **Verification:** for each such package, the current-version ebuild declares a
  `<dev-python/mcp-…` or `<dev-python/fastmcp-…` bound, and `emerge --pretend` resolves it to the
  intended major. **Negative control:** a package left with a bare atom must be reported, not
  silently counted as done — 90 of the 179 files are in that state today.

- [ ] 2.4 Correct the `dev-util/mcp-proxy-for-aws` declaration: upstream 2.0.0 and 2.0.1 require
  `fastmcp>=4.0.3,<5`, while the in-tree 2.0.1 ebuild declares `>=fastmcp-3.2 <fastmcp-3.5`.

  **Verification:** the ebuild's declared range matches upstream's `pyproject.toml` at the packaged
  tag, and its comment no longer claims upstream declares 3.2–3.5. **Negative control:** the
  `1.7.0` and `1.8.0` ebuilds, whose upstream genuinely declares the 3.2–3.5 range, must be left
  unchanged — if the correction is applied to them too, the change is pattern-matching rather than
  reading each tag.

  This atom cannot resolve faithfully until the `fastmcp-4` mask line lifts, so record it as blocked
  on Phase 4 rather than loosening the declaration to make it resolve.

- [ ] 2.5 Resolve `dev-python/mcp` 2.0.0, 2.1.0 and 2.1.1: bump to a version whose `mcp-types` the
  overlay packages, or remove.

  **Verification:** the overlay packages `dev-python/mcp-types` 2.2.0 and 2.3.0 only; every remaining
  `dev-python/mcp` 2.x ebuild declares a `mcp-types` version that exists in the tree. **Negative
  control:** any remaining ebuild that declares `httpx`, `httpx-sse` or `pydantic-settings` while
  claiming to be a 2.x package must fail the check.

- [ ] 2.6 Repair `dev-python/serena-agent-2.1.0`, whose `PATCHES` names
  `serena-agent-2.1.0-mcp-1.x-compat.patch` while `files/` contains only the 2.0.0 variant.

  **Verification:** every file named in `PATCHES` exists in `dev-python/serena-agent/files/`, and
  `ebuild dev-python/serena-agent/serena-agent-2.1.0.ebuild info` reaches `pkg_info()`.
  **Negative control:** the check must fail against the current tree, which is the defect being
  repaired — if it passes today, the check is looking in the wrong place.

- [ ] 2.7 Confirm `dev-python/httpx2` needs no packaging work in this overlay.

  **Verification:** `ls /usr/portage/dev-python/httpx2/*.ebuild` shows the `::gentoo` versions
  (2.15.1, 2.16.0, 2.16.2), and no `dev-python/httpx2` directory exists in the overlay. **Negative
  control:** if the overlay gains an `httpx2` atom, this task's premise is stale and the duplicate
  pre-flight must be re-run before anything depends on it.

## Phase 3 — Gate

- [ ] 3.1 Gate on the dual-compat proof: tasks 1.4 and 1.5 both pass, with the tool count recorded
  for each major.

  **Verification:** the recorded evidence names both interpreters and both tool counts. **Negative
  control:** a proof on one major only must be rejected as insufficient — that is the whole point of
  the gate.

- [ ] 3.2 Gate on inventory coverage: task 2.2 has classified the fleet against the 179 denominator
  and the coverage number is stated.

  **Verification:** the report states coverage as a fraction of 179, not of 35. **Negative control:**
  a coverage figure that cannot be recomputed from the recorded per-file evidence fails the gate.

- [ ] 3.3 Gate on the smoke set against the **1.x** fleet: `mcp-mesh doctor`, `scripts/verify-mcp.sh`,
  and every packaged MCP server starting.

  **Verification:** all three pass while both mask lines are still present, so the baseline is known
  before the swap. **Negative control:** a server that is absent rather than broken must be reported
  as not checked, never as passing — an empty result is not a result.

- [ ] 3.4 Gate on the rollback being executable from the written instructions alone.

  **Verification:** the instructions name `/etc/portage/package.mask:20` and `:22` with their atoms,
  and a dry run of the reverse swap on a test host restores the 1.x pair. **Negative control:** if
  the instructions require rediscovering which line was which, the rollback is not recorded.

- [ ] 3.5 Confirm no mask line has been touched in Phases 0–3.

  **Verification:** `grep -n 'dev-python/mcp\|dev-python/fastmcp' /etc/portage/package.mask` still
  returns `:20 >=dev-python/mcp-2.0.0` and `:22 >=dev-python/fastmcp-4.0.0`. **Negative control:** a
  missing line at this point fails the gate; there is no partial credit for "it resolved anyway".

## Phase 4 — Swap

- [ ] 4.1 Lift the `>=dev-python/fastmcp-4.0.0` line on one host only, and verify the resulting
  (fastmcp, mcp) pair.

  **Verification:** `emerge --pretend` on that host resolves to a valid pair — fastmcp 4.x with
  mcp 2.x — and never a mixed pair. **Negative control:** a resolution that pairs fastmcp 3.4.7 with
  mcp 2.x is a hard failure; `fastmcp-3.4.7` declares `<dev-python/mcp-2.0` precisely to prevent it.

- [ ] 4.2 Lift the `>=dev-python/mcp-2.0.0` line on that host, after 4.1 is verified.

  **Verification:** the same host resolves mcp 2.x with fastmcp 4.x, and `emerge --pretend` reports
  no conflict. **Negative control:** lifting 4.2 before 4.1 must be refused and recorded as refused
  — the order is the control.

- [ ] 4.3 Rebuild every package the two swaps touched and re-run `pkgcheck` on the affected
  directories.

  **Verification:** the rebuild completes and `pkgcheck` exits 0 on the rebuilt set. **Negative
  control:** a package that resolves but fails to rebuild must be reported, not skipped; the
  `starlette` rebuild risk (fastmcp 4.x requires `>=1.0.1`) is checked here rather than assumed.

- [ ] 4.4 Run the full smoke set against the **2.x** fleet and compare it with the Phase 3 baseline.

  **Verification:** `mcp-mesh doctor`, `scripts/verify-mcp.sh` and every server start, with the
  result compared against 3.3 rather than merely observed to pass. **Negative control:** a
  difference in the doctor output must be explained per line; the AWS change established that a
  pre-existing failure is proven pre-existing by a differential run, not by assumption.

- [ ] 4.5 Cut the mesh host over first, and record whether a maintenance window or a staged
  interpreter was used.

  **Verification:** the operator's tooling mounts and calls a server through the mesh on mcp 2.x
  before any other host is swapped. **Negative control:** if the mesh host is swapped last, the
  ordering decision in D7 has been ignored and the cutover has no early-warning surface.

- [ ] 4.6 Prove the cutover on `dev-util/mcp-server-linkedin-4.32.0`, whose faithful declaration
  cannot be satisfied while either mask line stands.

  It declares upstream's range faithfully — `>=dev-python/mcp-2.3.0` with `<dev-python/mcp-2.4`,
  and `>=dev-python/fastmcp-4.1.3` with `<dev-python/fastmcp-4.3` (the fastmcp floor is 4.1.3, not
  upstream's `4.2.0`, because 4.1.3 is the newest fastmcp in the tree and was proven to import all
  112 submodules and build the server) — and both atoms are blocked today by
  `/etc/portage/package.mask:20` (`>=dev-python/mcp-2.0.0`) and `:22`
  (`>=dev-python/fastmcp-4.0.0`). Each line independently blocks one of its two atoms, which makes
  this the concrete acceptance case for the phase rather than an illustrative one.

  **Verification:** after 4.1 and 4.2, `sudo -n emerge --pretend --autounmask-write=n
  '=dev-util/mcp-server-linkedin-4.32.0'` resolves to `dev-python/mcp-2.3.x` and
  `dev-python/fastmcp-4.1.3` with no `masked by: package.mask` line naming either atom, and the
  installed console script runs: `LOG_LEVEL=INFO mcp-server-linkedin --help` exits 0. **Negative
  control:** restore either mask line, repeat the identical `emerge --pretend`, and it must fail
  naming that masked atom — `>=dev-python/mcp-2.3.0` for line 20, `>=dev-python/fastmcp-4.1.3` for
  line 22. A `--pretend` that resolves with a mask line restored is not observing the mask, and the
  check is then passing vacuously.

## Phase 5 — Settle

- [ ] 5.1 Record the post-cutover state: which major each host runs, and which mask lines remain.

  **Verification:** the recorded state matches `grep` of the live mask file and the resolved atom on
  each host. **Negative control:** a state entry that cannot be reproduced from a command output is
  [unverified] and must be labelled as such.

- [ ] 5.2 Remove the `mcp<2` bounds that exist only because of the mask, where upstream supports 2.x —
  including `app-admin/mcp-mesh`'s own bound (task 1.6), which is retained through Phases 1–4 on
  purpose.

  **Verification:** each removed bound is paired with upstream evidence that 2.x is supported, and
  its ebuild still resolves. **Negative control:** a bound removed without upstream evidence must be
  reverted — that is exactly the unfaithful-declaration defect task 2.4 repairs.

- [ ] 5.3 Confirm the rollback still works after 5.2, and keep it written down.

  **Verification:** the two mask lines and the rebuild still return a host to the 1.x pair, and the
  mesh keeps the dual-compat patch throughout. **Negative control:** if 5.2 removed the bounds the
  rollback depended on, the rollback is broken and 5.2 is incomplete.

- [ ] 5.4 File the follow-ups: permanent patches for abandoned upstreams, upstream fixes owed for the
  four deltas, and `mcp-types` coverage for the versions the overlay skips.

  **Verification:** each follow-up names the package and the evidence, and is filed where the work
  will be seen. **Negative control:** a follow-up with no evidence is a rumour; do not file it.

## Workflow follow-up

- The survey's A/B/C/D split should become a checked-in artefact with its query, so the next change
  does not have to re-derive the denominator. Until then it stays [unverified] here.
- The `PYTHON_COMPAT` episode (`3b83cb09` applied a cap, `027d06a4` reverted it) is the second
  bulk-repair incident that silently relaxed a deliberate constraint. The cap was retired on
  2026-12-09 (`3aefa55f`, canonical `python3_{12..15}`), so the guard proposed in task 1.1 is
  withdrawn; whether the cleanup tool should touch `PYTHON_COMPAT` at all is a question for that
  tool's owner, not for this change.
- `dev-util/mcp-proxy-for-aws` 2.0.1 demonstrates that a bump can carry a stale dependency block
  forward. A bump-time check that compares the new tag's `pyproject.toml` against the ebuild's
  declaration is the general fix and is not implemented by this change.
