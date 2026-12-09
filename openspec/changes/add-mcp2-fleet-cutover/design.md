# Design

## Context

Four facts drive this design.

1. **The two majors are the same distribution, so the choice is exclusive.** Both release `mcp`,
   both install the top-level `mcp` package, and both ebuilds declare `SLOT="0"`. There is no
   side-by-side layout to design, no relocated prefix to negotiate, and no co-installation to test:
   a host is on 1.x or on 2.x, and the transition is a swap. That single fact eliminates an entire
   family of options (parallel install, per-consumer venv, dual-slot atom) and makes the rollback
   the same swap in reverse.

2. **The 2.x break is designed to be diagnosable, not merely fatal.** `src/mcp/server/fastmcp.py`
   in `v2.3.0` exists solely to raise `ModuleNotFoundError` with a message naming the rename and the
   migration guide, because a bare "No module named 'mcp.server.fastmcp'" gave v1 code no hint that
   the installed SDK had changed major. The failure is therefore cheap to detect (import fails) and
   expensive to fix (the call site must be rewritten against a renamed class with changed
   constructor and capability semantics).

3. **The mask, not the ebuilds, is the current control — and it is host state.**
   `/etc/portage/package.mask:20` and `:22` hold the fleet on the 1.x pair. 90 of the 179 consumer
   ebuild files declare no upper bound at all, so if the mask disappears, resolution is free to
   select mcp 2.x for consumers that never declared a range. The control that matters most is the
   one with the least review.

4. **One patch, two majors, proven by construction.** The mesh port is dual-compatible: the same
   source imports and constructs a working `mcp-mesh` front end with 12 tools under both
   `mcp 1.28.1` and `mcp 2.3.0`. That is the only approach that lets the ebuild serve a fleet that is
   mid-cutover without maintaining two ebuilds against the same atom — and because the majors cannot
   coexist, an ebuild that only works on one major cannot be installed on a host that has not yet
   swapped.

## Goals

- The fleet can move to mcp 2.x without a window in which a packaged consumer is unimportable and
  without a second atom for the same upstream.
- Every packaged 2.x ebuild declares what upstream actually declares, verified per version against
  that version's sdist.
- `PYTHON_COMPAT` uses the canonical `python3_{12..15}` range in `dev-python/mcp`,
  `dev-python/mcp-types` and `dev-python/fastmcp`. The `python3_{12..14}` cap applied by `3b83cb09`
  was superseded by the operator on 2026-12-09 (`3aefa55f`), so this change restores neither the cap
  nor a guard for it.
- No packaged consumer is left importing `mcp.server.fastmcp` unguarded against a major that removed
  it; where a consumer cannot be ported, its ebuild declares the bound that keeps it on its major.
- The mask is lifted only after the port and inventory gates, in an order that keeps every host on a
  valid (fastmcp, mcp) pair at every step.
- Rollback is executable from two lines and a rebuild.

## Non-Goals

- Publishing mcp 2.x to the Gentoo tree, or changing `::gentoo` policy.
- Packaging `dev-python/mcp-types` 2.0.0, 2.1.0 or 2.1.1 to make the three unfaithful mcp ebuilds
  resolvable. The overlay packages what upstream shipped; inventing atoms to keep an old declaration
  alive is the opposite of the dependency-faithfulness requirement.
- Porting consumers whose upstream has not moved. Their correct state is an upper bound, not a patch
  the overlay maintains forever.
- Refactoring `mcp-mesh`'s architecture while porting it. The port's contract is "same behaviour on
  both majors", not "better behaviour on 2.x".
- Choosing the cutover window. That is an operator scheduling decision; this change states what the
  window must contain, not when it happens.

## Decisions

### D1 — The majors are declared mutually exclusive; no parallel-install path is designed

No `SLOT` bump, no relocated module path, no per-consumer virtualenv. `dev-python/mcp` stays
`SLOT="0"` for both majors and a host installs exactly one.

*Rejected:* `SLOT="2"` with a renamed install prefix — the top-level `mcp` module name is fixed by
upstream, so two slots would still collide on `site-packages/mcp` unless the ebuild rewrote import
paths, which would then diverge from every consumer's upstream expectations. *Rejected:* bundling a
private mcp into each consumer — that multiplies the file-collision surface and makes a security
update a per-package rebuild.

The consequence is accepted deliberately: the cutover is atomic per host, and the rollback is the
reverse swap.

### D2 — Every 2.x ebuild declares its upstream dependency set faithfully, per version

Phase 0 established the pattern on `2.2.0` and `2.3.0`: exact-pinned `dev-python/mcp-types` matching
the release, `dev-python/httpx2` in place of `httpx`/`httpx-sse`, and `pydantic-settings` dropped
because the 2.x sdists contain no source reference to it. Those two ebuilds are the reference shape.

