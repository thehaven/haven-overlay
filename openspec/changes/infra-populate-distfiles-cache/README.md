# infra-populate-distfiles-cache

The prepare ratchet judges the one invariant that subsumes every text-tier guard —
**the ebuild reaches `src_install`** — by running `ebuild <path> clean unpack
prepare`. It can only judge ebuilds whose sources are already on disk, because it
runs offline by design. On this host that is 272 of 3,700 ebuilds: the gate exists,
is honest, and covers 7% of the overlay.

Populating the Portage distfiles cache is the cheapest honest way to widen it. It is
a cache operation: no ebuild changes, no `Manifest` changes, nothing installed or
uninstalled, and every fetched file is content-addressed against the digest already
committed in the manifest.

## Measured starting point

```
$ python3 scripts/tests/test_ebuild_prepare.py --list
…
skipped:
  skip  1943  no distfile present in DISTDIR
  skip   977  only unrelated distfiles present
  skip   281  no DIST entries in Manifest
  skip   227  git-r3 sources
272 candidate ebuild(s)
```

- `find . -name '*.ebuild' -not -path './.scratch*' | wc -l` → **3,700**.
- `portageq distdir` → `/usr/portage-distfiles`, 16 GB, 1,154 files.
- Full probe: 272 ebuilds, 20m14s (measured 2026-12-11, Portage 3.0.84), 246 pass,
  20 fail, 6 skip. Per-ebuild cost is dominated by `unpack`, so it does not grow with
  the number of ebuilds probed — coverage grows roughly linearly in wall-clock.

The 977 "only unrelated distfiles present" class is the whole prize: those ebuilds
have a committed `DIST` entry whose filename mentions a different version than the
ebuild's `${P}`, because `ebuild-updater` accumulates versions and only the newest
was ever fetched. Fetching the missing version makes each of them a candidate with
one command. `977 + 272 = 1,249` is the upper bound; the target is **≥1,100**.

Two classes are permanently out of scope and are not addressed here:

- **281** binary packages with no `DIST` entries at all. There is nothing to fetch;
  their coverage depends on `.tar.gz`/`.zip` distfiles appearing in their manifests.
- **227** `git-r3` live ebuilds. They have no distfile to unpack, by definition.

## What this change does

1. Derive a finite fetch plan from the manifests: one `'=category/package-version'`
   atom per ebuild whose `DIST` entry is absent from `${DISTDIR}`. Never `@world`,
   never a set, never an open-ended range.
2. Dry-run each atom with `emerge --pretend --fetchonly --oneshot` and record what
   it says it would fetch. Note that this is **not** side-effect-free: measured on
   this host, a pretend run still performs the repository layout/metadata fetch and
   writes `.layout.conf.<mirror>.__download__` into `${DISTDIR}`. The runner must
   expect `${DISTDIR}` to mutate during the dry run.
3. Fetch for real with `emerge --fetchonly --oneshot '<atom>'`. Digest verification
   is Portage's, against the committed `Manifest`; a mismatched download is deleted
   by Portage and reported as a failure, not silently kept.
4. Record every attempt in an append-only report outside the repository, and
   re-run the probe so the after-picture is measured rather than assumed.

## Requirements this change must satisfy

**Idempotency.** A second run of the same plan fetches nothing, leaves the
`${DISTDIR}` file count unchanged, exits 0, and reports `fetched: 0`. Portage skips
a distfile whose size and digest already match, so this is a property of the tool,
and the change's job is to prove it rather than re-implement it.

**Fetch only what has a known distfile.** The plan is derived from committed
`Manifest` `DIST` entries, so every line names a file whose digest is already
recorded. A plan line that is not an exact `'=cat/pkg-ver'` atom is refused, which
is what prevents `@world`, `@system` and bare categories from entering by accident.

**Do not disturb installed packages.** `--fetchonly` never merges or unmerges, but
"never" is a claim to be evidenced: the world file and the `/var/db/pkg` entry count
are recorded before and after, and a change in either fails the run.

**Record what was fetched.** `${DISTDIR}/.haven-fetch-report.tsv`, append-only, one
row per distfile: date, atom, filename, bytes, sha256, outcome, and the exit code.
The plan itself is `${DISTDIR}/.haven-fetch-plan-<date>.txt`. Both live outside the
repository: they describe host cache state, not repository content, and committing
them would put a 3,700-line machine-specific file in `git status`. The human
summary — counts before and after, coverage delta, failures — is committed in this
change's `verify.md`.

**Redact credentials.** The fetch output contains the configured mirror URL, and on
this host that URL carries userinfo (`scheme://user:password@host`). Measured
2026-12-11. Neither the report nor any committed artefact may contain it: every
recorded URL is passed through a `scheme://***@host` redaction before it is
written, and the runner fails closed if a redacted line still matches
`://[^/@[:space:]]+:[^/@[:space:]]+@`.

**`=` atoms are single-quoted.** This is the repo's documented rule
(`docs/gentoo-ebuild-cheatsheet.md` "`emerge` shell quoting — MANDATORY for `=`
atom prefix"): unquoted, the `=` is shell syntax and the atom arrives mangled, and
`zsh` reports `<atom> not found`. Every emitted line is `'=category/package-version'`,
quotes included, and the runner refuses a plan containing an unquoted `=` atom.

**Expected post-change coverage.** `python3 scripts/tests/test_ebuild_prepare.py
--list` reports **≥1,100** candidates (from 272), and the "only unrelated distfiles
present" skip count falls from **977 to ≤100**. Both numbers are asserted by the
task list; neither is asserted as a runtime.

## Dependency

Every before/after measurement here is taken with
`python3 scripts/tests/test_ebuild_prepare.py --list`, the interface the prepare
ratchet exposes on `master` (merged as `fd060b7d`). The figures above were
re-measured on that commit. If the module's `--list` output changes shape, the
measurement tasks change and the fetch tasks do not.

## Rollback

Everything this change adds is either in `${DISTDIR}` (a cache) or in this change's
own files. Rollback of the cache is deleting the files the report marks `fetched` —
they are re-fetchable at any time, and nothing else references them once removed.
Rollback of the change is `git revert`. No ebuild, `Manifest`, installed package or
world entry is touched, so there is no package-level rollback.
