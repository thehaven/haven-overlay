"""Guard: every ``PATCHES=`` entry must name a file that exists in ``files/``.

An ebuild whose ``PATCHES`` array points at a patch file that is not in the
package's ``files/`` directory cannot build, but nothing in the overlay
notices: the failure only appears in ``src_prepare`` at emerge time, long
after the commit that introduced it.  ``dev-util/opencode2-2.3.2``,
``-2.4.1`` and ``-2.4.2`` are the worked example -- each carries versioned
patch names (``${FILESDIR}/opencode2-<PV>-*.patch``) that were never added
when the ebuild was bumped, so all three are unbuildable today.

This test is deliberately offline and cheap: it reads ebuild text only, never
touches ``Manifest``/distfiles, and never shells out to emerge.  It resolves
``PATCHES`` entries the way Portage does (``${FILESDIR}``, ``${PN}``, ``${P}``,
``${PV}``, ``${PF}``, ``${CATEGORY}`` and friends) and fails naming the ebuild
and the path that does not exist.  An entry using a variable that cannot be
resolved offline is itself a finding, not a skip.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pytest

OVERLAY_ROOT = Path(__file__).resolve().parent.parent.parent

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
            ebuild_name, entry.line, entry.raw, f"unresolved variable(s): {names}"
        )
    if "$(" in expanded or "`" in expanded or "$" in expanded:
        return Violation(
            ebuild_name,
            entry.line,
            entry.raw,
            f"unsupported shell expansion: {expanded}",
        )

    candidate = Path(expanded)
    if candidate.is_absolute():
        resolved = candidate
    else:
        # Bare-relative entries are resolved the way the guard is specified:
        # against the package's files/ directory.
        resolved = context.filesdir / expanded
    if not resolved.is_file():
        return Violation(
            ebuild_name, entry.line, entry.raw, f"missing patch file: {resolved}"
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


# ---------------------------------------------------------------------------
# The guard itself.
# ---------------------------------------------------------------------------


def test_every_patches_entry_names_an_existing_file():
    violations, _ = collect_violations()

    broken_ebuilds = {violation.ebuild for violation in violations}
    assert not violations, (
        f"{len(violations)} PATCHES= entries across {len(broken_ebuilds)} "
        "ebuilds cannot resolve to a file in the package's files/ directory "
        "(these ebuilds cannot build):\n"
        + "\n".join(f"  {violation}" for violation in violations)
    )
