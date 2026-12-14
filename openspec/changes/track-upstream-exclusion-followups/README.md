# track-upstream-exclusion-followups

Follow-up register for the upstream-exclusion work: one scan specification still to be re-authored, two documents already landed in `ebuild-updater`, the measured `cleanup scan` baseline, and six decisions closed with the evidence that closed them.

## Scope

This change is the committed home for work that otherwise exists only in a
session's scrollback. It produces documents and nothing else: no ebuild, script,
test or config is created or modified, and the one scan specification it calls
for — `add-dependency-specifier-drift-scan` — is authored as its own change
under its own directory (task 1.1).

The name is narrower than the content. "Upstream exclusion" is the defect class
that started it — an upstream `!=` exclusion or `<` upper bound that an ebuild
drops silently — but the register also carries the `cleanup scan` baseline
measured after that work, the orjson removal deadline, and one stalled change
that has to be resumed, parked or archived.

## Captured upstream (committed, unimplemented)

| Task | Document | Location | Upstream commit |
|---|---|---|---|
| 1.2 | `add-specifier-fidelity` | `/storage/home/haven/projects/ebuild-updater/openspec/changes/add-specifier-fidelity/` | `39f4948` |
| 1.3 | `fix-narrow-python-compat-justification` | `/storage/home/haven/projects/ebuild-updater/openspec/changes/fix-narrow-python-compat-justification/` | `af8e632` |

Both are dated `2026-12-12` in their own `.openspec.yaml`, and both cite
`src/ebuild_updater/cleanup.py` line ranges rather than restating the code. Both
were authored on 2026-12-12 but stayed **staged and never committed** until
2026-12-14, so for two days this register called them landed while no `git`
command in the upstream repository could show them. The commit column is what
makes the claim checkable; both still carry every task open, so this register
records that the documents exist, not that the behaviour is fixed.

This register is not a store for those documents. `openspec list` resolves the
*nearest* store, so run anywhere under `/var/db/repos/haven-overlay` — including
`dev-util/ebuild-updater`, which is the packaging directory, not the source tree
— it lists the overlay's own twelve changes and none of the eight in
`/storage/home/haven/projects/ebuild-updater`.

`add-specifier-fidelity` is the prerequisite for task 1.1: it carries PEP 508
specifier sets and markers through the pyproject parse, which is what a drift
scan needs before it can compare anything at all.

## Measured `cleanup scan` baseline

```
$ ebuild-updater cleanup scan --distdir /usr/portage-distfiles
rc=0
```

| Finding class | Findings |
|---|---|
| `rdepend-mismatch` | 3,298 |
| `missing-manifest` | 113 |
| `broken-maturin-ebuild` | 35 |
| `duplicate-upstream` | 32 |
| `conflicting-patch` | 9 |
| `narrow-python-compat` | 3 |

Only `rdepend-mismatch` is advisory: 3,298 is a measurement of how far the
declared RDEPEND drifts from upstream metadata, not a queue of 3,298 defects.
The remaining five classes are findings.

### `narrow-python-compat` fired 3 times, not 138

The last row is the one to read carefully, because two numbers are in
circulation and they are not the same quantity. The check is profile-relative:
it resolves its target set from the installed profile — `_INSTALLED_TARGETS`,
or `profile_policy.get_python_targets()` when a policy is supplied
(`cleanup.py:844-845`) — and files an ebuild only when the declared set omits a
target that set contains. 138 is a naive count of narrow `PYTHON_COMPAT`
declarations across 37 packages: a larger and different quantity, counting
declarations rather than findings. It is not a finding count and must not be
quoted as one.

`fix-narrow-python-compat-justification` (task 1.3) is the companion change: it
keeps a cap that in-tree dependency targets genuinely force from being widened
away by the automated repair.

That churn is not theoretical. `dev-python/sphinx-click-6.2.0.ebuild` was capped
at `python3_{13..15}` in `62296456e`, reverted to `python3_{12..15}` by the
automated cleanup commit `a3442f1e9` the next morning, and re-applied in
`088808841` once the unsatisfiable `sphinxcontrib-applehelp` atom came back.
Until 1.3 ships, that cap has to be re-applied after every cleanup run: the
commit protects it from a working-tree reset, not from the repair.

### The exclusion-atom regex defect is real but latent

