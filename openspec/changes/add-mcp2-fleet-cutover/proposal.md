# Proposal

## Why

1. **The fleet is pinned below two majors by two lines in host state, not in this repository.**
   `/etc/portage/package.mask:20` masks `>=dev-python/mcp-2.0.0` and `:22` masks
   `>=dev-python/fastmcp-4.0.0`. Neither line is version-controlled here, so the constraint that
   decides which MCP SDK the entire fleet runs is invisible to review, to CI, and to the ebuild
   updater. Every host that resolves `dev-python/mcp` today gets the 1.x line because of a file the
   overlay does not own.

2. **mcp 2.x is not an API-compatible upgrade, and it fails loudly at import.** `FastMCP` became
   `mcp.server.mcpserver.MCPServer`. In `v2.3.0`, `src/mcp/server/fastmcp.py` is a tombstone
   containing only a docstring and a `raise ModuleNotFoundError` whose message points at
   `https://py.sdk.modelcontextprotocol.io/v2/migration/#fastmcp-renamed-to-mcpserver` and advises
   pinning `mcp<2` to keep v1 code running. Any consumer that imports the old path dies at import
   — before it can be exercised, and with a message that names the major-to-major break.

3. **The two majors cannot be installed side by side, so there is no staged escape.** Both release
   the distribution `mcp`, both install the same top-level `mcp` module, and both ebuilds declare
   `SLOT="0"` (`mcp-1.28.1.ebuild`, `mcp-2.3.0.ebuild`). SLOT does not relocate files: two owners of
   `site-packages/mcp` is a file collision, not a co-installation. The cutover is therefore a
   fleet-wide atom swap per host, and the design has to treat "which major is this host on" as a
   single piece of state rather than two independent version constraints.

4. **The mask already strands packages whose upstream has moved to mcp 2.** `app-misc/hermes` at its
   packaged tag `v2026.9.24` declares `mcp==2.0.0` (with `httpx2==2.7.0` and `starlette==1.3.1`);
   `dev-python/serena-agent-2.1.0` declares `mcp==2.2.0`; `dev-util/mcp-server-linkedin-4.32.0`
   declares `mcp>=2.3.0,<2.4.0`; `dev-util/litellm-admin-mcp-0.1.0` declares
   `>=dev-python/mcp-2.2.0 <dev-python/mcp-2.3`. While the mask holds, each of those is either held
   at an older packaged version or left unresolved, and the overlay's own ebuilds mostly cannot
   express the range they actually need.

5. **One consumer is already broken today, and the cutover inherits the breakage.**
   `dev-python/serena-agent/serena-agent-2.1.0.ebuild` declares `PATCHES=( "${FILESDIR}/${PN}-2.1.0-mcp-1.x-compat.patch" )`,
   but `dev-python/serena-agent/files/` contains only `serena-agent-2.0.0-mcp-1.x-compat.patch`.
   That ebuild dies in `src_prepare` with a missing patch, before the mask is relevant at all. It
   cannot be used as evidence either way until the patch reference is repaired.

6. **Dependency declarations diverge from upstream in both directions, which makes the mask look
   more protective than it is.** The 2.0.0, 2.1.0 and 2.1.1 ebuilds still declare the 1.x
   dependency set (`httpx`, `httpx-sse`, `pydantic-settings`) and name neither `mcp-types` nor
   `httpx2`, while upstream declares `httpx2>=2.5.0` and `mcp-types=={{ version }}` at every one of
   those tags. In the other direction, upstream `mcp-proxy-for-aws` 2.0.0 and 2.0.1 both require
   `fastmcp>=4.0.3,<5`, but the in-tree 2.0.1 ebuild declares `>=dev-python/fastmcp-3.2` with
   `<dev-python/fastmcp-3.5` and carries a comment claiming that is what upstream declares — a stale
   block copied forward from 1.7.0 by the bump. A mask that hides a wrong declaration is not a
   control; it is a delay.

