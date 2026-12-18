# Tasks - fix-opencode-v1-v2-split

Restore the opencode v1/v2 packaging split: `dev-util/opencode` and
`dev-util/opencode-bin` track the frozen v1 line, `dev-util/opencode2` tracks
v2. Upstream began publishing v2.x as GitHub releases from `v2.2.0`
(2026-10-27), which hijacked the v1 hooks' `use_latest_release = true` and
bumped the v1 packages onto v2 tags whose ebuilds cannot build (v2 renamed
`packages/opencode/` to `packages/cli/`).

## Hard constraints

- Do NOT touch `dev-util/opencode2` ebuilds: the v2 line is already packaged there.
- Do NOT drop the v1 line or force v2 into `dev-util/opencode`; the two lines stay separate.
- The v1 discover hooks must use `use_max_tag = true`, not `use_latest_release = true`, because `releases/latest` now resolves to v2.
- Every pytest invocation needs `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` on this host: the installed hydra-core registers a pytest11 plugin that aborts collection because of the hydra-core/omegaconf mismatch.

## 1. Remove the v2 bumps from the v1 packages

- [x] 1.1 Delete `dev-util/opencode/opencode-2.4.4.ebuild`, `opencode-2.4.5.ebuild`, `opencode-2.4.6.ebuild` and `opencode-2.5.1.ebuild`, and prune their `DIST` lines from `dev-util/opencode/Manifest`. [fix]

  **Verification:** `ls dev-util/opencode/*.ebuild` lists only 1.x ebuilds; `grep -c '^DIST ' dev-util/opencode/Manifest` matches the remaining ebuilds.

- [x] 1.2 Delete `dev-util/opencode-bin/opencode-bin-2.4.4.ebuild`, `opencode-bin-2.4.5.ebuild`, `opencode-bin-2.4.6.ebuild`, `opencode-bin-2.5.1.ebuild` and `opencode-bin-9999.ebuild` (its `releases/latest` URL now resolves to v2), and prune their `DIST` lines from `dev-util/opencode-bin/Manifest`. [fix]

  **Verification:** `ls dev-util/opencode-bin/*.ebuild` lists only 1.x ebuilds; `grep -c '^DIST ' dev-util/opencode-bin/Manifest` matches the remaining ebuilds.

## 2. Pin the v1 discover hooks and fix the v1 build

- [x] 2.1 Pin `metadata/discover-hooks/dev-util/opencode` and `metadata/discover-hooks/dev-util/opencode-bin` to v1: `use_max_tag = true` with `exclude_regex = 'v2\..*|vscode-.*|.*-(alpha|beta|rc|dev|preview|nightly|canary|snapshot).*'`. nvchecker applies `exclude_regex` with `re.fullmatch` to the raw tag name, so the regex must match the whole tag. [fix]

  **Verification:** `scripts/tests/test_opencode_v1_v2_split.py::test_v1_discover_hook_selects_v1_only` passes: the regex matches `v2.6.4` in full and does not match `v1.19.6`.

- [x] 2.2 Refresh the stale comment in `metadata/discover-hooks/dev-util/opencode2` to note that v2 now publishes GitHub releases; the hook's selection behaviour is unchanged. [docs]

  **Verification:** `git diff metadata/discover-hooks/dev-util/opencode2` shows only the comment hunk.

- [x] 2.3 Set `BUN_SLOT="1.4"` and `BUN_MIN_VERSION="1.4.4"` on `dev-util/opencode/opencode-1.19.4.ebuild`, `opencode-1.19.5.ebuild` and `opencode-1.19.6.ebuild`, matching upstream `package.json` `"packageManager": "bun@1.4.4"` (the build script throws unless bun satisfies `^1.4.4`). [fix]

  **Verification:** `sudo ebuild dev-util/opencode/opencode-1.19.6.ebuild clean install` exits 0 with bun 1.4.4; the binary builds and prints `Smoke test passed: 1.19.6`. **Before the fix:** builds failed with `This script requires bun@^1.4.4, but you are using bun@1.3.14`.

## 3. Regression guard and verification

- [x] 3.1 Add `scripts/tests/test_opencode_v1_v2_split.py`: assert the v1 packages carry no v2 ebuilds, both v1 discover hooks select v1 and reject v2 tags, and the v2 hook still selects v2. [unit]

  **Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/test_opencode_v1_v2_split.py -q` → 5 passed.

- [x] 3.2 Run the neighbouring overlay guards and solver check. [unit]

  **Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/test_opencode_v1_v2_split.py scripts/tests/test_patch_files_exist.py scripts/tests/test_overlay_duplicates.py scripts/tests/test_package_mask.py` → 34 passed; `emerge --pretend --update dev-util/opencode` → `[ebuild U ] dev-util/opencode-1.19.6 [1.19.3]`; `pkgcheck scan` reports no error-class findings.