`_RDEPEND_ATOM_RE` (`cleanup.py:515-517`) opens with `^[<>=~]*`. That character
class omits `!`, so an exclusion atom such as `!=dev-python/ast-grep-cli-0.44.1`
is not captured as an atom reference. The defect is real; it is not, today, a
false finding for `dev-python/headroom-ai`, because the same dependency line
also carries `>=dev-python/ast-grep-cli-0.30.0[${PYTHON_USEDEP}]`
(`dev-python/headroom-ai/headroom-ai-0.38.0.ebuild:51`), and that sibling
positive atom satisfies the presence check. The risk condition is an exclusion
atom with no sibling positive atom on the same line — nothing in the scan
reports that case, and the scan cannot tell you it is there.

## Decisions closed

| Task | Decision | Evidence |
|---|---|---|
| 4.1 | `repair-may-17` deleted (tip `91e2afdb3`) | `git log --oneline -1 91e2afdb3` → `chore(git): resolve merge conflicts by favoring audited repair state` |
| 4.2 | `origin/add-mem0-mcp-ebuilds` deleted | `git ls-remote --heads origin` → `225cd824… refs/heads/master` only |
| 4.3 | `origin/cleanup/golang-eclass-migration` deleted | same `ls-remote` output; no `refs/heads/cleanup/*` |
| 4.4 | `origin/bugfix/hermes-cli-import-conflict` deleted earlier, superseded | it patched `hermes-2026.5.16.ebuild`, absent from the tree; `app-misc/hermes/hermes-2026.9.24.ebuild:196-208` performs the same fix inline |
| 4.5 | Three stashes dropped | the only one with content held `dev-python/hermes-observability/hermes-observability-0.1.0.ebuild`, whose production module imported `from unittest.mock import Mock`; not committed. `git stash list` is now empty |
| 4.6 | Cryptography conflict resolved by upgrade | `pyopenssl-26.4.0` requires `<dev-python/cryptography-51`, `pyopenssl-26.5.1` requires `<dev-python/cryptography-52`; resolver output `[ebuild U] dev-python/cryptography-51.0.1 [50.0.2]`, `[ebuild U] dev-python/pyopenssl-26.5.1 [26.4.0]`, `backtrack: 0/20`; both now installed |

The two stale remote-tracking refs for 4.2 and 4.3 —
`refs/remotes/origin/add-mem0-mcp-ebuilds` and
`refs/remotes/origin/cleanup/golang-eclass-migration` — survive in the local
clone until `git remote prune origin` runs. They are not branches on the
remote; `git ls-remote --heads origin` is the authority.

4.6 needed no pin and no unmask. The conflict was a resolver dead end between
the installed pair, and the tree already carried the pair that resolves it.

## The orjson mask is a live exposure

`dev-python/orjson` is masked by ::gentoo at
`/usr/portage/profiles/package.mask:39-48` for "severe RCE combined with
extremely unprofessional upstream (lack of) response" (`Bug #988247`), with
removal set for **2027-01-09**. An installed, now-masked instance remains on
this host: `dev-python/orjson-3.11.9::gentoo`.

**42 overlay ebuilds** depend on it:

```
$ grep -rl 'dev-python/orjson' --include='*.ebuild' . | wc -l
42
```

The breakdown is 5 `dspy`, 7 `jiter`, 10 `langgraph-api` (0.18.2–0.20.2, the
atom at line 37), 10 `langgraph-sdk` (0.4.8–0.4.17) and 10 `langsmith`
(0.16.1–0.16.12). Every one of the 42 atoms reads
`dev-python/orjson[${PYTHON_USEDEP}]`.

This is not informational, and it is not closed by this register. Phase 5 in
`tasks.md` carries the decision work and the dated check that fails once the
removal date passes while the atom is still referenced.

## Open work

- 1.1 — re-author `add-dependency-specifier-drift-scan`: an offline audit plus
  three separately ratcheted finding classes (dropped `!=`, dropped or
  flattened `<`, extras with no recorded disposition).
- 3.1–3.3 — `@reviewer` pass over every document here, then commit.
- 5.1–5.4 — the orjson decision, from exposure list to dated failure.
- 6.1 — `replace-aws-api-mcp-with-aws-mcp-server` has had no file progress
  since 2026-10-24 (49 days as of 2026-12-12): resume, park or archive.

## What this change does not do

It does not repair the 3,298 `rdepend-mismatch` advisories, the 113
`missing-manifest` or the 35 `broken-maturin-ebuild` findings, and it does not
add a PEP517 check to `cleanup scan` — `scripts/audit_pep517_backend_drift.py`
is the standing detection for that, guarded by
`scripts/tests/test_pep517_backend_drift.py`, and the wiring into
`ebuild-updater` is tracked here rather than done here. Task 1.1's scan
validates that a disposition is recorded, not that the disposition is correct:
a wrong-but-recorded decision passes it, and that is the intended scope.
