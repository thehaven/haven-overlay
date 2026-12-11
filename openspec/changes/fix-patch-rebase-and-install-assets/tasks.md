# Tasks - fix-patch-rebase-and-install-assets

Repair the two reproduced defects, then close the tier gap that hid them: a
rebased `wrk` patch, one canonical quota shim, a static install-asset guard that
catches the quota class in milliseconds, and an opt-in install-tier probe for what
no static read can see. Each task starts from the failure, not the repair.

## Hard constraints

- Do NOT rename or copy `wrk-4.1.0-r1-makefile.patch` into place and call it done: hunk 1's trailing context is the line 4.2.0 reordered, so it needs re-authoring, not a new filename.
- Do NOT remove `PATCHES` from `wrk-4.2.0.ebuild`, and do NOT drop the `-O2`/pkg-config hunks: they are what make `CBUILD="dev-lang/luajit:2"` and `CFLAGS` respect work.
- Do NOT bump any `opencode-plugin-quota` version. Repair the five broken versions; do not delete them, and do not "fix" them by pointing them at a newer upstream release.
- Do NOT add a sixth byte-identical `-server-shim.js` copy. The three existing copies are the same 317-byte file; the repair removes duplication, it does not add to it.
- Do NOT extend `scripts/tests/test_ebuild_prepare.py` and call the install tier covered: `newins` is an install-phase helper and `prepare` never reaches it. State the limitation in the module docstring of whatever is added.
- Do NOT repair the `wrk` defect by editing `scripts/tests/patch_files_known_broken.txt` by hand: regenerate it with `python3 scripts/tests/test_patch_files_exist.py --write-baseline`.
- Every pytest invocation needs `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` on this host: the installed hydra-core registers a pytest11 plugin that aborts collection because of the hydra-core/omegaconf mismatch. That is a host-environment issue, not a defect in this overlay.

## 1. Reproduce — RED

- [ ] 1.1 Reproduce the `wrk` failure from a clean tree: `ebuild app-benchmarks/wrk/wrk-4.2.0.ebuild clean unpack prepare` dies because `files/wrk-4.2.0-r1-makefile.patch` is absent. [unit]

  **Verification:** `PORTAGE_TMPDIR="$PWD/.wrk-probe-tmp" ebuild app-benchmarks/wrk/wrk-4.2.0.ebuild clean unpack prepare` exits non-zero and the last line names `wrk-4.2.0-r1-makefile.patch`. **Negative control:** `git log --oneline --all -- app-benchmarks/wrk/files/wrk-4.2.0-r1-makefile.patch` prints nothing, proving the file was never committed and this is not a checkout artefact.

- [ ] 1.2 Reproduce the quota failure at the install tier, and record that the prepare tier passes both before and after: `ebuild … clean install` for `opencode-plugin-quota-6.2.1` fails in `src_install`, while `clean unpack prepare` exits 0 for the same ebuild. [integration]

  **Verification:** the `install` run exits non-zero with `newins: …/opencode-plugin-quota-6.2.1-server-shim.js: No such file or directory`, and the `prepare` run for the same ebuild exits 0 — the pair of outcomes is the evidence that the prepare tier cannot see this class. Repeat for 5.0.3, 6.0.0, 6.1.0, 6.2.0. **Negative control:** `opencode-plugin-quota-6.2.2` (unversioned shim) reaches `install` exit 0, so the failure is the missing asset, not the phase.

- [ ] 1.3 Add `scripts/tests/test_install_assets_exist.py` with its `--write-baseline` generator and ratchet tests, resolving `${FILESDIR}`-rooted arguments of `newins`, `doins`, `dobin`, `dosym` and `fperms` with `${P}`, `${PN}`, `${PV}`, `${PF}` and `${CATEGORY}` expanded the way Portage does. [unit]

  **Verification:** before the repairs, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/test_install_assets_exist.py -q` fails naming `opencode-plugin-quota-{5.0.3,6.0.0,6.1.0,6.2.0,6.2.1}` and the exact `…-server-shim.js` path for each. **Negative control:** `PATCH_FILES_STRICT`-style override `INSTALL_ASSETS_STRICT=1` reports every unresolved entry, including any pre-existing ones in the committed baseline.

## 2. Implement — GREEN

- [ ] 2.1 Re-author hunk 1 of the wrk patch against `wrk-4.2.0/Makefile` (trailing context `LIBS    := -lm -lssl -lcrypto -lpthread`), keep hunks 2–4 verbatim, and add the result as `app-benchmarks/wrk/files/wrk-4.2.0-r1-makefile.patch` with a header naming the 4.2.0 source. [unit]

  **Verification:** task 1.1's command now exits 0, and after `prepare` the unpacked `Makefile` line 1 is `CFLAGS  += -std=c99 -Wall -D_REENTRANT` and line 2 is `LIBS    := -lm -lssl -lcrypto -lpthread` (the patch removed `-O2` and left the reordered `LIBS` intact). Hunks 2–4 land: line 27 reads `LIBS := $(shell pkg-config luajit --libs) $(LIBS)`, line 54 no longer begins with `@`. **Negative control:** restoring the 4.1.0 context line (`LIBS    := -lpthread -lm -lssl -lcrypto`) in the hunk makes the prepare run fail at `Hunk #1`.

