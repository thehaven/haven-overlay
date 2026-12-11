# fix-patch-rebase-and-install-assets

Two reproduced build defects, in two packages, that every existing text-tier guard
reports as clean. Neither is a typo: one needs a patch re-authored against a moved
context line, and both were invisible to `scripts/tests/test_patch_files_exist.py`
because the first names a file that does not exist at all (that is why it is the
single remaining baseline entry) and the second names an install-phase asset that
the prepare ratchet stops short of.

## 1. `app-benchmarks/wrk/wrk-4.2.0.ebuild` — patch must be rebased, not renamed

`wrk-4.2.0.ebuild:42` declares:

```bash
PATCHES=( "${FILESDIR}/${P}-r1-makefile.patch" )
```

`${P}` is `wrk-4.2.0`, so that resolves to
`app-benchmarks/wrk/files/wrk-4.2.0-r1-makefile.patch`. Measured on `master`:

- `ls app-benchmarks/wrk/files/` lists one file, `wrk-4.1.0-r1-makefile.patch`.
- `git log --oneline --all -- app-benchmarks/wrk/files/wrk-4.2.0-r1-makefile.patch`
  is empty: it was never committed. There is nothing to rename.
- `scripts/tests/patch_files_known_broken.txt` is one line, and this is it. It is
  also line 1 of the nine entries in `scripts/tests/prepare_known_broken.txt` on
  `fd060b7d`: the prepare probe fails the same ebuild for the same missing patch,
  so repairing it clears an entry from both ratchets.

Copying the 4.1.0 patch into place does not repair it. Its hunk 1 reads:

```diff
@@ -1,4 +1,4 @@
-CFLAGS  += -std=c99 -Wall -O2 -D_REENTRANT
+CFLAGS  += -std=c99 -Wall -D_REENTRANT
 LIBS    := -lpthread -lm -lssl -lcrypto
 
 TARGET  := $(shell uname -s | tr '[A-Z]' '[a-z]' 2>/dev/null || echo unknown)
```

`wrk-4.2.0/Makefile` (from `/usr/portage-distfiles/wrk-4.2.0.tar.gz`, which is
present on this host) reads at lines 1–2:

```make
CFLAGS  += -std=c99 -Wall -O2 -D_REENTRANT
LIBS    := -lm -lssl -lcrypto -lpthread
```

The line the patch uses as hunk 1's trailing context is exactly the line 4.2.0
reordered. The other three hunks are context-stable: hunk 2's anchor
`LIBS := -lluajit-5.1 $(LIBS)` is still line 27, and hunks 3 and 4 still match the
`@echo LINK` / `@echo CC` recipe pairs at lines 54–55 and 70–71. So the repair is
hunk 1 re-authored against the 4.2.0 ordering, in a file named `wrk-4.2.0-…`.

Dropping the patch is not the cheap option it looks like: it is what strips the
upstream `-O2` from `CFLAGS` and replaces the hard-coded `-lluajit-5.1` with
`$(shell pkg-config luajit --libs)`, which is what makes `CBUILD="dev-lang/luajit:2"`
work. Without it the ebuild builds, but not the build this package declares.

### Decision: rebase (chosen) vs rename (rejected) vs drop (rejected)

| Option | Verdict |
|---|---|
| Re-author hunk 1 against the 4.2.0 `LIBS` ordering; keep hunks 2–4 verbatim; name the file `wrk-4.2.0-r1-makefile.patch`. | **Chosen** — the only option that yields a patch which applies at full context *and* preserves the declared build (no `-O2`, pkg-config luajit). |
| Copy `wrk-4.1.0-r1-makefile.patch` to the 4.2.0 name. | Rejected — hunk 1 then applies at best with fuzz against a line that has genuinely changed meaning, and the patch file would claim to have been authored for 4.2.0 when it was not. |
| Remove `PATCHES` from the 4.2.0 ebuild. | Rejected — silently changes the build: `-O2` returns to `CFLAGS` and luajit linking reverts to `-lluajit-5.1`, defeating `CBUILD`. |

