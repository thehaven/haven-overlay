# Spec Delta

## Purpose

Defines how the haven-overlay moves the fleet from mcp 1.x to mcp 2.x: the two majors are treated as
mutually exclusive and never declared co-installable; every packaged 2.x ebuild declares its upstream
dependency set faithfully; `PYTHON_COMPAT` uses the canonical `python3_{12..15}` range in
`dev-python/mcp`, `dev-python/mcp-types` and `dev-python/fastmcp` with no per-ebuild cap;
`app-admin/mcp-mesh` carries one patch proven on both `1.28.1` and `2.3.0` before either host mask
line is touched; no packaged consumer is left with an unguarded `mcp.server.fastmcp` import against
a major that removed it; the mask is lifted only after the port, inventory and smoke-set gates; and
rollback is re-masking both lines and rebuilding.

## ADDED Requirements

### Requirement: The mcp majors are mutually exclusive

`dev-python/mcp` SHALL NOT be declared co-installable across the 1.x and 2.x majors: both release the
same distribution, install the same top-level module and declare `SLOT="0"`, so the installed major
is one piece of host state.

- **Expected:** one installed `dev-python/mcp` per host; no relocation, no second atom.
- **Verification:** both majors declare `SLOT="0"`; `qlist` shows one version.
- **Rollback:** none required — this forbids an approach, it adds no state.

#### Scenario: A proposal to install both majors side by side
- **WHEN** a change proposes a new `SLOT` for `dev-python/mcp` to keep 1.x and 2.x installed together
- **THEN** the change is rejected: SLOT does not relocate files, and two owners of
  `site-packages/mcp` is a file collision

#### Scenario: A consumer is mid-migration
- **WHEN** a consumer cannot yet run on mcp 2.x while other packages on its host have moved
- **THEN** the consumer declares an upper bound that keeps it on its major, and the host is swapped
  wholesale, rather than both majors being installed

#### Scenario: The installed major is reported
- **WHEN** an operator asks which major a host runs
- **THEN** the answer is a single resolved `dev-python/mcp` version, not a set of co-installed ranges

### Requirement: Packaged mcp 2.x ebuilds declare their dependency set faithfully

Every packaged `dev-python/mcp` 2.x ebuild SHALL declare the dependency set of its own upstream tag:
`dev-python/httpx2` and the pinned `dev-python/mcp-types`, not `httpx`, `httpx-sse` or
`pydantic-settings`.

- **Expected:** 2.2.0/2.3.0 declare `~dev-python/mcp-types-2.x` and `httpx2`.
- **Verification:** each 2.x ebuild matches its tag's `pyproject.toml`.
- **Rollback:** revert the ebuild commit; regenerate the manifest.

#### Scenario: A 2.x version pins a version the overlay does not carry
- **WHEN** an upstream 2.x tag pins `mcp-types` to a version the overlay does not package
- **THEN** the ebuild is bumped to a packaged version or removed; a `mcp-types` ebuild is not invented
  to keep the old declaration alive

#### Scenario: A dependency block is copied forward by a bump
- **WHEN** a package is bumped to a new major whose upstream dependency set changed
- **THEN** the new ebuild declares the new tag's set, not the previous version's block — upstream
  `mcp-proxy-for-aws` 2.0.0/2.0.1 require `fastmcp>=4.0.3,<5` while the in-tree 2.0.1 ebuild declares
  `>=3.2,<3.5`, which is the failure this prevents

#### Scenario: An atom is dropped
- **WHEN** `httpx`, `httpx-sse` or `pydantic-settings` is removed from a 2.x ebuild
- **THEN** the removal is supported by a source search over that sdist — the 2.x trees contain zero
  references to `pydantic-settings` — not by the major version alone

### Requirement: PYTHON_COMPAT uses the canonical python3_{12..15} range

The ebuilds of `dev-python/mcp`, `dev-python/mcp-types` and `dev-python/fastmcp` SHALL declare the
canonical `python3_{12..15}` range. The `python3_{12..14}` cap SHALL NOT be re-applied: it is
superseded (`3aefa55f`).

- **Expected:** all 18 ebuilds declare `python3_{12..15}`; no cap and no guard exists.
- **Verification:** `grep -H 'PYTHON_COMPAT='` over the three directories.
- **Rollback:** not applicable — it records the canonical declaration, changing nothing.