`2.0.0`, `2.1.0` and `2.1.1` do not match it: they still declare the 1.x set and name neither
`mcp-types` nor `httpx2`, although upstream declares `httpx2>=2.5.0` and `mcp-types=={{ version }}`
at all three tags. They are resolved by bumping to a packaged `mcp-types` version or by removal —
never by adding a declaration the overlay cannot satisfy.

*Rejected:* leaving the three ebuilds as they are. A wrong dependency declaration that happens to
resolve is worse than a masked one: it looks checked, and it is the state the `mcp-proxy-for-aws`
2.0.1 bump already demonstrates going wrong.

`dev-python/httpx2` needs no packaging work: it is `::gentoo`'s `dev-python/httpx2`, with 2.15.1,
2.16.0 and 2.16.2 in tree.

### D3 — `PYTHON_COMPAT` stays canonical at `python3_{12..15}`; the `python3_{12..14}` cap is superseded

The cap was applied to `dev-python/mcp`, `dev-python/mcp-types` and `dev-python/fastmcp` by
`3b83cb09` and reverted across all 18 ebuilds in those directories by `027d06a4`, a mechanical
"repair 132 ebuilds" sweep. It was then retired as policy on 2026-12-09: `3aefa55f` makes
`python3_{12..15}` the canonical range, and AGENTS.md "Python ebuild conventions" records that
`ebuild-updater cleanup` files any ebuild whose `PYTHON_COMPAT` omits a supported target as a
`narrow-python-compat` defect and rewrites it to the full range.

The design decision is therefore *not* to re-apply the cap, and not to write a guard for it. A guard
would defend a constraint the tree-wide tooling is designed to remove: every occurrence of it would
be rewritten by the next cleanup pass, and the guard would then fail on the tool's own output.

*Rejected:* restoring the cap with a guard — `027d06a4` is the second bulk repair to relax a
deliberate constraint, but the operator's answer is the canonical range, and a guard against the
tool's policy is a test that cannot stay green. *Rejected:* capping defensively because the webhost's
frozen `/usr/portage` was believed to reject `python3_15` — that workaround cannot hold while the
cleanup pass rewrites it; if the webhost tree genuinely rejects the implementation, the fix belongs
in that tree, not in a per-ebuild cap.

### D4 — Dual compatibility is proven on both majors before the mask is touched

`app-admin/mcp-mesh` gets one patch that imports only APIs present in both `1.28.1` and `2.3.0`. The
acceptance evidence is a construction check on both majors — the server builds its tool surface with
12 tools on each — not a successful import on one.

The port is not a name swap, and the design records why, because "just change the import" is the
obvious wrong estimate. Four deltas required compensation:

1. Streamable HTTP transport constructor parameters — `streamable_http_path`, `event_store`,
   `retry_interval`, `transport_security` — moved to `streamable_http_app()`.
2. `_mcp_server` was renamed `_lowlevel_server` (present as `self._lowlevel_server` in
   `src/mcp/server/mcpserver/server.py` at `v2.3.0`).
3. `get_capabilities` gained `extensions` (and `protocol_version`), changing the shape a caller must
   pass and may receive.
4. `list_tools` re-registration semantics changed.

Deltas 2 and 3 are mechanically verifiable against the `v2.3.0` sources; delta 1 and 4 are visible in
the patch itself, which binds the transport parameters with `functools.partial` on
`streamable_http_app` and guards `list_tools` re-registration with a comment naming the change. The
significance is the count: four compensations in a single consumer is the calibration for how deep the
long tail may be, and it is why D6 exists.

The patched revision deliberately **keeps** its `<dev-python/mcp-2` bound. That looks like a
contradiction of the port's purpose and is the opposite: the revision has to install on a fleet that
is still on mcp 1.x, so declaring mcp 2.x as its only option would make it uninstallable exactly
during the transition it exists to enable. The bound is removed only after the mask lifts.

*Rejected:* an unconditional `import mcp.server.mcpserver` with a version branch at every call site —
a branch is only correct if every call site is fixed, and a missed one fails at runtime rather than
import. *Rejected:* two ebuilds, one per major — the majors cannot coexist, so the ebuild for the
major the host is not on is uninstallable exactly when it is needed.

### D5 — The mask is lifted in pair order: `fastmcp` before `mcp`