## 2. `dev-util/opencode-plugin-quota` — install assets that do not exist

Five versions call `newins` on a `${P}`-versioned shim that is not in `files/`
(line 32 in each ebuild):

| Ebuild | `newins` source | Present? |
|---|---|---|
| `opencode-plugin-quota-5.0.2` | `${FILESDIR}/${P}-server-shim.js` | yes (`…-5.0.2-server-shim.js`) |
| `opencode-plugin-quota-5.0.3` | `${FILESDIR}/${P}-server-shim.js` | **no** |
| `opencode-plugin-quota-6.0.0` | `${FILESDIR}/${P}-server-shim.js` | **no** |
| `opencode-plugin-quota-6.1.0` | `${FILESDIR}/${P}-server-shim.js` | **no** |
| `opencode-plugin-quota-6.2.0` | `${FILESDIR}/${P}-server-shim.js` | **no** |
| `opencode-plugin-quota-6.2.1` | `${FILESDIR}/${P}-server-shim.js` | **no** |
| `opencode-plugin-quota-6.2.2`, `-6.2.2-r1`, `-6.3.0` | `${FILESDIR}/server-shim.js` | yes (unversioned) |

`ls dev-util/opencode-plugin-quota/files/` holds
`opencode-plugin-quota-5.0.2-server-shim.js`,
`opencode-plugin-quota-6.2.2-server-shim.js` and `server-shim.js`. The five
versions in bold have no asset.

The three shim files are **byte-identical**: 317 bytes each, sha256 starting
`c2fa3578dad7`. So the per-version naming carries no information, and it is the
reason the defect exists: every new version copies the previous ebuild, which
points at a `-${P}-` file nobody adds.

### Decision: one canonical unversioned shim (chosen)

Repoint all eight versioned-reference ebuilds (5.0.2 included) at
`${FILESDIR}/server-shim.js`, then `git rm` the two now-unreferenced versioned
copies. Chosen over copying the nearest versioned shim per version (five more
identical files, and the same defect on the next bump) and over bumping the five
broken versions to 6.2.2 (a packaging change, not a repair — and those versions
are the ones `ebuild-updater` accumulated for a reason). If a future version needs
a *different* shim, it gets a versioned file then, with a diff that proves it
differs.

## 3. Why a prepare-only probe cannot see this

`newins` is an install-phase helper: `ebuild <pkg> clean unpack prepare` never
reaches `src_install`, so it exits 0 for all five broken quota versions. This is a
structural limit, not a coverage gap to be tuned away — the prepare ratchet
(`scripts/tests/test_ebuild_prepare.py`, on `master` since `fd060b7d`) judges
exactly one invariant, "reaches `src_install`", and an install-phase asset is
outside it by construction.

Two tiers are therefore required, cheapest first:

1. **Static, always-on:** extend the `${FILESDIR}` resolution already proven by
   `test_patch_files_exist.py` to install helpers (`newins`, `doins`, `dobin`,
   `dosym` targets, `fperms`), resolving `${P}`, `${PN}`, `${PV}`, `${PF}` and
   `${CATEGORY}` the way Portage does. This catches the quota class in
   milliseconds, offline, unprivileged, with no distfile and no root.
2. **Executing, opt-in:** an install-tier probe, `ebuild <pkg> clean install`,
   under its own `PORTAGE_TMPDIR` and an offline `FETCHCOMMAND`, ratcheted exactly
   like the prepare probe (`INSTALL_PROBE=1`, `INSTALL_STRICT=1`, a committed
   baseline). This catches what no static read can: a `newins` whose filename is
   computed, a `doins` of a glob, a `dobin` of a build artefact the build never
   produces.

The executing tier is strictly more expensive than prepare — `install` requires
`compile` to have run, so every probed ebuild pays its full build — which is why it
is opt-in and ratcheted, and why tier 1 lands first and carries the fast gate.
