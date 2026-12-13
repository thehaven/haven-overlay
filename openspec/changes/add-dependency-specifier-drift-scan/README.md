# add-dependency-specifier-drift-scan

An offline audit and ratchet that diffs the requirement specifiers in an upstream
`pyproject.toml` against the dependency atoms an ebuild actually declares, so that
three classes of silent loss become findings instead of folklore.

## Scope

This change specifies the scan and its ratchet. It creates no ebuild, script or
config here: what lands in this directory is the specification, and the
implementation is the work `tasks.md` describes. At scan time nothing may touch
the network — every input is a tarball already in `DISTDIR` (`/usr/portage-distfiles`
on this host) plus the ebuild already in the tree.

The scan answers one question per ebuild: did the upstream requirement's
constraint survive transcription into a Gentoo atom? It does not answer whether
the ebuild is correct, and it resolves nothing.

## Why the loss is silent

Four locations in `ebuild-updater`
(`/storage/home/haven/projects/ebuild-updater`) combine to make a discarded
operator invisible:

| Location | What it does | What is lost |
|---|---|---|
| `src/ebuild_updater/pyproject.py:144` | `re.match(r"\s*([A-Za-z0-9_.\-]+)", name_part)` — a name-only regex | everything after the name: operator, version, extras |
| `src/ebuild_updater/pyproject.py:154-156` | returns `list[tuple[str, str]]` (name, marker) | there is no field to carry a specifier, so none can reach a caller |
| `src/ebuild_updater/bump.py:1168`, `:1172`, `:1175` | the only emitted forms are `>=dev-python/<name>-0[${PYTHON_USEDEP}]` | no code path can emit an exclusion or an upper bound |
| `src/ebuild_updater/cleanup.py:729-734` | `upstream_names = {name for name, _marker in upstream}`, then `upstream_atoms`, then `missing = upstream_atoms - rpresent` | the comparison is a set difference over bare names, so a dropped constraint has no representation and cannot become a finding |

`!=`, `<`, `>=` and `~=` are therefore discarded identically: as nothing. A
dropped `!=` and a dropped `<` produce the same value — absence — which is why
this needs its own scan rather than a wider regex in `cleanup scan`. The
`_RDEPEND_ATOM_RE` class `^[<>=~]*` (`cleanup.py:515-517`) makes it worse: `!` is
not in the class, so an exclusion atom is not even captured as an atom reference.

## Measured exposure, 2026-12-13

Every figure below came from the command shown, run in
`/var/db/repos/haven-overlay` on 2026-12-13. Figures from earlier sessions that
this session could not reproduce are listed, and excluded, at the end of this
section.

### Exclusions transcribed: 10 ebuilds, one package, one line

```
$ grep -rl '!=dev-python/' --include='*.ebuild' . | wc -l
10
$ grep -rn '!=dev-python/' --include='*.ebuild' dev-python/headroom-ai/ | cut -d: -f2 | sort -u
51
$ ls -1 dev-python/headroom-ai/*.ebuild | sed 's|.*/||'
headroom-ai-0.38.0.ebuild
headroom-ai-0.39.0.ebuild
headroom-ai-0.39.1.ebuild
headroom-ai-0.40.0.ebuild
headroom-ai-0.41.0.ebuild
headroom-ai-0.42.0.ebuild
headroom-ai-0.43.1.ebuild
headroom-ai-0.44.0.ebuild
headroom-ai-0.45.0.ebuild
headroom-ai-0.46.0.ebuild
```

All ten are `dev-python/headroom-ai`, and every one carries the exclusion at
line 51 as the sibling of a positive atom:

```
>=dev-python/ast-grep-cli-0.30.0[${PYTHON_USEDEP}] !=dev-python/ast-grep-cli-0.44.1[${PYTHON_USEDEP}]
```

**The series has a hole.** There is no `0.43.0`; `0.43.1` is present instead.
The ten versions are 0.38.0, 0.39.0, 0.39.1, 0.40.0, 0.41.0, 0.42.0, 0.43.1,
0.44.0, 0.45.0 and 0.46.0 — 0.38.0 through 0.46.0 **with 0.43.0 absent**. Read
the range as covering those ten files, not as a contiguous series: describing it
as "0.38.0 to 0.46.0" without the hole implies a version that has never existed
here.

No other package in the tree transcribes an exclusion: `cut -d/ -f3` on the same
file list returns `headroom-ai` alone.

### Upper bounds: 826 lines, 824 declarations, 262 ebuilds

```
$ grep -rn '<dev-python/' --include='*.ebuild' . | wc -l
815
$ grep -rn '<=dev-python/' --include='*.ebuild' . | wc -l
11
$ grep -rl '<dev-python/' --include='*.ebuild' . | wc -l
262
$ grep -rn '<dev-python/' --include='*.ebuild' . | grep '#'
./dev-python/serena-agent/serena-agent-2.1.0.ebuild:24:# layout. The <dev-python/mcp-2 cap below and the patch are a matched pair:
./app-admin/mcp-mesh/mcp-mesh-0.25.1-r2.ebuild:27:# below stays pinned to <dev-python/mcp-2 pending the fleet cutover, so the
```