`fastmcp-3.4.7` declares `>=dev-python/mcp-1.24.0` with `<dev-python/mcp-2.0`; `fastmcp-4.1.3`
declares `>=dev-python/mcp-2.2.0` with `<dev-python/mcp-3.0.0`. The valid pairs are (fastmcp 3.x,
mcp 1.x) and (fastmcp 4.x, mcp 2.x); there is no valid mixed pair. Lifting the `mcp` line first would
leave every host that resolves fastmcp 3.4.7 with an unsatisfiable pair, and lifting both at once
gives no intermediate state to inspect.

So the order is: `fastmcp` line removed only after the fleet's fastmcp consumers are known to have
4.x available and the mesh port is proven; `mcp` line removed only after the fastmcp line is gone and
the inventory gate has passed.

*Rejected:* lifting both in one commit for atomicity. Atomic in git, not atomic on a host, and it
removes the one step that proves the pairs.

### D6 — Consumer state is established from evidence, and unverified classes stay labelled

The change carries the 179-file denominator and the 33-package count because both are reproducible
from the repository. It carries the survey's A/B/C/D split as **[unverified]** because the five
numbers sum to 35, no inventory artefact is checked in, and no recorded query produces them. Named
members appear only where the claim is reproducible from the repository or a URL.

*Rejected:* presenting the split as the plan's foundation. A plan built on a fifth of the fleet
would give false coverage: the 144 unclassified files are exactly where the abandoned upstreams are.
*Rejected:* withholding the split entirely. It is a useful lead, and it is labelled as one.

### D7 — The mesh cutover is scheduled as a maintenance window, not a background bump

`app-admin/mcp-mesh` is the transport the operator's agent tooling mounts every MCP server through.
Because the majors cannot coexist, a host either has a working mesh on one major or no mesh. The
cutover therefore needs either a maintenance window or a staged interpreter (a second host or
session that keeps a working mesh while the first is swapped), and the choice is an operator
decision recorded as an open question rather than assumed.

*Rejected:* cutting the mesh over last, after every consumer, on the assumption that it will then be
a formality. The mesh is the one consumer whose breakage is felt immediately and by the operator
personally, so it is the one that should be proven first, not last.

### D8 — Acceptance is the smoke set, not a clean resolution

The gate is `mcp-mesh doctor`, `scripts/verify-mcp.sh`, and every packaged MCP server starting. A
resolution that installs a major the servers cannot run is a passing check that proves nothing;
"no dependency conflicts" is exactly what a wrong declaration can also produce.

*Rejected:* treating an empty `emerge --pretend` conflict list as success — it is evidence about the
solver, not about the software.

### D9 — Rollback is re-masking both lines and rebuilding

Restore `/etc/portage/package.mask:20` and `:22`, then rebuild the packages the swap touched. No
data migration, no down-migration script, no state to reconcile: the 1.x and 2.x packages are
different files under the same names, so the reverse swap is exactly as mechanical as the forward
one. The rollback is recorded with the line numbers because the mask is host state that this
repository does not own.

*Rejected:* a rollback that depends on the mesh patch being revertable first. The patch is dual-
compatible by construction, so a rolled-back host can keep the patched mesh on mcp 1.x — which is
the point of D4, and the reason the rollback does not need to sequence the mesh separately.

## Risks and trade-offs

| Risk | Mitigation |
|---|---|
| `starlette>=1.0.1` (required by fastmcp 4.1.3) is said to imply `FastAPI>=0.133` and to drag unrelated packages in | The resolver evidence does not currently show a block: `::gentoo` already ships `starlette-1.9.0`, `::gentoo`'s `fastapi-0.163.1` declares only `starlette>=0.46.0` with no upper bound, and the overlay's `fastapi-0.166.0` declares a bare `dev-python/starlette` atom — so the "drag" is a rebuild/ABI concern rather than an unsatisfiable range. The `FastAPI>=0.133` half of the claim is **[unverified]** and is carried as a risk, not a fact; the Phase 4 rebuild checks it |
| The dual-compat approach needed **four** call-site compensations, not one name swap, so other consumers may need similar depth | D4 records the four deltas explicitly; the inventory gate (Phase 2) samples the tail and reports the compensations found, so the estimate is replaced by observations before the mask moves |
| The long tail may contain abandoned upstreams that need permanent patches | An upper bound is the accepted outcome in that case (D6); a permanent patch is a decision for the owner, not a default. The 90 unbounded ebuild files are the priority list |
| `app-admin/mcp-mesh` is the transport the operator's own agent tooling runs through, so the cutover needs a maintenance window or a staged interpreter | D7 makes that an explicit operator decision; the port is proven on 1.28.1 before 2.3.0 is installed on any host |
| The mask currently also strands packages whose upstream already requires mcp 2 (`hermes`, `serena-agent`, `mcp-server-linkedin`, `litellm-admin-mcp`) | Each is named with its verified declaration in the proposal; lifting the mask is what unblocks them, so the risk is a cost of delay rather than of the cutover |
| A bulk repair (`027d06a4`) already reverted a deliberate `PYTHON_COMPAT` cap once | The cap is superseded rather than defended (D3): `python3_{12..15}` is canonical per `3aefa55f`, so there is no cap to regress and no guard to maintain |
| `mcp-proxy-for-aws` 2.0.1 declares `fastmcp>=3.2,<3.5` while upstream declares `fastmcp>=4.0.3,<5` | The unfaithful declaration is recorded and corrected as part of Phase 2; it is also the worked example of why D2 exists. Its upstream range cannot resolve until the fastmcp mask line lifts |
| The mask itself is host state that this repository does not own | D9 records the exact file and line numbers; the change states them so the rollback is executable without rediscovery |
| A consumer that silently imports `mcp.server.fastmcp` inside a function fails at runtime, not at install | The smoke set (D8) starts every server rather than only importing it, and `scripts/verify-mcp.sh` is the recorded harness |
| The survey's A/B/C/D split covers at most 35 of 179 files | D6 labels it [unverified] and no decision depends on it; Phase 2 reports coverage against the 179 denominator |
| Lifting the mask in the wrong order leaves hosts on an invalid (fastmcp, mcp) pair | D5 fixes the order and Phase 4 verifies the pair after each line |

