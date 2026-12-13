# Tasks - add-dependency-specifier-drift-scan

An offline audit plus a three-class ratchet that diffs upstream
`pyproject.toml` requirement specifiers against the dependency atoms an ebuild
declares, so that a dropped `!=`, a dropped or flattened `<`, and an extras
extra with no recorded disposition stop being invisible.

## Hard constraints

- **Documents only in this directory.** Authoring this change creates no ebuild,
  script, test or config in the overlay. The deliverables here are `README.md`
  and this file; the implementation is the work below, to be done under its own
  review.
- **Offline.** At scan time no task may fetch, resolve, or invoke the network.
  Inputs are the ebuild, its `Manifest`, and the matching tarball in `--distdir`
  (default `/usr/portage-distfiles`). An ebuild whose distfile is absent is
  reported as skipped with a reason; it is never downloaded and never silently
  passed.
- **Do NOT duplicate an existing guard.** `scripts/audit_pep517_backend_drift.py`
  reads `build-backend` only; `scripts/tests/test_hermes_evolution_ebuild.py`
  checks bare-name presence and discards operators; `scripts/tests/test_mcp_pin.py`
  asserts one hand-written `<2` bound against a hand-maintained list;
  `scripts/tests/test_mcp_proxy_for_aws_ebuild.py` asserts one hard-coded
  `<dev-python/fastmcp-3.5` string. None of them diffs an operator set, and this
  change must not restate what any of them already asserts.
- **Never hand-edit a baseline.** Regenerate it with `--write-baseline` and review
  the diff like code. The model is `scripts/tests/patch_files_known_broken.txt`
  and `scripts/tests/prepare_known_broken.txt`.
- **Three classes, ratcheted separately.** A new `dropped-exclusion` finding must
  not be absorbed by an upper-bound baseline entry, or by an extras one. Each
  class carries its own baseline file and its own stale-entry test.
- **Non-goal, stated once and honoured everywhere:** the scan validates that a
  disposition is RECORDED, not that it is correct. A wrong-but-recorded decision
  passes. Do not add a correctness check to make the finding count look better.
- **Do NOT edit an ebuild to clear a finding.** The finding is the deliverable;
  repairing the ebuild is a separate change.
- Every pytest invocation needs `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` on this host:
  the installed hydra-core registers a pytest11 plugin that aborts collection
  because of the hydra-core/omegaconf mismatch. That is a host-environment issue,
  not a defect in this overlay.
- Every number quoted in code comments, docstrings or docs carries the command
  that produced it, as in `README.md` § Measured exposure.

## 1. Offline extraction and diff

- [ ] 1.1 Resolve each ebuild's upstream tarball from `Manifest` and `--distdir`,
  and emit an explicit skip record when it is absent. [scan]

  **Verification:** `--distdir /usr/portage-distfiles` over `dev-python/headroom-ai`
  resolves all 10 ebuilds and reports 0 downloads; the same run with `--distdir`
  pointed at an empty directory reports 10 skips whose reason is
  `distfile-absent` and still exits 0. **Negative control:** a run that shells out
  to `ebuild ... unpack` or reaches the network fails the offline assertion in
  5.1; a run that reports 0 skips against an empty directory is not checking.

- [ ] 1.2 Parse `pyproject.toml` out of the tarball in memory, carrying
  `(name, operator, version, extras, marker, source-section)` per requirement
  rather than a name and a marker. [unit]

  **Verification:** for `headroom-ai-0.46.0.gh.tar.gz` the reader returns
  `ast-grep-cli` with operator `!=` and version `0.44.1`, and `httpx` with extras
  `('http2',)` from the `proxy` optional-dependency group. **Negative control:** a
  reader returning `('ast-grep-cli', '')`, or a bare name, is the current
  `pyproject.py:144` behaviour and must fail the test.

- [ ] 1.3 Read RDEPEND atoms preserving operator and version, including `!=`,
  `<`, `<=` and `~=`. [unit]

  **Verification:** on `dev-python/headroom-ai/headroom-ai-0.38.0.ebuild:51` the
  reader returns two atoms for `dev-python/ast-grep-cli` — `>=0.30.0` and
  `!=0.44.1`; on `net-misc/flexget/flexget-3.22.16.ebuild:41` it returns
  `<=2.0.4` for `dev-python/guessit`. **Negative control:** an atom reader that
  reuses `_RDEPEND_ATOM_RE` (`cleanup.py:515-517`, class `^[<>=~]*`, no `!`)
  loses the exclusion and must fail this test.

- [ ] 1.4 Diff the two sets into exactly three finding classes:
  `dropped-exclusion`, `dropped-or-flattened-upper-bound` and
  `extras-undispositioned`. [unit]

  **Verification:** three fixture ebuilds — one with the `!=` removed, one with
  `<` flattened to `>=`, one with an upstream extra and no disposition record —
  each produce exactly one finding naming the class, the ebuild path, the package
  and the upstream specifier. **Negative control:** a faithful transcription
  (both atoms present, bound preserved, disposition recorded) produces zero
  findings; a diff that reports the faithful case is not comparing specifiers.

## 2. Ratchet the three classes

