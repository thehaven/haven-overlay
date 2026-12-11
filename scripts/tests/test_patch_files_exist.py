"""Ratchet guard: every NEW ``PATCHES=`` entry must name an existing file.

An ebuild whose ``PATCHES`` array points at a patch file that is not in the
package's ``files/`` directory cannot build, but nothing in the overlay
notices: the failure only appears in ``src_prepare`` at emerge time, long
after the commit that introduced it.  ``dev-util/opencode2-2.3.2``,
``-2.4.1`` and ``-2.4.2`` were the worked example -- each carried versioned
patch names (``${FILESDIR}/opencode2-<PV>-*.patch``) that were never added
when the ebuild was bumped, so all three were unbuildable until each entry
was repointed at a patch file that does exist.

The 24 entries this guard found on 2026-12-11 were all real unbuildable
ebuilds.  Ten of them (the ``www-apps/code-server-bin`` versions) were
repaired by dropping a vestigial ``PATCHES=`` line.  Thirteen more were
repaired by repointing the ebuild at a patch file that actually exists: each
broken entry named a ``${PV}``-bound file that had never been created, while
an earlier or unversioned file with the same content applied cleanly.  That
was proved by running ``eapply`` over the real distfile, not by inspection.
One entry remains: ``app-benchmarks/wrk-4.2.0`` references
``wrk-4.2.0-r1-makefile.patch``, and the ``wrk-4.1.0`` patch it was copied
from no longer applies to 4.2.0 (1 of its 4 Makefile hunks fails), so it
needs a freshly rebased patch rather than a rename.  A gate that is
permanently red is a gate that gets ignored or disabled, so the guard
ratchets instead: the known-broken entries live in
``patch_files_known_broken.txt`` next to this file, and the guard fails only
on entries that are NOT in that baseline.  A second test fails when a
baseline line no longer reproduces, so the baseline cannot rot; a third test
keeps the file sorted and duplicate-free.

Updating the baseline (both steps need no distfile, network or emerge):

1. Fixed an entry?  The stale-entry test names the exact line(s) to delete.
2. Knowingly accepting a new pre-existing entry?  Regenerate the file with
   ``python3 scripts/tests/test_patch_files_exist.py --write-baseline`` and
   review the diff like code.

Set ``PATCH_FILES_STRICT=1`` to ignore the baseline entirely and fail on
every unresolved entry (useful when auditing the full list).

This test reads ebuild text only: no ``Manifest`` access, no distfiles, no
``emerge``.  It resolves ``PATCHES`` entries the way Portage does
(``${FILESDIR}``, ``${PN}``, ``${P}``, ``${PV}``, ``${PF}``, ``${CATEGORY}``
and friends).  An entry using a variable that cannot be resolved offline is
itself a finding, not a skip.
"""

from __future__ import annotations

import argparse
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pytest

OVERLAY_ROOT = Path(__file__).resolve().parent.parent.parent
BASELINE_PATH = Path(__file__).resolve().parent / "patch_files_known_broken.txt"
STRICT_ENV_VAR = "PATCH_FILES_STRICT"

# Top-level directories that are not part of the package tree.
SKIP_TOP_LEVEL = frozenset({"metadata"})

# ``PATCHES=`` / ``PATCHES+=`` at any indentation (assignments inside
# ``if use ...`` blocks are still checked).  The leading ``#`` comment form
# seen in some ebuilds never matches because the line must start with the
# variable name.
_ASSIGNMENT_RE = re.compile(r"^[ \t]*PATCHES(?P<append>\+)?=", re.MULTILINE)

# ``${VAR}`` and bare ``$VAR`` references.
_VARIABLE_RE = re.compile(
    r"\$(?:\{(?P<braced>[A-Za-z_][A-Za-z0-9_]*)\}" r"|(?P<bare>[A-Za-z_][A-Za-z0-9_]*))"
)