#### Scenario: A narrower range is proposed
- **WHEN** a change proposes capping `PYTHON_COMPAT` at `python3_{12..14}` in any of the three
  directories
- **THEN** the proposal is rejected as superseded: `ebuild-updater cleanup` files a narrow
  `PYTHON_COMPAT` as a `narrow-python-compat` defect and rewrites it to the full range, so the cap
  cannot hold and is not recorded as policy in AGENTS.md

#### Scenario: A new version is added to one of the three directories
- **WHEN** a bump adds an ebuild to `dev-python/mcp`, `dev-python/mcp-types` or `dev-python/fastmcp`
- **THEN** it declares `python3_{12..15}`, because the canonical range is the overlay rule and a
  narrow declaration is the `narrow-python-compat` defect the cleanup pass repairs

#### Scenario: The webhost tree rejects an implementation
- **WHEN** the webhost's frozen `/usr/portage` eclass rejects `python3_15`
- **THEN** the fix is in that tree, not a per-ebuild cap — the cleanup pass reverts per-ebuild caps,
  so one cannot hold

### Requirement: Dual compatibility is proven on both majors before the mask lifts

`app-admin/mcp-mesh` SHALL carry one patch importing only APIs present in both `1.28.1` and `2.3.0`,
proven by construction on both majors with the same tool surface before either mask line is removed.

- **Expected:** one tool count on 1.28.1 and the same on 2.3.0, both recorded.
- **Verification:** run the construction check under each major; unpatched source fails on 2.3.0.
- **Rollback:** the patch is dual-compatible, so a host returned to 1.x keeps it.

#### Scenario: The import is swapped and nothing else
- **WHEN** a port changes only the `mcp.server.fastmcp` import to `mcp.server.mcpserver`
- **THEN** the port is incomplete: the four recorded deltas — the Streamable HTTP transport parameters
  moving to `streamable_http_app()`, `_mcp_server` becoming `_lowlevel_server`, `get_capabilities`
  gaining `extensions` and `protocol_version`, and the `list_tools` re-registration semantics — must
  each be compensated or shown not to apply

#### Scenario: Proof is offered for one major only
- **WHEN** a port is reported as working on mcp 2.x with no result on 1.x
- **THEN** the mask is not lifted, because the hosts being migrated are still on 1.x

#### Scenario: The patch is packaged
- **WHEN** the port is packaged as an ebuild revision
- **THEN** the patch exists in `app-admin/mcp-mesh/files/` and is named in `PATCHES`, and the retired
  revisions are unchanged

### Requirement: No packaged consumer keeps an unguarded mcp.server.fastmcp import

Every package the overlay ships that imports `mcp.server.fastmcp` SHALL either import only APIs
present in both majors or declare an upper bound holding it to one major. An unguarded import with no
bound SHALL NOT survive the mask lift.

- **Expected:** each of the 179 consumer files is ported, or bounded to one major.
- **Verification:** the inventory reports import evidence and declared bound per package.
- **Rollback:** re-mask the mcp line; unported consumers keep their bounds.

#### Scenario: A host's first mcp 2.x install
- **WHEN** mcp 2.x lands on a host that still carries a server importing `mcp.server.fastmcp`
- **THEN** that server fails at import, and the failure was predicted by the inventory rather than
  discovered by the operator

#### Scenario: A bound is the accepted outcome
- **WHEN** a consumer's upstream has not moved to mcp 2.x
- **THEN** the ebuild declares an upper bound and the requirement is satisfied — the overlay does not
  owe an unmaintained upstream a permanent patch by default

#### Scenario: The bound is current-version only
- **WHEN** a package has several historical versions
- **THEN** the bound is asserted on the current version, so the fix propagates to future bumps without
  rewriting installed history

### Requirement: The mask is lifted in pair order, only after the gates

The mask lines at `/etc/portage/package.mask:20` and `:22` SHALL be removed only after the
dual-compatibility, inventory and smoke gates pass, `fastmcp` first: no released fastmcp pairs mcp
2.x below the 4.x line.

- **Expected:** untouched through Phases 0–3, then one line at a time.
- **Verification:** `grep -n` both lines before; `emerge --pretend` shows a valid pair after each.
- **Rollback:** reinstate both lines and rebuild.