815 plus 11 is 826 physical lines across 262 ebuilds. Two of the 815 are comments
that quote a bound rather than declare one (both shown above), so the count of
**declaration** lines is 824. The `<=` form is exactly 11 lines, all
`net-misc/flexget`, all `<=dev-python/guessit-2.0.4[${PYTHON_USEDEP}]` at line 41
(line 48 in `flexget-9999.ebuild`):

```
$ grep -rn '<=dev-python/' --include='*.ebuild' . | cut -d/ -f2 | sort | uniq -c
     11 net-misc
```

The union of files carrying either form is also 262, so the eleven `<=` files are
already inside the 262 and are not an extra population.

### Comment coverage is not a usable signal

Counting a *line-anchored* explanatory comment — a line beginning with optional
whitespace then `#` that names `upstream`, anywhere in the file — the number of
bound-carrying ebuilds with no such comment is:

```
$ for f in $(grep -rl '<dev-python/' --include='*.ebuild' .); do
    grep -qiE '^[[:space:]]*#.*upstream' "$f" || n=$((n+1)); done; echo $n
145
```

Dropping the line anchor — the same case-insensitive token on *any* line of the
file — gives a different number, as expected:

```
$ for f in $(grep -rl '<dev-python/' --include='*.ebuild' .); do
    grep -qi 'upstream' "$f" || n=$((n+1)); done; echo $n
138
```

A stricter and more interesting measurement anchors the comment *to the bound
line itself* — same line, or the line immediately preceding it:

```
$ grep -rlzP '(?m)^[[:space:]]*#[^\n]*\n[^\n]*<dev-python/' --include='*.ebuild' . | wc -l
2
$ grep -rn -B1 '<dev-python/' --include='*.ebuild' . | grep -cE '^[^:]*-[0-9]+-[[:space:]]*#'
2
```

Two files, and they are the same two whose comments quote a bound
(`serena-agent-2.1.0.ebuild`, `mcp-mesh-0.25.1-r2.ebuild`). No `dev-python`
upper-bound atom in the tree carries a trailing comment: `grep -rl '<dev-python/.*#'`
returns 0 files. That is the design input, not trivia: a disposition cannot be
inferred from a comment beside a bound, because beside a bound there is almost
never a comment. It has to be recorded in a file the scan can read.

An earlier session recorded **144** for the line-anchored figure. This session
measures 145 with the pattern above; the earlier run's exact pattern was not
preserved, so which pattern produced 144 cannot be stated, and the one-file delta
is left unattributed rather than explained.

### Extras mentions: 53, 63, 65 lines, 52 files

These are *prose-mention* counts, not the scan's finding count: they measure
where ebuild text talks about extras, which is the population in which a
disposition may already be recorded.

```
$ grep -rlw 'extras' --include='*.ebuild' . | wc -l
53
$ grep -rlwi 'extras' --include='*.ebuild' . | wc -l
63
$ grep -rnw 'extras' --include='*.ebuild' . | wc -l
66
$ grep -rnE '^[[:space:]]*#.*extras' --include='*.ebuild' . | wc -l
65
$ grep -rlE '^[[:space:]]*#.*extras' --include='*.ebuild' . | wc -l
52
```

The 53 figure is the case-sensitive word-boundary **file** count; the
comment-only form gives 52 files and 65 lines. 63 is the case-insensitive
word-boundary file count. A previous run also recorded 54 for a
comment-quoting form; 54 is not reproducible under any of the patterns above and
is excluded.

### Excluded figures

- **104** — extras figure from an earlier run: not reproducible under any
  pattern tried here. Excluded.
- **42** — an extras figure from an earlier run: not reproducible as an extras
  count, and it is the `dev-python/orjson` exposure count, a different quantity
  (`grep -rl 'dev-python/orjson' --include='*.ebuild' . | wc -l` → 42). Excluded
  from this document rather than reused.
- **54** — see above. Excluded.

## Extras: five dispositions the scan cannot verify

An upstream extra can be handled correctly in at least five different ways. Each
one is invisible to a diff over RDEPEND, so the scan can only require that a
disposition is recorded — never that it is right.

| Strategy | Worked example | Where |
|---|---|---|
| Folded in unconditionally | the `[client,server]` extras are installed for every user: no flag, no separate atom | `dev-python/fastmcp/fastmcp-4.1.3.ebuild:27` |
| Satisfied by an explicit atom | `botocore[crt]` becomes `dev-python/botocore` plus `dev-python/awscrt` | `dev-util/mcp-proxy-for-aws/mcp-proxy-for-aws-2.0.1.ebuild:23-28` |
| Satisfied by an explicit atom | `google-auth[requests]` becomes an explicit `dev-python/requests` RDEPEND | `dev-python/google-genai/google-genai-3.4.0.ebuild:39` |
| Mapped to IUSE flags named after the extras | `IUSE="confidence full langchain"`, with a PyPI-backed test asserting each flag is an upstream extra | `dev-python/gepa/gepa-0.1.4.ebuild:17,23`; `scripts/tests/test_gepa_ebuild.py:118` |
| Deliberately not packaged, recorded in an elog | the `gcf` extra (`gcf-python[fastmcp]`) is absent from this overlay and ::gentoo, so `RESTRICT="test"` and an elog say so | `dev-util/pfsense-mcp-server/pfsense-mcp-server-1.1.0-r1.ebuild:28,74-75` |
| Merely quoted in a comment | `httpx[http2]>=0.24.0 (proxy extra)` named in an `# Upstream pyproject.toml` comment, with nothing installed for it | `dev-python/headroom-ai/headroom-ai-0.46.0.ebuild:42` |