# ``<PN>-<PVR>.ebuild``: the version always starts with a digit and the only
# hyphen it may contain is the ``-rN`` revision suffix.
_EBUILD_NAME_RE = re.compile(r"^(?P<pn>.+?)-(?P<pvr>[0-9][^-]*(?:-r[0-9]+)?)\.ebuild$")


@dataclass(frozen=True)
class PatchEntry:
    """One resolved word from a ``PATCHES`` assignment."""

    line: int
    raw: str
    form: str  # "array" or "scalar"


@dataclass(frozen=True)
class EbuildContext:
    """Portage variables needed to resolve a ``PATCHES`` entry."""

    path: Path
    category: str
    pn: str
    pv: str
    pr: str
    pvr: str

    @property
    def filesdir(self) -> Path:
        return self.path.parent / "files"

    @property
    def p(self) -> str:
        return f"{self.pn}-{self.pv}"

    @property
    def pf(self) -> str:
        return f"{self.pn}-{self.pvr}"

    def variables(self) -> dict[str, str]:
        return {
            "FILESDIR": str(self.filesdir),
            "CATEGORY": self.category,
            "PN": self.pn,
            "PV": self.pv,
            "PR": self.pr,
            "PVR": self.pvr,
            "P": self.p,
            "PF": self.pf,
        }


@dataclass(frozen=True)
class Violation:
    """A ``PATCHES`` entry that cannot resolve to an existing patch file."""

    ebuild: str
    line: int
    entry: str
    reason: str
    detail: str  # canonical baseline suffix: resolved path or raw entry

    @property
    def baseline_key(self) -> str:
        """Stable identity used by the ratchet (no line numbers, root-relative)."""
        return f"{self.ebuild}: {self.detail}"

    def __str__(self) -> str:
        return f"{self.ebuild}:{self.line}: {self.reason} [entry: {self.entry}]"


def _scan_value(text: str, pos: int) -> tuple[list[str], str]:
    """Scan the bash word list that follows a ``PATCHES=`` assignment.

    Handles the shapes real ebuilds use: a single-line array, a multi-line
    array with comments, quote-adjacent expansions such as
    ``"${FILESDIR}"/${PN}-x.patch``, and the multi-line quoted-string form
    where adjacent quoted segments span newlines.  Returns the words with
    quotes and comments removed, plus the form (``array`` or ``scalar``).
    """
    i = pos
    length = len(text)
    while i < length and text[i] in " \t":
        i += 1

    form = "array" if i < length and text[i] == "(" else "scalar"
    if form == "array":
        i += 1

    words: list[str] = []
    word: list[str] = []
    in_word = False
    quote = ""
    depth = 1 if form == "array" else 0

    while i < length:
        char = text[i]
        if quote:
            if char == quote:
                quote = ""
            else:
                word.append(char)
            i += 1
            continue
        if char in "\"'":
            quote = char
            in_word = True
            i += 1
            continue
        if form == "array":
            if char == "(":
                depth += 1
                i += 1
                continue
            if char == ")":
                depth -= 1
                if depth == 0:
                    if in_word:
                        words.append("".join(word))
                    return words, form
                i += 1
                continue
        if char == "#" and not in_word:
            newline = text.find("\n", i)
            i = length if newline == -1 else newline + 1
            if form == "scalar":
                # A comment ends a scalar assignment; only an array continues.
                return words, form
            continue
        if char.isspace():
            if in_word:
                words.append("".join(word))
                word = []
                in_word = False
            i += 1
            if form == "scalar" and char == "\n":
                # A scalar assignment ends at the newline unless the next
                # non-blank character opens another quoted segment.
                j = i
                while j < length and text[j] in " \t\r\n":
                    j += 1
                if j < length and text[j] in "\"'":
                    i = j
                    continue
                return words, form
            continue
        if form == "scalar" and char in ";|&":
            if in_word:
                words.append("".join(word))
            return words, form
        word.append(char)
        in_word = True
        i += 1

    if in_word:
        words.append("".join(word))
    return words, form