7. **Phase 0's own `PYTHON_COMPAT` cap was reverted by a bulk repair, and the operator has since
   retired it.** Commit `3b83cb09` (`dev-python/mcp, dev-python/fastmcp: fix mcp-2 stack
   dependencies`, 2026-12-08 21:04:25 +0000) capped `PYTHON_COMPAT` at `python3_{12..14}` in
   `dev-python/mcp`, `dev-python/mcp-types` and `dev-python/fastmcp`. Commit `027d06a4`
   (`chore(cleanup): repair 132 ebuilds (2 reasons)`) then rewrote all 18 ebuilds in those three
   directories back to `python3_{12..15}`. **SUPERSEDED 2026-12-09:** `3aefa55f` makes
   `python3_{12..15}` the canonical range, and AGENTS.md "Python ebuild conventions" records that
   `ebuild-updater cleanup` files a narrow `PYTHON_COMPAT` as a `narrow-python-compat` defect and
   rewrites it to the full range, so a cap cannot hold and defending one buys churn. The regression
   is still evidence — a mechanical repair silently reversed a deliberate constraint across three
   directories, the same class of unguarded declarative state as the recorded PEP517 backend-drift
   and `acct_user_add_deps` incidents — but the overlay's answer is the canonical range, not a
   restored cap.

8. **`app-admin/mcp-mesh` is the transport the operator's own agent tooling runs through.**
   `app-admin/mcp-mesh-0.25.1` imports `mcp.server.fastmcp` at `src/mcp_mesh/mcp_frontend.py:34` and
   `mcp.types` at `:35` (from `mcp-mesh-v0.25.1.tar.gz`). Cutting that package over is not a
   background dependency bump: every MCP server the operator uses is mounted through it, so the
   window in which it is broken is a window in which the operator's tooling is broken.

## What Changes

- **Record Phase 0 as landed.** `3b83cb09` made `dev-python/mcp-2.2.0` and `2.3.0` declare the
  exact-pinned `dev-python/mcp-types` and `dev-python/httpx2` and drop `httpx`, `httpx-sse` and
  `pydantic-settings` (zero source references in the 2.x sdists), and made `dev-python/fastmcp` 4.x
  mirror `fastmcp-slim[client,server]`. It also corrected a generator bug that had written the
  package's own version into the `cyclopts` and `platformdirs` floors. That work stands; this change
  records it and stops treating it as complete.

- **Record `PYTHON_COMPAT` as settled, not as a cap to restore.** `python3_{12..15}` is the
  canonical range in this overlay (`3aefa55f`; AGENTS.md "Python ebuild conventions"), so this
  change re-applies no cap and adds no guard for one. Task 1.1, which proposed both, is recorded as
  superseded rather than deleted.

- **Resolve the three unfaithful 2.x ebuilds.** `mcp-2.0.0`, `2.1.0` and `2.1.1` are either bumped
  to a version whose `mcp-types` the overlay actually packages (`2.2.0` and `2.3.0` are the only
  two), or removed. No `mcp-types` ebuild is invented for the older versions: the overlay packages
  what upstream shipped, and those three releases cannot be declared faithfully without a
  `dev-python/mcp-types-2.0.0`/`2.1.0`/`2.1.1` atom that does not exist.

- **Port `app-admin/mcp-mesh` to dual compatibility, and prove it on both majors.** The port is
  packaged as a revision carrying `files/mcp-mesh-0.25.1-mcp2-compat.patch` — a patch that imports
  only APIs present in 1.28.1 and 2.3.0, so one ebuild serves both majors. This is deliberately
  **not** a single-line import swap: the port required four verifiable compensations —
  the Streamable HTTP transport constructor parameters (`streamable_http_path`, `event_store`,
  `retry_interval`, `transport_security`) moved to `streamable_http_app()`; `_mcp_server` was
  renamed `_lowlevel_server`; `get_capabilities` gained `extensions` and `protocol_version`; and
  `list_tools` re-registration semantics changed. A port that swaps the name and stops will import
  and then misbehave, which is harder to detect than an import error.

