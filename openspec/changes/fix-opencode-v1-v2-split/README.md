# fix-opencode-v1-v2-split

Restore `dev-util/opencode` and `dev-util/opencode-bin` to the frozen v1 line: delete the v2 bumps that hijacked their discover hooks, pin those hooks to v1 tags, and build `opencode-1.19.{4,5,6}` with bun 1.4.

## Symptom

`dev-util/opencode` (the v1 source package) and `dev-util/opencode-bin` (the v1 binary package) carried 2.x ebuilds — `2.4.4`, `2.4.5`, `2.4.6` and `2.5.1` — plus the `opencode-bin-9999` live ebuild. Those versions are unbuildable from the v1 ebuilds because upstream's v2 line renamed `packages/opencode/` to `packages/cli/`; the build dies with `Module not found "packages/opencode/script/build.ts"`.

## Root cause

The v1 line is `dev-util/opencode` + `dev-util/opencode-bin` (commit `71dcb8c3b` / `f59d9ff4d`); the v2 line is packaged separately as `dev-util/opencode2`. The split held while v2 existed only as tags, because the v1 discover hooks used `use_latest_release = true` and v2 published no GitHub releases. On 2026-10-27 upstream began publishing the v2.x line as GitHub releases from `v2.2.0`, so `use_latest_release` resolved to v2 and ebuild-updater bumped the v1 packages onto v2 tags.

Independently, the v1 ebuilds `1.19.4`–`1.19.6` set `BUN_SLOT="1.3"`. Upstream `package.json` declares `"packageManager": "bun@1.4.4"` and `packages/script/src/index.ts` throws unless bun satisfies `^1.4.4`, so a build under bun 1.3.14 fails with `This script requires bun@^1.4.4, but you are using bun@1.3.14`.

## Changes

- Delete `dev-util/opencode/opencode-2.4.{4,5,6}.ebuild` and `opencode-2.5.1.ebuild`, and `dev-util/opencode-bin/opencode-bin-2.4.{4,5,6}.ebuild`, `opencode-bin-2.5.1.ebuild` and `opencode-bin-9999.ebuild` (its `releases/latest` URL now resolves to v2). Prune the corresponding `DIST` lines from both `Manifest` files.
- Set `BUN_SLOT="1.4"` and `BUN_MIN_VERSION="1.4.4"` on `dev-util/opencode/opencode-1.19.{4,5,6}.ebuild`.
- Pin `metadata/discover-hooks/dev-util/{opencode,opencode-bin}` to v1 using `use_max_tag = true` with `exclude_regex = 'v2\..*|vscode-.*|.*-(alpha|beta|rc|dev|preview|nightly|canary|snapshot).*'`. nvchecker applies `exclude_regex` with `re.fullmatch` to the raw tag name (the `v` prefix is stripped later), so the pattern must match the whole tag.
- Refresh the stale comment in `metadata/discover-hooks/dev-util/opencode2` (the hook's selection behaviour is unchanged).
- Add `scripts/tests/test_opencode_v1_v2_split.py` as the regression guard: no v2 ebuilds under the v1 packages, both v1 hooks select v1 and reject v2 tags, and the v2 hook still selects v2.

## Not in scope

- Rebuilding or re-versioning the v2 packages (`dev-util/opencode2`).
- Any change to `ebuild-updater`'s discover-hook handling. This fix is packaging-only.