- [ ] 2.1 Add one committed baseline per class under
  `scripts/tests/specifier_drift_baseline/` (`exclusion.txt`, `upper-bound.txt`,
  `extras.txt`), sorted and duplicate-free, regenerated only by
  `--write-baseline`. [unit]

  **Verification:** `python3 scripts/audit_specifier_drift.py --write-baseline`
  regenerates all three files byte-for-byte and leaves `git status --porcelain`
  clean on a second run. **Negative control:** a hand-added line that no longer
  reproduces fails the stale-entry test and names the exact line to delete.

- [ ] 2.2 Give each class its own stale-entry test, so one class cannot mask
  another. [unit]

  **Verification:** mutating `exclusion.txt` alone turns exactly one test red and
  leaves the upper-bound and extras tests green. **Negative control:** a single
  combined baseline — where a mutation in one class changes another class's
  verdict — fails this task.

- [ ] 2.3 Add `SPECIFIER_DRIFT_STRICT=1`, which ignores all three baselines and
  reports every finding. [unit]

  **Verification:** with strict on, the run exits non-zero and lists every
  pre-existing finding; with strict off, the same tree exits 0 and lists only
  findings not in a baseline. **Negative control:** a strict mode that still
  honours a baseline entry cannot be distinguished from the default run and
  fails this task.

## 3. Extras dispositions

- [ ] 3.1 Define `scripts/tests/specifier_drift_dispositions.txt`: one line per
  (ebuild, extra) naming the strategy — `folded`, `explicit-atom`, `use-flag`,
  `not-packaged`, `quoted-only` — and the evidence location. [unit]

  **Verification:** an unknown strategy name exits non-zero naming the offending
  line; a record whose evidence path does not exist is reported, not accepted
  silently. **Negative control:** a missing record yields
  `extras-undispositioned`; a record with a strategy the scan does not recognise
  must fail loudly rather than count as recorded.

- [ ] 3.2 Seed the five worked examples as records: `fastmcp-4.1.3:27` (folded),
  `mcp-proxy-for-aws-2.0.1:23-28` and `google-genai-3.4.0:39` (explicit-atom),
  `gepa` `IUSE` at `:17` with `scripts/tests/test_gepa_ebuild.py:118` (use-flag),
  `pfsense-mcp-server-1.1.0-r1:28,74-75` (not-packaged), and
  `headroom-ai-0.46.0:42` (quoted-only). [docs]

  **Verification:** each of the five lines cites a path and line that exist in
  the tree today, and the scan accepts all five as recorded dispositions.
  **Negative control:** deleting the `quoted-only` record for `headroom-ai` must
  produce an `extras-undispositioned` finding — quoted-only is a record, not an
  exemption.

## 4. Documentation

- [ ] 4.1 Update `AGENTS.md` with the scan command, the three baseline files, the
  `--write-baseline` workflow and the `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`
  workaround. [docs]

  **Verification:** the added block names the script, the `--distdir` default and
  the regeneration command; `grep -n 'specifier_drift' AGENTS.md` returns the new
  lines. **Negative control:** an entry that tells the reader to edit a baseline
  by hand fails review at 5.4.

- [ ] 4.2 Record measured coverage — resolved, skipped and total — with the
  command that produced each figure. [docs]

  **Verification:** the coverage figures in the docs are reproduced verbatim by
  `python3 scripts/audit_specifier_drift.py --distdir /usr/portage-distfiles
  --coverage`, and every figure has its command beside it. **Negative control:** a
  coverage claim without a command is a number with no provenance and fails 5.4.

## 5. Verify

- [ ] 5.1 Prove the scan is offline: run it with the network namespace removed
  (`unshare -n`) and confirm identical output. [unit]

  **Verification:** `unshare -n python3 scripts/audit_specifier_drift.py --distdir
  /usr/portage-distfiles --json` matches the networked run's JSON byte-for-byte.
  **Negative control:** a scan that changes its output when the network is
  removed was relying on it, and fails this task.

- [ ] 5.2 Run the three negative controls end to end (1.4) against fixtures, not
  against the tree. [unit]

  **Verification:** each fixture produces exactly its own class, and the faithful
  fixture produces none; the corresponding baseline entry is what reconciles the
  tree run. **Negative control:** if a fixture finding lands in the wrong class,
  the ratchet is masking it under a different baseline and 2.2 is void.

- [ ] 5.3 Audit non-duplication against the four existing guards, and record the
  result. [scan]

  **Verification:** the audit names each guard and shows what it does not cover;
  the new scan is the only place an operator set is diffed. **Negative control:**
  a new assertion that restates `<dev-python/fastmcp-3.5` or the `dev-python/mcp`
  `<2` bound is duplication and must be removed, not ratcheted.

- [ ] 5.4 Confirm the non-goal holds: a deliberately wrong-but-recorded
  disposition passes the scan, and a missing record fails it. [unit]

  **Verification:** swapping a `quoted-only` record for `folded` on an ebuild that
  installs nothing changes no finding; deleting the record raises
  `extras-undispositioned`. **Negative control:** a scan that fails the
  wrong-but-recorded case has started judging correctness and contradicts
  `README.md` § Non-goals.
