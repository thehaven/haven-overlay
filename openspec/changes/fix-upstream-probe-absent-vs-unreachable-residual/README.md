# fix-upstream-probe-absent-vs-unreachable-residual

`scripts/tests/upstream_probe.py` (merged in `d1ab7bb2`) now tells a definitive
upstream absence from a failure to look: `ABSENT` is 404/410, or a 200 whose
well-formed body carries no release metadata; `UNAVAILABLE` is DNS, TLS, timeout,
connection refused, any other non-2xx (429 and 5xx included), or a 200 body that
will not parse. An `UNAVAILABLE` lookup skips and names the failure and the URL;
`HAVEN_OVERLAY_NET_STRICT=1` escalates it to a failure.

That split was applied to the PyPI guards only. Three URL helpers still collapse a
transport failure into a verdict, and the `PYTHON_COMPAT` assertion still
regex-matches an upstream bound without ever comparing against it. Each is a
guard that reports the wrong thing about a healthy ebuild.

## Residual gaps

| # | Location | Defect |
|---|---|---|
| a | `scripts/tests/test_prime_agent_ebuild.py:53` | `_latest_upstream_tag()` calls `urlopen` bare: no handler, no probe. |
| b | `scripts/tests/test_hermes_evolution_ebuild.py:22,30` | `_github_json()` / `_raw_file()` catch `Exception` and return `None`; every consumer then skips (`:95,:105,:112,:132,:145`). |
| c | `scripts/tests/test_grafonnet_ebuild.py:49` | `_fetch_url_ok()` is defined and never called — dead code. |
| d | `scripts/tests/test_mcp_proxy_for_aws_ebuild.py:88-99` | Matches `<\s*(\d+\.\d+)` into `hi`, then asserts `"python3_15" not in compat` without reading `hi`. |
| e | same file, the assertion vs repository policy | Five PyPI upstreams declare `<3.15`; the overlay declares `python3_{12..15}`. Needs an operator ruling, not a patch. |

### a — `prime-agent`

```python
def _latest_upstream_tag() -> str:
    with urlopen(
        f"https://api.github.com/repos/{UPSTREAM}/releases/latest", timeout=15
    ) as resp:
        return json.load(resp)["tag_name"]
```

Patching `urlopen` to fail propagates `URLError(gaierror(-2, 'Name or service not
known'))` out of the test, which then FAILS. It is invisible today only because
`api.github.com` resolves from this host while `pypi.org` does not — the same
host asymmetry that produced the original 44-false-report incident.

### b — `hermes-evolution`

```python
def _github_json(url: str):
    try:
        with urlopen(url, timeout=15) as resp:
            return json.load(resp)
    except Exception:
        return None
```

The consumers read `None` as "GitHub has nothing there" and `pytest.skip("GitHub
API unavailable")`. A real 404 and a DNS outage are the same value, so neither the
skip message nor the absence claim can be trusted.

### c — `grafonnet`

`_fetch_url_ok()` is defined at line 49 and never referenced (`grep -n
_fetch_url_ok` returns the definition only). The test that ought to use it,
`test_grafonnet_src_uri_fetchable()`, never fetches: it regex-asserts that
`SRC_URI` contains `github.com/<owner>/<repo>/archive`. A helper named
`_fetch_url_ok` next to a test named `..._fetchable` that does no fetching is dead
weight that reads as coverage.

### d — the `<3.16` heuristic

`dev-util/mcp-proxy-for-aws/mcp-proxy-for-aws-2.0.1` declares
`python_requires = "<3.16"`. `python3_15` is legal under `<3.16`. The assertion
never looks at the bound it matched:

```python
hi = re.search(r"<\s*(\d+\.\d+)", requires_python)
...
if hi:
    # upstream is <3.15 -> python3_14 is the newest supported
    assert "python3_15" not in compat, "python3_15 is above upstream maximum"
```

The comment records the assumption the code cannot check. Any upstream whose
ceiling is `<3.16` or higher — `2.0.1` is one — fails this assertion on a
correctly-declared ebuild. The fix is to **compute the bound and compare**: parse
`requires_python` into a minimum and maximum version tuple (the pattern already
used by `scripts/tests/test_gepa_ebuild.py:_parse_requires_python`), then test
each declared `python3_X` tag against those tuples.

## Decision required — operator sign-off

Gap (e) is a policy conflict, not a bug: the assertion and `AGENTS.md` disagree
about what `PYTHON_COMPAT` is for.

- `AGENTS.md` "Python ebuild conventions" makes `python3_{12..15}` canonical,
  derived from `_PYTHON_ALL_IMPLS` in `python-utils-r1.eclass`.
- `ebuild-updater cleanup` files any ebuild whose `PYTHON_COMPAT` omits a
  supported target as a `narrow-python-compat` defect and rewrites it to the full
  range. Commit `027d06a4` rewrote 132 ebuilds, 20 of them for this reason; the
  `book-doctor` cap added in `9052dec7` was reverted by `a8a66037` and bumped
  normally in `4b906cde`.
- Five upstreams declare an upper bound below the newest canonical target.

So an assertion that mirrors the upstream ceiling cannot hold — the cleanup pass
reverts it — and an assertion that ignores the ceiling is just the policy
re-stated. The change has to say which one it asserts.

| Option | Description | Verdict |
|---|---|---|
| A | Assert the policy: declared set equals the canonical expansion; the upstream upper bound is recorded, never asserted. The lower bound still binds. | **Chosen** |
| B | Mirror the upstream ceiling per ebuild (`python3_{12..14}` for a `<3.15` upstream). | Rejected — buys churn, not stability: `ebuild-updater cleanup` reverts it (measured twice, above), so the cap cannot survive a sync. |
| C | Keep the full range and add per-package machinery (a `python3_15` `REQUIRED_USE` guard or a mask) for the excluded target. | Rejected — no Gentoo mechanism expresses "this implementation is unbuildable for this package" short of a cap; the machinery would be per-package and unenforced. |
| D | Delete the assertion. | Rejected — the minimum-bound check is load-bearing: an upstream that raises its floor above `python3_12` genuinely cannot use `python3_12`. |

Option A is chosen. The assertion becomes: every declared tag is at or above the
computed minimum; the declared set equals the canonical `python3_{12..15}`
expansion; a declared tag at or above the computed maximum is recorded in a
module-level divergence table with the upstream's `requires_python` string, and a
separate test asserts that table matches what upstream currently declares (so a
new divergence cannot appear, and the list cannot rot).

**This ruling requires operator sign-off before implementation.** If the operator
prefers to honour upstream ceilings, option B becomes a change to
`ebuild-updater`'s cleanup pass first, and this change waits for it.

## Scope

Three test modules and one test file. No ebuild, `Manifest`, eclass or
`AGENTS.md` change; the outcome required by gap (e) is a documented policy
assertion, not a rewrite of 1,777 ebuilds.
