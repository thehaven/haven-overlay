# Tasks - add-patch-files-ratchet

Ratchet the repo-wide `PATCHES=` existence guard so it is green on the committed baseline and red only on new breakage. The 24 pre-existing entries are real unbuildable ebuilds, but repairing them is a separate change: a gate that is permanently red gets ignored or disabled, and then it catches nothing.

## Hard constraints

- Do NOT edit, move or delete any existing ebuild, patch file or `Manifest` to clear the baseline. The baseline records pre-existing breakage; it does not authorise fixing it here.
- Do NOT hand-edit `scripts/tests/patch_files_known_broken.txt`: regenerate it with `python3 scripts/tests/test_patch_files_exist.py --write-baseline`.
- Do NOT silence, skip or xfail a test to reach green.
- Every pytest invocation needs `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` on this host: the installed hydra-core registers a pytest11 plugin that aborts collection because of the hydra-core/omegaconf mismatch. That is a host-environment issue, not a defect in this overlay.

## 1. Ratchet the guard

- [x] 1.1 Add `scripts/tests/test_patch_files_exist.py` with a `--write-baseline` generator and ratchet tests: fail on entries not in the baseline, fail when a baseline line no longer reproduces, and assert the baseline is sorted and duplicate-free. [unit]

  **Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/test_patch_files_exist.py -q` exits 0 on the current tree. **Negative control:** injecting one fake unresolved ebuild makes the guard fail naming only that entry.

- [x] 1.2 Add `scripts/tests/patch_files_known_broken.txt`, generated (not hand-typed) from the current tree: 24 entries across 21 ebuilds, sorted and duplicate-free. [unit]

  **Verification:** `python3 scripts/tests/test_patch_files_exist.py --write-baseline` regenerates the file byte-for-byte; `wc -l` shows 24. **Negative control:** a stale line makes the stale-entry test fail and names the exact line to delete.

- [x] 1.3 Add the `PATCH_FILES_STRICT=1` escape hatch that ignores the baseline and fails on every unresolved entry. [unit]

  **Verification:** `PATCH_FILES_STRICT=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/test_patch_files_exist.py -q` fails naming all 24 entries and skips the stale-entry test.

- [x] 1.4 Update `AGENTS.md` (Quick commands, Verified gotchas) with the working pytest invocation, the reason for the plugin workaround, and the baseline update workflow. [docs]

## 2. Verify

- [x] 2.1 The guard passes on the current tree (baseline subset), and injecting one fake unresolved entry fails naming only that entry. [unit]
- [x] 2.2 A deliberately stale baseline line fails with the exact line to delete. [unit]
- [x] 2.3 `PATCH_FILES_STRICT=1` produces the full 24-entry failure. [unit]
- [x] 2.4 `git diff --name-only master..HEAD` shows no ebuild, patch file or `Manifest` change. [unit]