def parse_patches(text: str) -> list[PatchEntry]:
    """Return every word assigned to ``PATCHES`` in an ebuild's text."""
    entries: list[PatchEntry] = []
    for match in _ASSIGNMENT_RE.finditer(text):
        line = text.count("\n", 0, match.start()) + 1
        words, form = _scan_value(text, match.end())
        if form == "scalar":
            # Portage word-splits a string-valued PATCHES, including quoted
            # newlines such as openvswitch's multi-line form.
            words = [part for word in words for part in word.split()]
        entries.extend(
            PatchEntry(line=line, raw=word, form=form) for word in words if word
        )
    return entries


def build_context(ebuild: Path) -> EbuildContext:
    """Derive the Portage variables for one ebuild path."""
    pn = ebuild.parent.name
    category = ebuild.parent.parent.name
    name_match = _EBUILD_NAME_RE.match(ebuild.name)
    pvr = name_match.group("pvr") if name_match else ""
    pv, revision_sep, revision = pvr.partition("-r")
    return EbuildContext(
        path=ebuild,
        category=category,
        pn=pn,
        pv=pv,
        pr=f"r{revision}" if revision_sep else "",
        pvr=pvr,
    )


def expand_entry(raw: str, variables: dict[str, str]) -> tuple[str, list[str]]:
    """Expand Portage variables in one entry; return unknowns separately."""
    missing: list[str] = []

    def replace(match: re.Match[str]) -> str:
        name = match.group("braced") or match.group("bare")
        if name in variables:
            return variables[name]
        missing.append(name)
        return match.group(0)

    return _VARIABLE_RE.sub(replace, raw), missing


def _display(path: Path) -> str:
    try:
        return str(path.relative_to(OVERLAY_ROOT))
    except ValueError:
        return str(path)


def iter_ebuilds(root: Path = OVERLAY_ROOT):
    """Yield every ebuild, skipping dot-directories and ``metadata/``."""
    for path in sorted(root.rglob("*.ebuild")):
        parts = path.relative_to(root).parts
        if any(part.startswith(".") for part in parts):
            continue
        if parts[0] in SKIP_TOP_LEVEL:
            continue
        yield path


def check_entry(
    context: EbuildContext, entry: PatchEntry, ebuild_name: str
) -> Violation | None:
    """Resolve one entry the way Portage would; return a finding if it fails."""
    expanded, unknown = expand_entry(entry.raw, context.variables())

    if unknown:
        names = ", ".join(f"${{{name}}}" for name in sorted(set(unknown)))
        return Violation(
            ebuild_name,
            entry.line,
            entry.raw,
            f"unresolved variable(s): {names}",
            entry.raw,
        )
    if "$(" in expanded or "`" in expanded or "$" in expanded:
        return Violation(
            ebuild_name,
            entry.line,
            entry.raw,
            f"unsupported shell expansion: {expanded}",
            entry.raw,
        )

    candidate = Path(expanded)
    if candidate.is_absolute():
        resolved = candidate
    else:
        # Bare-relative entries are resolved the way the guard is specified:
        # against the package's files/ directory.
        resolved = context.filesdir / expanded
    if not resolved.is_file():
        missing = _display(resolved)
        return Violation(
            ebuild_name,
            entry.line,
            entry.raw,
            f"missing patch file: {missing}",
            missing,
        )
    return None


def collect_violations(root: Path = OVERLAY_ROOT) -> tuple[list[Violation], int]:
    """Check every ebuild's ``PATCHES`` entries; return findings and scan count."""
    violations: list[Violation] = []
    scanned = 0

    for ebuild in iter_ebuilds(root):
        text = ebuild.read_text(errors="ignore")
        entries = parse_patches(text)
        if not entries:
            continue
        scanned += 1
        context = build_context(ebuild)
        ebuild_name = _display(ebuild)

        for entry in entries:
            violation = check_entry(context, entry, ebuild_name)
            if violation is not None:
                violations.append(violation)

    return violations, scanned