#### Scenario: Both lines are removed at once
- **WHEN** a change removes `:20` and `:22` in one step
- **THEN** the step is rejected: git-atomic is not host-atomic, and the intermediate pair is the only
  evidence that the order is correct

#### Scenario: The mcp line is removed first
- **WHEN** `>=dev-python/mcp-2.0.0` is removed while `>=dev-python/fastmcp-4.0.0` remains
- **THEN** resolution is left with no valid pair, because `fastmcp-3.4.7` declares `<dev-python/mcp-2.0`
  and `fastmcp-4.1.3` declares `>=dev-python/mcp-2.2.0`

#### Scenario: A gate has not passed
- **WHEN** the dual-compat proof or the inventory coverage is incomplete
- **THEN** the mask stays, and the blocked packages whose upstream already requires mcp 2.x remain
  blocked — a known cost of delay, not a reason to lift early

### Requirement: The smoke set is the acceptance surface

The cutover SHALL be accepted on `mcp-mesh doctor`, `scripts/verify-mcp.sh` and a start check for
every packaged MCP server. A clean dependency resolution SHALL NOT count as success.

- **Expected:** all three pass on 1.x before the swap and on 2.x after it, and are compared.
- **Verification:** run each check before and after; explain each doctor difference per line.
- **Rollback:** re-mask both lines and rebuild.

#### Scenario: Resolution is clean but a server will not start
- **WHEN** `emerge --pretend` reports no conflict and a server fails to start on mcp 2.x
- **THEN** the cutover has failed; the resolver proved the solver, not the software

#### Scenario: A pre-existing doctor failure
- **WHEN** `mcp-mesh doctor` reports a failure that predates the cutover
- **THEN** it is proven pre-existing by a differential run against the pre-change state, not assumed —
  the standard the AWS MCP change established

#### Scenario: An empty check output
- **WHEN** a check produces no output
- **THEN** it is recorded as not checked; an empty result is not a pass

### Requirement: Rollback is re-masking both lines and rebuilding

The recorded rollback SHALL be to reinstate `>=dev-python/mcp-2.0.0` at `/etc/portage/package.mask:20`
and `>=dev-python/fastmcp-4.0.0` at `:22`, then rebuild the packages the swap touched.

- **Expected:** the rollback is executable from the written instructions alone.
- **Verification:** a dry run on a test host restores the 1.x pair, mesh included.
- **Rollback:** re-apply the cutover once the blocking condition is cleared.

#### Scenario: The mask file has moved on
- **WHEN** the mask file has gained or lost unrelated lines since the cutover
- **THEN** the rollback restores the two named lines by atom, and the recorded line numbers are treated
  as provenance rather than as an editing instruction

#### Scenario: The rollback is needed after the bounds were relaxed
- **WHEN** Phase 5 removed bounds that existed only because of the mask
- **THEN** those bounds are restored before the mask lines, or the rolled-back host resolves into an
  invalid pair

#### Scenario: No data migration is claimed
- **WHEN** an operator reads the rollback
- **THEN** it is clear that no state outside the package database and the mask file is involved, and
  no separate mesh rollback is needed because the patch is dual-compatible

### Requirement: The consumer inventory is reproducible and labels unverified classes

The change SHALL record the consumer denominator with the command that produces it, and SHALL mark any
classification not reproducible from the repository or a URL as unverified. The prior A = 5 / B = 1 /
C = 8 / D = 21 split SHALL be carried as unverified.

- **Expected:** 179 consumer ebuilds across 33 packages, from a recorded query.
- **Verification:** re-running the recorded command reproduces 181, 179 and 33.
- **Rollback:** not applicable — this records state rather than changing it.

#### Scenario: A class is claimed without evidence
- **WHEN** a consumer is placed in a class without a per-package evidence trail
- **THEN** the class is marked [unverified], as the survey's five classes are, because they sum to 35
  against a denominator of 179

#### Scenario: The denominator is quoted without its query
- **WHEN** a count of consumers appears in the change
- **THEN** the command that produces it appears with it, so the number can be recomputed rather than
  trusted — 181 files match `dev-python/mcp`, and excluding the two `mcp-2.2.0`/`2.3.0` ebuilds that
  name `dev-python/mcp-types` leaves 179

#### Scenario: Coverage is reported
- **WHEN** the inventory reports its progress
- **THEN** coverage is expressed against 179, not against the 35 the survey happened to look at