## Migration Plan

**Phase 0 — Dependency truth (DONE, `3b83cb09`).** `dev-python/mcp-2.2.0` and `2.3.0` declare
`~dev-python/mcp-types-2.x` and `>=dev-python/httpx2` and drop `httpx`, `httpx-sse` and
`pydantic-settings`; `dev-python/fastmcp` 4.x mirrors `fastmcp-slim[client,server]`; a generator bug
that wrote the package's own version into the `cyclopts`/`platformdirs` floors is corrected;
`PYTHON_COMPAT` was capped at `python3_{12..14}` in `dev-python/mcp`, `dev-python/mcp-types` and
`dev-python/fastmcp`; the cap did not survive `027d06a4` and was superseded by the canonical
`python3_{12..15}` range on 2026-12-09 (`3aefa55f`), so it is not a Phase 1 task.

**Phase 1 — The mesh port (IN PROGRESS).** Port `app-admin/mcp-mesh` with one dual-compatible patch,
prove construction on `mcp 1.28.1` and on `mcp 2.3.0`, then package it as a revision (in progress as
`mcp-mesh-0.25.1-r2` with `files/mcp-mesh-0.25.1-mcp2-compat.patch`).

**Phase 2 — Inventory and declarations.** Classify the 179 consumer files against the stated
denominator; record compensations and abandoned upstreams; give every package that needs to stay on
one major an explicit upper bound; correct the `mcp-proxy-for-aws` declaration and resolve
`mcp-2.0.0`/`2.1.0`/`2.1.1`. Nothing is masked or unmasked in this phase.

**Phase 3 — Gate.** The dual-compat proof, the inventory coverage, and the smoke set on the 1.x
fleet. The mask lines are still present. This is the last phase in which the fleet is on a known
major.

**Phase 4 — Swap.** Lift the `fastmcp` mask line, verify the pair, lift the `mcp` mask line, verify
the pair, then rebuild every package the two swaps touched and run the smoke set on the 2.x fleet.
One host first; the mesh host is the first host, not the last.

**Phase 5 — Settle.** Record the new state, remove the now-dead `mcp<2` bounds that exist only
because of the mask where upstream supports 2.x, confirm the rollback still works from the written
instructions, and file the follow-ups (permanent patches, upstream fixes, `mcp-types` coverage).

**Rollback.** Reinstate `/etc/portage/package.mask:20` (`>=dev-python/mcp-2.0.0`) and `:22`
(`>=dev-python/fastmcp-4.0.0`), then rebuild the swapped packages. The mesh keeps the dual-compat
patch on 1.x by construction, so no separate mesh rollback is required.

## Open Questions

None of these changes the approach, the specification or the task list.

1. **Window or staged interpreter?** Which of the two the operator prefers determines whether the
   mesh host is cut over in place or alongside a second host/session. Both satisfy D7; neither is
   assumed here.
2. **Permanent patch or permanent mask for abandoned upstreams?** The Phase 2 inventory will name
   them; whether the overlay carries a patch forever is the owner's call, and the spec permits
   either as long as the declaration is honest.
3. **How much of the long tail is already 2-compatible?** The survey says a fifth of the fleet has
   been looked at. Phase 2 measures the rest rather than extrapolating from it.