def baseline_lines(violations: list[Violation]) -> list[str]:
    """Canonical baseline lines for a set of findings (sorted, deduplicated)."""
    return sorted({violation.baseline_key for violation in violations})


def load_baseline(path: Path = BASELINE_PATH) -> list[str]:
    """Read the committed baseline; a missing file reads as an empty baseline."""
    if not path.is_file():
        return []
    return path.read_text().splitlines()


def strict_mode() -> bool:
    """``PATCH_FILES_STRICT=1`` ignores the baseline and fails on everything."""
    return os.environ.get(STRICT_ENV_VAR) == "1"


def new_violations(violations: list[Violation], baseline: list[str]) -> list[Violation]:
    """Findings that are not covered by the baseline (the ratchet's delta)."""
    known = set(baseline)
    return [
        violation for violation in violations if violation.baseline_key not in known
    ]


def stale_baseline_lines(violations: list[Violation], baseline: list[str]) -> list[str]:
    """Baseline lines that no longer reproduce and must be deleted."""
    reproduced = {violation.baseline_key for violation in violations}
    return [line for line in baseline if line not in reproduced]


def write_baseline(path: Path = BASELINE_PATH) -> tuple[list[str], int]:
    """Regenerate the baseline from the current tree (``--write-baseline``)."""
    violations, scanned = collect_violations()
    lines = baseline_lines(violations)
    path.write_text("\n".join(lines) + ("\n" if lines else ""))
    return lines, scanned


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--write-baseline",
        action="store_true",
        help="rewrite patch_files_known_broken.txt from the current tree",
    )
    args = parser.parse_args(argv)
    if not args.write_baseline:
        parser.error("nothing to do; pass --write-baseline")
    lines, scanned = write_baseline()
    print(
        f"scanned {scanned} ebuilds with PATCHES entries; wrote "
        f"{len(lines)} entries to {_display(BASELINE_PATH)}"
    )
    return 0


# ---------------------------------------------------------------------------
# Parser shape coverage: these fail if the parser regresses to only handling
# the single-line array form (the failure mode this guard exists to prevent).
# ---------------------------------------------------------------------------

SHAPE_CASES = [
    (
        "single_line_array",
        'PATCHES=( "${FILESDIR}/a.patch" )\n',
        ["${FILESDIR}/a.patch"],
    ),
    (
        "multi_line_array_with_comments",
        (
            "PATCHES=(\n"
            '\t"${FILESDIR}/${PN}-b.patch"\n'
            "\t# a comment that must be ignored\n"
            '\t"${FILESDIR}"/${PN}-c.patch\n'
            ")\n"
        ),
        ["${FILESDIR}/${PN}-b.patch", "${FILESDIR}/${PN}-c.patch"],
    ),
    (
        "inline_scalar",
        'PATCHES="${FILESDIR}/d.patch"\n',
        ["${FILESDIR}/d.patch"],
    ),
    (
        "multi_line_scalar_adjacent_quotes",
        ('PATCHES="\n' '\t"${FILESDIR}/e.patch"\n' '"\n'),
        ["${FILESDIR}/e.patch"],
    ),
    (
        "multi_line_scalar_two_entries",
        ('PATCHES="\n' "\t${FILESDIR}/f.patch\n" "\t${FILESDIR}/g.patch\n" '"\n'),
        ["${FILESDIR}/f.patch", "${FILESDIR}/g.patch"],
    ),
    (
        "bare_relative",
        'PATCHES=( "h.patch" "${FILESDIR}/i.patch" )\n',
        ["h.patch", "${FILESDIR}/i.patch"],
    ),
    (
        "conditional_append",
        ("if use foo; then\n" '\tPATCHES+=( "${FILESDIR}/j.patch" )\n' "fi\n"),
        ["${FILESDIR}/j.patch"],
    ),
    (
        "empty_array",
        "PATCHES=()\n",
        [],
    ),
    (
        "no_assignment",
        '# PATCHES=( "${FILESDIR}/commented.patch" )\n',
        [],
    ),
    (
        "comment_mentioning_patches",
        ("# PATCHES rewrites imports\n" 'PATCHES=( "${FILESDIR}/k.patch" )\n'),
        ["${FILESDIR}/k.patch"],
    ),
    (
        "scalar_with_trailing_comment",
        (
            'PATCHES="${FILESDIR}/l.patch" # not another entry\n'
            'FOO="${FILESDIR}/not-a-patch.patch"\n'
        ),
        ["${FILESDIR}/l.patch"],
    ),
]