- **Classify the consumer fleet, with the denominator stated.** See the inventory below. The change
  does not claim to have classified 179 files; it records what a survey claimed, marks the classes
  [unverified], and names only members whose state is reproducible from the repository or a URL.

- **Lift the mask only after the Phase 1–3 gates, one line at a time.** `fastmcp` and `mcp` are
  constrained as pairs, not independently: `fastmcp-3.4.7` declares `>=dev-python/mcp-1.24.0` with
  `<dev-python/mcp-2.0`, and `fastmcp-4.1.3` declares `>=dev-python/mcp-2.2.0` with
  `<dev-python/mcp-3.0.0`. The valid pairs are therefore (fastmcp 3.x, mcp 1.x) and (fastmcp 4.x,
  mcp 2.x); the mask is lifted in the order that keeps every host on a valid pair at each step.

- **Define the smoke set as the acceptance surface.** `mcp-mesh doctor`, `scripts/verify-mcp.sh`,
  and a start check for every packaged MCP server. A cutover that resolves but leaves a server
  unable to start has not succeeded, and an inventory that only counts ebuilds cannot see that.

- **Make the rollback explicit and cheap.** Re-mask both lines and rebuild. Because the majors
  cannot coexist, reverting means returning a host wholesale to the 1.x pair, not backing out of a
  single package.

## Capabilities

### New Capabilities

- `mcp2-fleet-cutover`: How the overlay moves the fleet from mcp 1.x to mcp 2.x — the two majors are
  treated as mutually exclusive and never declared co-installable; every packaged 2.x ebuild declares
  its upstream dependency set faithfully; `PYTHON_COMPAT` uses the canonical `python3_{12..15}` range
  with no per-ebuild cap; `app-admin/mcp-mesh` carries one patch that is proven on both `1.28.1` and
  `2.3.0` before either mask line is touched; no packaged consumer is left with an unguarded
  `mcp.server.fastmcp` import against a major that removed it; the host mask is lifted only after
  the port and inventory gates; the smoke set (doctor, verify script, every server starts) is the
  acceptance surface; and rollback is re-masking both lines and rebuilding.

### Modified Capabilities

None. The overlay's only existing capability is `bun-slotting`, which is unrelated.

## Impact

- **Modified atoms** — `dev-python/mcp` (2.0.0/2.1.0/2.1.1 resolved), `dev-python/mcp-types` and
  `dev-python/fastmcp` (no `PYTHON_COMPAT` change: `python3_{12..15}` is already canonical), and
  `app-admin/mcp-mesh` (a revision carrying the dual-compat patch, with its `<dev-python/mcp-2`
  bound deliberately retained until the mask lifts — the patched revision serves a fleet that is
  still on 1.x, so the bound is what keeps it installable there).

- **Host state outside the repository** — `/etc/portage/package.mask` lines 20 and 22. This is the
  only mechanism holding the fleet on 1.x, it is not version-controlled here, and it is the thing
  the cutover finally removes. The change records the exact lines so the rollback is executable
  without rediscovery.

- **`app-admin/mcp-mesh` runtime** — the package the operator's own agent tooling routes every MCP
  server through. The cutover needs a maintenance window or a staged interpreter, because there is
  no way to run both majors and therefore no way to fall back per-connection.

- **Client configuration outside the overlay** — every host whose MCP configuration names a server
  that imports `mcp.server.fastmcp` will break on the host's first mcp 2.x install unless that
  server has been ported or pinned. Pinning is legitimate and is what the upper-bound requirement
  exists to express.

- **No unverified effort claim** — this proposal states no duration, no date beyond the two commit
  timestamps above, and no estimate of how much of the long tail remains. The classified fraction is
  recorded as a survey claim, not as a measurement.