Two of these are correct, one is a deliberate omission, one is a flag mapping and
one is a comment that installs nothing. A scan that judged correctness would have
to encode Gentoo packaging policy for each; a scan that requires a record keeps
the judgement with the maintainer and still makes the silence impossible.

## Existing guards, and the limit of each

| Guard | What it actually checks | Its limit |
|---|---|---|
| `scripts/audit_pep517_backend_drift.py` | `build-backend` in the tarball's `pyproject.toml` (`:79`) against the ebuild's `DISTUTILS_USE_PEP517` (`:84`) | build backend only; it never reads `[project] dependencies` |
| `scripts/tests/test_hermes_evolution_ebuild.py` | every core dependency **name** appears in RDEPEND (`:137` captures `"([a-z0-9_-]+)`, `:140` asserts substring presence) | presence only, and the operator is discarded at the regex; it also needs network (raw GitHub) |
| `scripts/tests/test_mcp_pin.py` | a hand-maintained package list must carry a hand-written `<2` bound on `dev-python/mcp`, plus a `<4.x` fastmcp bound | the bound is written in the test, not read from upstream; one boundary value per guard |
| `scripts/tests/test_mcp_proxy_for_aws_ebuild.py` | the literal string `<dev-python/fastmcp-3.5` is present in the ebuild (`:134`) | one hard-coded bound string, one ebuild, no upstream comparison |

**No script in this overlay diffs an operator set.** Each guard above either
ignores operators entirely (hermes, PEP517) or asserts a bound a human typed
(`test_mcp_pin`, `test_mcp_proxy_for_aws`). None reads an upstream requirement
specifier and compares it to the atom the ebuild declares. `cleanup scan`'s
`rdepend-mismatch` cannot close the gap either: at `cleanup.py:729-734` it
compares bare names, so a missing `!=` and a missing `<` are outside its finding
vocabulary. That is the gap this change fills.

## Design

Offline. The scan reads the ebuild's `Manifest` to learn the distfile name, opens
the matching tarball from `--distdir` (default `/usr/portage-distfiles`), and
parses `pyproject.toml` out of the archive in memory. It never fetches, never
resolves and never shells out to `ebuild`. This host had 2,485 files in
`/usr/portage-distfiles` on 2026-12-13 (`ls /usr/portage-distfiles | wc -l`), so
coverage is real; an ebuild whose distfile is absent is reported as skipped with
a reason, never silently passed.

Three finding classes, ratcheted separately:

| Class | Fires when |
|---|---|
| `dropped-exclusion` | upstream declares `!=<version>` for a package and the ebuild's RDEPEND carries no `!=` atom for that package |
| `dropped-or-flattened-upper-bound` | upstream declares `<` or `<=` and the ebuild carries neither an upper bound nor an exclusion for that package locality |
| `extras-undispositioned` | upstream declares an extra for which the ebuild has no disposition record |

Ratchet. One committed baseline file per class under
`scripts/tests/specifier_drift_baseline/`, sorted and duplicate-free, regenerated
only by `--write-baseline`, with a stale-entry test per class. The model is
`scripts/tests/patch_files_known_broken.txt` and
`scripts/tests/prepare_known_broken.txt`: a ratchet is green on the pre-existing
population and red on new breakage, because a permanently red gate gets disabled.
`SPECIFIER_DRIFT_STRICT=1` ignores the baselines and reports everything,
mirroring `PATCH_FILES_STRICT=1` and `PREPARE_STRICT=1`.

Dispositions. Extras are covered by a committed record file with the five
strategies above enumerated as `folded`, `explicit-atom`, `use-flag`,
`not-packaged` and `quoted-only`, each carrying the evidence location. An
unknown strategy fails the run loudly rather than counting as a record.

## Non-goals

- **It validates that a disposition is RECORDED, not that it is correct.** A
  wrong-but-recorded decision passes the scan. That is the intended scope: the
  scan removes the silence, the maintainer keeps the judgement.
- It does not edit an ebuild, and it does not clear its own findings.
- It does not resolve or install anything, and it is not a resolver check.
- It does not replace `cleanup scan` or any of the four guards above, and it must
  not duplicate their assertions.
- `python_version` markers are read but not diffed in this iteration; the three
  classes above do not depend on marker evaluation.