@pytest.mark.parametrize(
    ("name", "text", "expected"),
    SHAPE_CASES,
    ids=[case[0] for case in SHAPE_CASES],
)
def test_parser_handles_every_patches_shape(name, text, expected):
    assert [entry.raw for entry in parse_patches(text)] == expected, name


def test_context_expands_portage_variables():
    ebuild = OVERLAY_ROOT / "dev-util" / "opencode2" / "opencode2-2.5.1.ebuild"
    context = build_context(ebuild)
    variables = context.variables()

    assert context.pn == "opencode2"
    assert context.category == "dev-util"
    assert context.pv == "2.5.1"
    assert context.pr == ""
    assert variables["P"] == "opencode2-2.5.1"
    assert variables["PF"] == "opencode2-2.5.1"
    assert variables["FILESDIR"] == str(
        OVERLAY_ROOT / "dev-util" / "opencode2" / "files"
    )


def test_context_handles_revision_suffix():
    ebuild = OVERLAY_ROOT / "app-benchmarks" / "wrk" / "wrk-4.1.0-r2.ebuild"
    context = build_context(ebuild)

    assert context.pn == "wrk"
    assert context.pv == "4.1.0"
    assert context.pr == "r2"
    assert context.pvr == "4.1.0-r2"
    assert context.variables()["P"] == "wrk-4.1.0"
    assert context.variables()["PF"] == "wrk-4.1.0-r2"


def test_scan_reaches_the_whole_overlay():
    """Guard against a broken walker silently checking nothing."""
    ebuilds = list(iter_ebuilds())
    _, scanned = collect_violations()

    assert len(ebuilds) > 1000, f"only found {len(ebuilds)} ebuilds"
    assert scanned > 50, f"only {scanned} ebuilds declared PATCHES entries"


def test_entry_findings_are_directly_testable():
    """The unresolved/missing/unsupported paths are findings, not skips."""
    context = build_context(
        OVERLAY_ROOT / "dev-util" / "opencode2" / "opencode2-2.5.1.ebuild"
    )

    existing = PatchEntry(
        line=1, raw="${FILESDIR}/${PN}-system-node-modules-source.patch", form="array"
    )
    assert check_entry(context, existing, "existing") is None

    unresolved = PatchEntry(line=1, raw="${MYSTERY_VAR}/x.patch", form="array")
    unresolved_finding = check_entry(context, unresolved, "unresolved")
    assert unresolved_finding is not None
    assert "unresolved variable(s): ${MYSTERY_VAR}" in unresolved_finding.reason

    missing = PatchEntry(line=1, raw="${FILESDIR}/${PN}-no-such.patch", form="array")
    missing_finding = check_entry(context, missing, "missing")
    assert missing_finding is not None
    assert missing_finding.reason.startswith("missing patch file: ")

    command = PatchEntry(line=1, raw="$(printf x).patch", form="array")
    command_finding = check_entry(context, command, "command")
    assert command_finding is not None
    assert "unsupported shell expansion" in command_finding.reason