- [ ] 2.2 Regenerate both ratchet baselines after 2.1 — `scripts/tests/patch_files_known_broken.txt` and `scripts/tests/prepare_known_broken.txt` — and confirm `app-benchmarks/wrk-4.2.0` no longer appears in either. Regenerating the prepare baseline costs a full probe run, because `--write-baseline` executes the probe. [unit]

  **Verification:** `python3 scripts/tests/test_patch_files_exist.py --write-baseline` leaves a zero-byte-or-absent patch baseline, and `python3 scripts/tests/test_ebuild_prepare.py --write-baseline` leaves a `prepare_known_broken.txt` of 8 lines (9 on `fd060b7d`, one of them `app-benchmarks/wrk-4.2.0`); `grep -c wrk` against both returns 0. **Negative control:** deleting the new wrk patch makes the patch guard fail naming `app-benchmarks/wrk/wrk-4.2.0.ebuild: …/wrk-4.2.0-r1-makefile.patch`, and the prepare guard's stale-entry test fail on `app-benchmarks/wrk-4.2.0` — both ratchets are still armed.

- [ ] 2.3 Point all six `${P}`-versioned quota ebuilds (5.0.2, 5.0.3, 6.0.0, 6.1.0, 6.2.0, 6.2.1) at `${FILESDIR}/server-shim.js`, then `git rm` the two now-unreferenced versioned copies (`opencode-plugin-quota-5.0.2-server-shim.js`, `opencode-plugin-quota-6.2.2-server-shim.js`). [unit]

  **Verification:** `grep -rn 'server-shim' dev-util/opencode-plugin-quota/*.ebuild` shows ten references, all `${FILESDIR}/server-shim.js`; `ls dev-util/opencode-plugin-quota/files/` shows exactly one shim. Task 1.3's guard exits 0. **Negative control:** `sha256sum` of the surviving shim still starts `c2fa3578dad7` and is 317 bytes — the three files were identical, so removing two changes no installed content.

- [ ] 2.4 Commit the static guard's baseline (`scripts/tests/install_assets_known_broken.txt`), generated from the tree: any pre-existing unresolved install asset outside this change is recorded, and none of the five quota versions appears in it. [unit]

  **Verification:** `git show HEAD --format= -- scripts/tests/install_assets_known_broken.txt` and `grep -c 'opencode-plugin-quota'` against that file returns 0. **Negative control:** a stale baseline line (an entry that no longer reproduces) makes the guard's stale-entry test fail and names the line to delete.

- [ ] 2.5 Add `scripts/tests/test_ebuild_install.py`: the opt-in executing install-tier probe (`ebuild <pkg> clean install`) with its own `PORTAGE_TMPDIR`, an offline failing `FETCHCOMMAND` exactly as `test_ebuild_prepare.py` does, `INSTALL_PROBE=1` to enable, `INSTALL_STRICT=1` to ignore the baseline, and `install_known_broken.txt` to ratchet — and open its module docstring by stating that a prepare-only probe structurally cannot detect an install-phase defect, with the quota five as the worked example. [integration]

  **Verification:** `INSTALL_PROBE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/test_ebuild_install.py -q -k opencode-plugin-quota` exits 0 after 2.3 and `-k wrk` exits 0 after 2.1, while reverting 2.3 makes the quota selection fail naming `newins`. Without `INSTALL_PROBE=1` the probe tests skip and the module's pure-function tests run in under a second. **Negative control:** the offline `FETCHCOMMAND` means an ebuild whose distfile is absent records a SKIP, never a PASS — assert with one ebuild whose distfile is deliberately absent.

- [ ] 2.6 Measure the install tier's cost on the repaired tree and record it in the module docstring, the way the prepare probe records 272 ebuilds in ~22 minutes. Do not assert an unmeasured runtime. [docs]

  **Verification:** the docstring states candidate count, wall-clock, and pass/fail/skip split from a real run, with the date and Portage version alongside. **Negative control:** re-running on the same tree produces the same split (the probe is sequential and order-stable); a differing pass count must be explained or the entry moves to the baseline.

## 3. Verify

- [ ] 3.1 `wrk` reaches `install` and installs its binary. [integration]

  **Verification:** `PORTAGE_TMPDIR="$PWD/.wrk-probe-tmp" ebuild app-benchmarks/wrk/wrk-4.2.0.ebuild clean install` exits 0 and `${D}/usr/bin/wrk` exists inside the image directory. **Negative control:** the image's `wrk --version` is not asserted here (the binary is a cross-build artefact of the toolchain, not this change); the existence check is the invariant.

- [ ] 3.2 Every previously broken quota version reaches `install` and ships one shim. [integration]

  **Verification:** for each of 5.0.3, 6.0.0, 6.1.0, 6.2.0, 6.2.1, `ebuild … clean install` exits 0 and `${D}` contains exactly one `server.js` whose sha256 starts `c2fa3578dad7`.

- [ ] 3.3 The default suite is unchanged by the two new guards. [integration]

  **Verification:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/ -q` exits 0, and `test_install_assets_exist.py` contributes no network access and no root requirement (run it as the unprivileged operator, with no sudo).

- [ ] 3.4 No ebuild outside the two packages changed, and no `Manifest` changed. [unit]

  **Verification:** `git diff --name-only master..HEAD` lists only `app-benchmarks/wrk/*`, `dev-util/opencode-plugin-quota/*`, `scripts/tests/*`, `openspec/changes/fix-patch-rebase-and-install-assets/*`; `git diff --name-only master..HEAD -- '*/Manifest'` is empty for both packages, because no `SRC_URI` changed.

- [ ] 3.5 `openspec validate --strict` passes for this change. [docs]

  **Verification:** `openspec validate fix-patch-rebase-and-install-assets --type change --strict` prints `is valid` and the `skip_specs` INFO line.
