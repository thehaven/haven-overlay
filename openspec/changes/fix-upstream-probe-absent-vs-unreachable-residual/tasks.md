# Tasks - fix-upstream-probe-absent-vs-unreachable-residual

Route the three un-migrated URL helpers through `scripts/tests/upstream_probe.py`, replace the regex-matched `PYTHON_COMPAT` heuristic with a computed bound, and settle the policy conflict that heuristic was standing in for. Every task starts from a test that fails for the right reason, so nothing here can be "fixed" by widening an `except`.

## Hard constraints

- Do NOT edit, move or delete any ebuild, eclass, `Manifest` or `AGENTS.md`. The ruling in task 3.4 is documentation of a decision the assertions encode; it belongs in `AGENTS.md` only if the operator says so in a follow-up change.
- Do NOT silence, skip, `xfail` or `try/except` around a test to reach green. `UpstreamUnavailable` is the sanctioned path: it skips **and names** the failure and the URL.
- Do NOT let a guard report absence for a transport failure. `None` means "upstream definitively has nothing there" and nothing else.
- No package is built or installed by this change: it touches `scripts/tests/` only, so the schema's "clean install" step applies as "the default suite is clean-install-equivalent for a test-only change" (task 4.5 proves the tree is unchanged).
- Every pytest invocation needs `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` on this host: the installed hydra-core registers a pytest11 plugin that aborts collection because of the hydra-core/omegaconf mismatch. That is a host-environment issue, not a defect in this overlay.
- Tasks 1.x must be committed RED. A task that arrives already green has not reproduced anything.

## 1. Reproduce — RED