def test_baseline_key_is_stable_and_root_relative():
    context = build_context(
        OVERLAY_ROOT / "dev-util" / "opencode2" / "opencode2-2.3.2.ebuild"
    )
    entry = PatchEntry(
        line=54,
        raw="${FILESDIR}/opencode2-2.3.2-system-node-modules-source.patch",
        form="array",
    )
    violation = check_entry(context, entry, "dev-util/opencode2/opencode2-2.3.2.ebuild")

    assert violation is not None
    assert violation.baseline_key == (
        "dev-util/opencode2/opencode2-2.3.2.ebuild: "
        "dev-util/opencode2/files/opencode2-2.3.2-system-node-modules-source.patch"
    )


def test_ratchet_comparison_reports_only_the_delta():
    known = Violation(
        "a/a-1.ebuild", 1, "x", "missing patch file: a/files/x.patch", "a/files/x.patch"
    )
    fresh = Violation(
        "b/b-1.ebuild", 2, "y", "missing patch file: b/files/y.patch", "b/files/y.patch"
    )

    assert new_violations([known, fresh], [known.baseline_key]) == [fresh]
    assert stale_baseline_lines(
        [known], [known.baseline_key, "c/c-1.ebuild: c/files/z.patch"]
    ) == ["c/c-1.ebuild: c/files/z.patch"]


# ---------------------------------------------------------------------------
# The ratchet.
# ---------------------------------------------------------------------------


def test_baseline_file_is_sorted_and_unique():
    assert BASELINE_PATH.is_file(), (
        f"missing baseline {_display(BASELINE_PATH)}; generate it with:\n"
        f"  python3 {_display(Path(__file__))} --write-baseline"
    )
    lines = load_baseline()
    assert lines, f"{_display(BASELINE_PATH)} is empty"

    duplicates = sorted(line for line, count in Counter(lines).items() if count > 1)
    assert (
        not duplicates
    ), f"duplicate line(s) in {_display(BASELINE_PATH)}:\n" + "\n".join(
        f"  {line}" for line in duplicates
    )
    # Codepoint order, not locale collation: the generator sorts the same way,
    # so this is deterministic across hosts (``sort -c`` under en_GB.utf8
    # disagrees on punctuation).
    assert lines == sorted(lines), (
        f"{_display(BASELINE_PATH)} is not sorted; regenerate it with:\n"
        f"  python3 {_display(Path(__file__))} --write-baseline"
    )


def test_no_new_unresolved_patches():
    """Fail only on entries that are not in the committed baseline."""
    violations, _ = collect_violations()

    if strict_mode():
        assert not violations, (
            f"{STRICT_ENV_VAR}=1: {len(violations)} unresolved PATCHES= entries "
            "(baseline ignored):\n"
            + "\n".join(f"  {violation}" for violation in violations)
        )
        return

    baseline = load_baseline()
    new = new_violations(violations, baseline)
    assert not new, (
        f"{len(new)} NEW unresolved PATCHES= entries (not in "
        f"{_display(BASELINE_PATH)}):\n"
        + "\n".join(f"  {violation}" for violation in new)
        + "\n\nFix each entry. If it is pre-existing breakage owned by another "
        "change, accept it explicitly and regenerate the baseline with:\n"
        f"  python3 {_display(Path(__file__))} --write-baseline"
    )


def test_baseline_entries_still_reproduce():
    """Fail when a baseline line no longer reproduces, so the baseline cannot rot."""
    if strict_mode():
        pytest.skip(f"{STRICT_ENV_VAR}=1 ignores the baseline")

    violations, _ = collect_violations()
    stale = stale_baseline_lines(violations, load_baseline())
    assert not stale, (
        f"{len(stale)} baseline line(s) no longer reproduce; delete these "
        f"line(s) from {_display(BASELINE_PATH)}:\n"
        + "\n".join(f"  {line}" for line in stale)
    )


if __name__ == "__main__":
    raise SystemExit(main())
