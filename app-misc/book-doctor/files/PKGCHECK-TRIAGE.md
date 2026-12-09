# pkgcheck triage — app-misc/book-doctor

`pkgcheck scan app-misc/book-doctor` — pkgcheck 0.10.50, ::gentoo synced
2026-11-27, tree state at triage `book-doctor-0.3.3`. Triaged 2026-12-09 and
re-scanned against `book-doctor-0.3.4` the same day.

`SizeViolation` only appears on the **package** target: it is emitted by
`PkgDirCheck`, whose source is `sources.PackageRepoSource`
(`pkgcheck/checks/pkgdir.py:197`). Counting before the PKG-1 and PKG-2 fixes,
`pkgcheck scan <one .ebuild>` reported four findings and the package target
five; after them those two targets report two and three (Re-scan below).

| ID | Finding | Verdict | Evidence | Actionable when |
|----|---------|---------|----------|-----------------|
| PKG-1 | `BetterCompressionUri`: `.tar.bz2` for the GitLab archive | **fixed** — `SRC_URI` + `Manifest` switched to `.tar.bz2` | The premise "we do not control the archive compression" is false: GitLab re-compresses per suffix. `file book-doctor-v0.3.3.tar.bz2` → `bzip2 compressed data, block size = 900k`; `bzip2 -tv` → `ok`; 2 316 987 B vs 3 081 980 B for `.tar.gz` (−24.8%); `tar -tf` on both → 2516 identical entries and `diff -r` of the two extracted trees → byte-identical (1740 files); top-level dir `book-doctor-v0.3.3/`, so `S` is unchanged. Manifest regenerated; the hashing method was proved first by reproducing the old `.tar.gz` BLAKE2B-512/SHA-512 values exactly (`b2sum -l 512`, `sha512sum`), then the new values were cross-checked with `openssl dgst -sha512` | GitLab stops generating bz2 tag archives (re-test with `file`/`bzip2 -tv`, not `curl -I`, which returns 200 for the HTML fallback too) |
| PKG-2 | `EPyTestPluginsSuggestion` | **fixed** — `EPYTEST_PLUGINS=( pytest-asyncio )` added above `distutils_enable_tests` | EAPI 8 defaults `EPYTEST_PLUGIN_AUTOLOAD=1` when the array is unset (`python-utils-r1.eclass:_set_epytest_plugins`), so the test phase autoloads every `pytest11` entry point installed on the build host. Measured set on this host: `pkgcore`, `langsmith_plugin`, `pytest_asyncio`, `hydra_pytest`, `anyio`, `respx` (from `/usr/lib/python3.13/site-packages/*.dist-info/entry_points.txt`). The suite needs exactly one — `asyncio` (`pyproject.toml` sets `asyncio_mode = "auto"`, 111 `async def test_` functions, no async hook in `tests/conftest.py`); the `-p no:hydra_pytest` argument existed only to suppress one of the leaks. Verified with autoload off and just that plugin: `PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p asyncio -p no:hydra_pytest -o addopts= -o filterwarnings= tests/search/test_itunes.py` → `2 passed`. `distutils_enable_tests` derived the dependency from the array — after `egencache --update`, the cache shows `dev-python/pytest-asyncio[...]` in `BDEPEND` | a test needs another plugin: declare it in the same array (the eclass then adds the BDEPEND too) |
| PKG-3a | `DeprecatedDep`: `BDEPEND`: `>=dev-python/httpx-0.28` | **recorded** — dependency unchanged | Derivative of PKG-3b: `distutils_enable_tests` copies `RDEPEND` into the test dependencies, so the same atom is re-reported under `BDEPEND` | as PKG-3b |
| PKG-3b | `DeprecatedDep`: `RDEPEND`: `>=dev-python/httpx-0.28` | **recorded** — dependency unchanged | Origin is the profile, not a pkgcheck heuristic: `::gentoo` `profiles/package.deprecated:78` (`dev-python/httpx`, entry dated 2026-04-01, rationale <https://github.com/encode/httpx/discussions/3784>). `MetadataCheck` binds `target_repo.deprecated.match` (`checks/metadata.py:1106`) and emits at `:1226`, so any atom matching `dev-python/httpx` is flagged regardless of version — `dev-python/httpx-0.29.0` is in the tree and still matches, i.e. **a bump cannot clear it**. `dev-python/httpx2` is a different package (Pydantic fork): it installs only `httpx2`/`httpcore2`, and its compat shim `httpx2/_alias.py:alias_httpx()` is opt-in ("Intended for applications migrating from `httpx` … Libraries should never call this"), with no `.pth` shim and no call site in book-doctor (`rg alias_httpx` → no hits). `import httpx` is still owned by `dev-python/httpx` (`qfile /usr/lib/python3.13/site-packages/httpx/__init__.py`), and 27 modules of `bookdoctor/` import it (29 import lines; 55 repo-wide). The `python_compile()` parity checker compares atom names against `Requires-Dist`, which declares `httpx>=0.27`, so an `httpx2` atom fails it. 81 ebuilds in ::gentoo still depend on `dev-python/httpx` | book-doctor migrates its HTTP client (code + `pyproject.toml` `httpx>=0.27` + the parity checker), or ::gentoo drops the `package.deprecated` entry. A dependency swap needs an httpx-usage compatibility review — deliberately out of scope for a triage edit |
| PKG-4 | `SizeViolation`: `files/ebuild_deps.py` 25.0 KiB > 20.0 KiB | **recorded** — accepted as shipped | The limit is a blanket per-file rule for `$FILESDIR`, with no narrower stated purpose: `class SizeViolation` … `limit = 20480  # bytes → 20 KiB`, docstring "File in $FILESDIR is too large" (`checks/pkgdir.py:126-129`), yielded for any regular file over the limit (`:292`). The companion folder rule is `TotalSizeViolation`, `limit = 51200  # bytes → 50 KiB` (`:144-147`), and this package's whole `files/` is 25.0 KiB — 49% of the folder budget, so the folder-level rule exists precisely to tolerate files in this range. The file is a single stdlib-only `Requires-Dist`↔`RDEPEND` parity checker (711 lines, tests as docstrings) that must be vendored so `python_compile()` can verify the dependency contract with no network and no extra package | the file passes ~20 KiB, or a second helper lands and `files/` approaches 50 KiB. Splitting it to satisfy the per-file number was rejected: it would add an import seam to a checker whose whole value is being one self-contained file, and buys nothing the folder rule does not already police |

## Two premises this triage corrected

Earlier notes on this package carried assumptions that the measurements above
disprove. Recording them so the next session does not re-derive them:

1. **"`httpx-0.28.1-r1` is the newest in `::gentoo` and there is no
   `package.deprecated` entry."** Both halves are stale. `dev-python/httpx-0.29.0`
   is in the tree (`emerge -p dev-python/httpx` wants it, blocked for now only by
   `starlette-1.6.0-1`'s `<dev-python/httpx-0.29` pin), and the
   `profiles/package.deprecated` entry does exist (PKG-3b).
2. **"`dev-python/httpx2-2.12.0` is installed with no ebuild in any repo."** It is
   a real installed package whose tree ebuilds have simply moved on:
   `emerge -p dev-python/httpx2` resolves `[ebuild U] dev-python/httpx2-2.16.2
   [2.12.0]`, and `qlist -Iv` attributes the install to `dev-python/httpx2`.

Also worth knowing: `python_test()` has never run on this host for 0.3.3 —
`emerge.log` shows the Dec 08 merge invoked without `USE=test`
(1796721278 → 1796721305, 27 s end-to-end, `RESTRICT="!test? ( test )"` skips
the phase). That is how PKG-2's host-dependent plugin set went unnoticed.

## Re-scan after the fixes

Measured against `book-doctor-0.3.4` with pkgcheck 0.10.50. The ebuild target:

```
app-misc/book-doctor
  DeprecatedDep: version 0.3.4: BDEPEND: deprecated dependency: >=dev-python/httpx-0.28[...]
  DeprecatedDep: version 0.3.4: RDEPEND: deprecated dependency: >=dev-python/httpx-0.28[...]
```

and the package target, which adds the `$FILESDIR` size rule:

```
app-misc/book-doctor
  SizeViolation: 'files/ebuild_deps.py' exceeds 20.0 KiB in size; 25.0 KiB total
  DeprecatedDep: version 0.3.4: BDEPEND: deprecated dependency: >=dev-python/httpx-0.28[...]
  DeprecatedDep: version 0.3.4: RDEPEND: deprecated dependency: >=dev-python/httpx-0.28[...]
```

`BetterCompressionUri` and `EPyTestPluginsSuggestion` are gone from both
targets; the lines above are the recorded dispositions PKG-3a/3b/4, unchanged
by the version bump.