- [ ] 1.1 Add a transport-stub fixture and the prime-agent regression test: with `upstream_probe.urlopen` raising `URLError(gaierror(-2, "Name or service not known"))`, `test_prime_agent_latest_upstream_matches_newest` must SKIP naming `api.github.com`, the transport failure and the URL — not fail. [unit]

  **Verification:** before the fix, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/test_prime_agent_ebuild.py -q -k transport` exits 1 and the traceback contains `URLError` and `gaierror(-2`; after the fix the same command exits 0 with `1 skipped` and the skip line contains `api.github.com`. **Negative control:** the same fixture with `HAVEN_OVERLAY_NET_STRICT=1` in the environment makes that command exit 1, and the failure text carries the same URL and `gaierror(-2`.

- [ ] 1.2 Add the hermes-evolution regression test: a stubbed `urlopen` raising `URLError` must make `_github_json` raise `UpstreamUnavailable`, and a stubbed 404 must still return `None`. [unit]

  **Verification:** before the fix, `pytest scripts/tests/test_hermes_evolution_ebuild.py -q -k transport` exits 1 with `assert None is UpstreamUnavailable`-shaped output; after the fix it exits 0 and `-k absent` still passes, proving `None` is reserved for a real 404. **Negative control:** the 404 stub returning `None` — and the transport stub NOT returning `None` — are asserted in the same test, so a fix that maps everything to `None` fails it.

- [ ] 1.3 Add the grafonnet regression test: `test_grafonnet_src_uri_fetchable` must probe the `SRC_URI` through `upstream_probe.probe_distfile` and skip with the failure named when the probe is `UNAVAILABLE`. [unit]

  **Verification:** before the fix, `pytest scripts/tests/test_grafonnet_ebuild.py -q -k fetchable` passes with the stub returning `UNAVAILABLE`, proving the test never looked; after the fix the same command exits 0 with `1 skipped` naming the archive URL. **Negative control:** a stub `ABSENT` (404) makes the test FAIL naming the URL, because a dead `SRC_URI` is a real defect.

## 2. Implement — GREEN

- [ ] 2.1 Route `test_prime_agent_ebuild.py:_latest_upstream_tag()` through `probe_url`; raise `UpstreamUnavailable` on `OUTCOME_UNAVAILABLE` so the caller skips, and keep `json` parsing inside the `OUTCOME_OK` branch. [unit]

  **Verification:** task 1.1's command exits 0 with the skip naming `api.github.com`; `HAVEN_OVERLAY_NET_STRICT=1` exits 1. With no stub and working DNS, `pytest scripts/tests/test_prime_agent_ebuild.py -q` still asserts the tag equals `v{PV}` for the newest ebuild (unchanged behaviour).

- [ ] 2.2 Route `test_hermes_evolution_ebuild.py:_github_json()` and `_raw_file()` through `probe_url`; return `None` only on `OUTCOME_ABSENT`, raise `UpstreamUnavailable` on `OUTCOME_UNAVAILABLE`, and replace the five bare `pytest.skip("GitHub API unavailable")` call sites with the probe's named-failure skip. [unit]

  **Verification:** task 1.2's command exits 0; `grep -c 'pytest.skip("GitHub API unavailable")' scripts/tests/test_hermes_evolution_ebuild.py` returns 0, and every remaining skip message matches `transport failure:.*\[https://`. **Negative control:** with the transport stub plus `HAVEN_OVERLAY_NET_STRICT=1`, the module exits 1 rather than skipping.

- [ ] 2.3 Route `test_grafonnet_ebuild.py:_fetch_url_ok()` through `probe_distfile` and call it from `test_grafonnet_src_uri_fetchable`, keeping the existing GitHub-archive shape assertion. Chosen over deleting the helper because the test's own name claims fetchability: deleting the helper leaves a test called `..._fetchable` that fetches nothing, which is the defect restated in a shorter file. [unit]

  **Verification:** `grep -n '_fetch_url_ok' scripts/tests/test_grafonnet_ebuild.py` shows a definition and at least one call site (today it shows the definition only); task 1.3's command exits 0. **Negative control:** if the operator rules for deletion instead, the test MUST be renamed to `test_grafonnet_src_uri_is_github_archive` in the same commit — `grep -n '_fetchable' scripts/tests/test_grafonnet_ebuild.py` returning anything fails the task, because the name would still claim a fetch.

- [ ] 2.4 Replace the regex-and-assert with a computed bound in `test_mcp_proxy_for_aws_ebuild.py:test_python_compat_is_inside_upstream_requires_python`: parse `requires_python` into `(min_version_tuple, max_version_tuple)` via a helper with the same semantics as `test_gepa_ebuild.py:_parse_requires_python`, then compare each declared `python3_X` tag against those tuples. Delete `hi = re.search(r"<\s*(\d+\.\d+)", requires_python)` and `assert "python3_15" not in compat` — neither reads the matched bound. [unit]

  **Verification:** with a stub PyPI serving `requires_python = "<3.16"` (via `HAVEN_OVERLAY_PYPI_BASE_URL`), `pytest scripts/tests/test_mcp_proxy_for_aws_ebuild.py -q -k requires_python` exits 0 for an ebuild declaring `python3_{12..15}` — the case that fails today. With the stub serving `">=3.16"`, the same command exits 1 and the failure names `python3_15` as below the upstream minimum. **Negative control:** the `">=3.16"` case is the control for "the minimum bound still binds"; a fix that deletes the bounds entirely passes `<3.16` and fails `>=3.16`.

- [ ] 2.5 Record the upper-bound divergences rather than asserting them: a module-level table mapping each ebuild to the upstream `requires_python` string it was measured against, plus a test that re-derives the table from the stub/live response and fails when they differ. [unit]

  **Verification:** the table lists exactly the ebuilds whose declared tag set reaches or passes the computed maximum, and `pytest … -k divergence_table` exits 0; adding a stub entry for a sixth upstream with `<3.15` makes it exit 1 naming the new atom. **Negative control:** removing one entry from the table also fails the test, so the table cannot be silently emptied to reach green.

## 3. Settle the policy conflict — operator sign-off required

- [ ] 3.1 Collect the evidence for the ruling: list every PyPI-backed ebuild in the overlay, its `requires_python` from the release JSON, and whether the upstream maximum falls below the newest canonical target. Five upstreams are expected to declare `<3.15`. [unit]

  **Verification:** a committed table in `README.md` or `plan.md` listing atom, `requires_python`, and verdict, with `wc -l` equal to the number of PyPI-backed ebuilds the test files cover. **Negative control:** re-running the collection with one row deleted reproduces the row — the list is derived, not typed.

- [ ] 3.2 Present the four options and the recommendation to the operator; obtain an explicit ruling on option A (assert the policy, record the ceiling) versus option B (honour the ceiling, which requires changing `ebuild-updater cleanup` first). [docs]

  **Verification:** the operator's ruling is recorded verbatim in `plan.md` with a date, and the chosen option matches what task 3.3 asserts. **Negative control:** implementation does not proceed on an unanswered question — a missing ruling blocks 3.3, it does not default to A.

- [ ] 3.3 Rewrite the assertion to assert the ruling, not the raw upstream bound: each declared tag is at or above the computed minimum, and the declared set equals the canonical `python3_{12..15}` expansion. Under option A the ceiling only feeds the divergence table from task 2.5. [unit]

  **Verification:** with a stub serving `requires_python = "<3.16"` and an ebuild declaring `python3_{12..14}`, the test exits 1 naming `python3_15` as missing from `PYTHON_COMPAT`; with `python3_{12..16}` it exits 1 naming `python3_16` as surplus. Both are policy failures, independent of `requires_python`.

- [ ] 3.4 Record the ruling and the reason in the change's `plan.md`: `AGENTS.md` is canonical, `ebuild-updater cleanup` rewrites narrow caps as `narrow-python-compat` defects, and the upstream ceiling is recoded as a recorded divergence. Do NOT edit `AGENTS.md` in this change. [docs]

  **Verification:** `git diff --name-only master..HEAD -- AGENTS.md` is empty, and `grep -n 'narrow-python-compat' openspec/changes/fix-upstream-probe-absent-vs-unreachable-residual/plan.md` returns the ruling.

## 4. Verify

- [ ] 4.1 The full suite is green on this host, with no test reaching the network unguarded. [integration]

  **Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/ -q` exits 0, and `grep -c 'gaierror(-2' ` over the `-rs` skip summary shows the failures are named, not swallowed.

- [ ] 4.2 Strict mode escalates every migrated helper, not just the PyPI ones. [integration]

  **Verification:** `HAVEN_OVERLAY_NET_STRICT=1 PREPARE_PROBE=1 … pytest scripts/tests/ -q` on a host with the transport stub applied exits non-zero, and the first failure line names the URL each time.

- [ ] 4.3 No guard reports absence for a transport failure. [unit]

  **Verification:** `grep -rn 'except Exception' scripts/tests/test_prime_agent_ebuild.py scripts/tests/test_hermes_evolution_ebuild.py scripts/tests/test_grafonnet_ebuild.py scripts/tests/test_mcp_proxy_for_aws_ebuild.py` returns no line that returns `None` or `False` from a URL helper. **Negative control:** reverting any one helper to the `except Exception: return None` shape makes task 1.x fail again.

- [ ] 4.4 Nothing outside `scripts/tests/` changed. [unit]

  **Verification:** `git diff --name-only master..HEAD` lists only `scripts/tests/*.py`, `openspec/changes/fix-upstream-probe-absent-vs-unreachable-residual/*` and an optional `AGENTS.md`-free docs path; `git diff --stat master..HEAD -- '*.ebuild' '*/Manifest' eclass/` is empty.

- [ ] 4.5 `openspec validate --strict` passes for this change. [docs]

  **Verification:** `openspec validate fix-upstream-probe-absent-vs-unreachable-residual --type change --strict` prints `is valid` and the `skip_specs` INFO line.