## Consumer inventory (the blast radius)

**Reproducible denominator.** `grep -rl 'dev-python/mcp' --include='*.ebuild' .` returns **181**
files. Exactly two of those match only because they name the sibling atom: `mcp-2.2.0.ebuild` and
`mcp-2.3.0.ebuild` both reference `dev-python/mcp-types`. Excluding those two gives **179 consumer
ebuild files**, spanning **33 distinct packages**.

**What the repository can prove about those 179 files.** 89 declare an upper bound on the mcp atom
(`<dev-python/mcp-…`); the remaining **90 declare no upper bound at all**, so nothing in the
declaration stops them resolving mcp 2.x once the mask moves. Of the 41 ebuild files naming
`dev-python/fastmcp`, exactly one declares a real upper bound below fastmcp 4
(`dev-util/pfsense-mcp-server-1.1.0-r1`: `<dev-python/fastmcp-4`), and no ebuild declares a real
minimum at fastmcp 4 — the apparent hits are comments inside the `mcp-proxy-for-aws` ebuilds. The
only packages that genuinely require the mcp 2 family today are `dev-python/fastmcp` 4.x
(`>=dev-python/mcp-2.2.0`, `<dev-python/mcp-3.0.0`) and `dev-util/litellm-admin-mcp`.

**The survey split is [unverified].** A prior survey classified **35** consumers as A = 5 already
2-ready, B = 1 bumpable, C = 8 upstream-blocked, D = 21 unverified. Those five numbers sum to 35, not
179, so the survey covers at most a fifth of the fleet and the remainder is unclassified. The split
is **not reproducible from the repository alone** — there is no checked-in inventory file, no
recorded query, and no per-package evidence trail — so every class is carried here as **[unverified]**
and no decision in this change depends on it. Only individually verified members are named:

- `app-misc/hermes` — packaged tag `v2026.9.24` declares `mcp==2.0.0`, `httpx2==2.7.0`,
  `starlette==1.3.1`; the ebuild declares a bare `mcp? ( dev-python/mcp[…])`. A figure of 2.3.0 seen
  on upstream `main` is **[unverified]** and is not the packaged tag.
- `dev-python/serena-agent` 2.1.0 — upstream declares `mcp==2.2.0`; the ebuild declares the bare
  atom; and its `PATCHES` names a file that does not exist, so it fails in `src_prepare` today.
- `dev-util/mcp-server-linkedin` 4.32.0 — upstream requires `fastmcp>=4.2.0,<4.3.0` and
  `mcp>=2.3.0,<2.4.0`; the ebuild declares `>=dev-python/fastmcp-4.1.3` with
  `<dev-python/fastmcp-4.3` (4.1.3 is the newest fastmcp in the tree, proven to import and build the
  server) and `>=dev-python/mcp-2.3.0` with `<dev-python/mcp-2.4`. Both atoms are masked by
  `/etc/portage/package.mask:20` and `:22` today, so 4.32.0 is the package the cutover must prove
  installable (task 4.6).
- `dev-util/litellm-admin-mcp` 0.1.0 — `>=dev-python/mcp-2.2.0 <dev-python/mcp-2.3`;
  unsatisfiable for as long as the mask holds, satisfiable the moment it lifts.
- `dev-util/mcp-proxy-for-aws` — tree carries 1.7.0, 1.8.0, 2.0.0 and 2.0.1; upstream 2.0.0 and
  2.0.1 both require `fastmcp>=4.0.3,<5`, while the in-tree 2.0.1 ebuild declares
  `>=fastmcp-3.2 <fastmcp-3.5`. The 2.0.1 bump (`cf1e2be2`) carried 1.7.0's block forward.

**What is not claimed.** No count is given for how many of the 179 files import
`mcp.server.fastmcp`, how many are abandoned upstream, or how many need a permanent patch. Those
questions are Phase 2 work, and inventing numbers for them now would repeat the survey's defect.
