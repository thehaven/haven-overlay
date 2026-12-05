#!/usr/bin/env python3
"""Render and verify book-doctor's Gentoo ``RDEPEND`` block (CLIPKG-01).

Two subcommands:

``render``
    Read the runtime dependency set from ``pyproject.toml``
    (``[project].dependencies``) or from a wheel ``METADATA`` file and emit the
    ``dev-python`` atoms that belong in the ebuild's ``python_gen_cond_dep``
    block.

``check``
    Read the same dependency set plus the ebuild's evaluated ``RDEPEND`` text
    and exit non-zero when a runtime dependency has no atom, when an atom's
    version floor is weaker than the metadata's, or when an extra atom that
    does not belong in ``RDEPEND`` is present.

Only the standard library is used. The overlay ships a copy of this file at
``app-misc/book-doctor/files/ebuild_deps.py`` and the ``-r1`` ebuild runs it
from ``${FILESDIR}`` inside the Portage sandbox, where the only installed
packages are the ``RDEPEND`` atoms themselves — so even ``packaging`` may be
absent. PEP 440 minimum-version comparison is therefore implemented here.

Version and atom policies — deliberate, because both sides speak a different
dialect:

- **Only a floor satisfies a floor.** An atom must use ``>=`` (or a bare
  ``=``-pinned version) to stand in for a metadata minimum. A blocker
  (``!dev-python/…``) or an upper bound (``<``, ``<=``, ``!=``) is rejected
  rather than read as if it were a floor: a blocker recorded as a dependency
  is exactly the fail-open this checker exists to prevent.
- **Gentoo version suffixes are translated, never guessed.** A Gentoo
  revision (``-r1``) carries no ordering and is dropped before comparison and
  treated as part of the atom, not of the package name. A patch level
  (``_p1``, ``_p20260721``) is the PEP 440 post-release it stands for
  (``.post1``); ``_alpha``/``_beta``/``_pre``/``_rc`` become the corresponding
  pre-release markers. A version that is still unparseable afterwards is
  reported as a controlled problem, never as a traceback.
- **``render`` only emits floors.** A metadata constraint that is not a
  minimum (``<=``, ``==``, ``~=``, ``!=``, ``===``) cannot be rendered as a
  ``>=`` atom, so ``render`` fails with exit code 2 instead of writing an
  atom that means something else.
- **An empty source is an error.** A dependency set with no runtime entries
  exits 2 naming the file, so an empty ``[project].dependencies`` or a
  metadata file carrying only extra-gated entries cannot report success.

Exit codes: ``0`` pass, ``1`` check failure, ``2`` usage or input error.

Usage inside the ebuild (task 3.3 of ``fix-bookdoctor-runtime-dependencies``)::

    printf '%s\\n' "${RDEPEND}" > "${T}/rdepend.txt"
    "${EPYTHON}" "${FILESDIR}/ebuild_deps.py" check \\
        --pyproject "${S}/pyproject.toml" \\
        --rdepend "${T}/rdepend.txt"
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

__all__ = ["main"]

USEDEP_SUFFIX = "[${PYTHON_USEDEP}]"
OVERLAY_CATEGORY = "dev-python/"

#: Separators PEP 503 collapses when normalising a distribution name.
_NAME_SEPARATORS = re.compile(r"[-_.]+")

#: ``[${PYTHON_USEDEP}]`` and the expanded ``[python_targets_…]`` form. A
#: USE-dependency suffix never spans a line, so the class excludes newlines —
#: otherwise one unterminated bracket would swallow the atom on the next line.
_USE_DEPENDENCY = re.compile(r"\[[^\]\n]*\]")

#: ``extra == 'dev'`` / ``extra == "dev"`` in a requirement's environment marker.
_EXTRA_MARKER = re.compile(r"""extra\s*==\s*['"](?P<extra>[^'"]+)['"]""")


# --------------------------------------------------------------------------- #
# PEP 440 versions — implemented locally so the checker has no dependencies
# --------------------------------------------------------------------------- #

_PRE_RANK = {"a": 0, "alpha": 0, "b": 1, "beta": 1, "c": 2, "pre": 2, "preview": 2, "rc": 2}

_VERSION_RE = re.compile(
    r"""
    ^
    (?:(?P<epoch>\d+)!)?
    (?P<release>\d+(?:\.\d+)*)
    (?:[-_.]?(?P<pre_label>a|b|c|rc|alpha|beta|pre|preview)[-_.]?(?P<pre_number>\d+)?)?
    (?:
        (?:-(?P<post_implicit>\d+))
        |
        (?:[-_.]?(?P<post_label>post|rev|r)[-_.]?(?P<post_number>\d+)?)
    )?
    (?:[-_.]?(?P<dev_label>dev)[-_.]?(?P<dev_number>\d+)?)?
    (?:\+(?P<local>[A-Za-z0-9]+(?:[-_.][A-Za-z0-9]+)*))?
    $
    """,
    re.VERBOSE | re.IGNORECASE,
)


@dataclass(frozen=True)
class _ParsedVersion:
    """The PEP 440 components that decide ordering."""

    epoch: int
    release: tuple[int, ...]
    pre: tuple[int, int, int]
    post: tuple[int, int]
    dev: tuple[int, int]
    local: tuple[int, Any]

    @property
    def key(self) -> tuple[Any, ...]:
        """A directly comparable sort key (trailing release zeros are equal)."""
        release = self.release
        while len(release) > 1 and release[-1] == 0:
            release = release[:-1]
        return (self.epoch, release, self.pre, self.post, self.dev, self.local)


def _local_key(local: str) -> tuple[int, Any]:
    parts = [part for part in re.split(r"[-_.]", local) if part]
    return (1, tuple((0, int(part)) if part.isdigit() else (1, part.lower()) for part in parts))


#: A Gentoo revision suffix (``-r1``). It orders nothing and is dropped.
_GENTOO_REVISION = re.compile(r"-r\d+$")

#: A Gentoo version suffix (``_p1``, ``_rc1``, …). PEP 440 spells these
#: differently, so each is translated rather than discarded.
_GENTOO_SUFFIX = re.compile(r"_(?P<label>alpha|beta|pre|rc|p)(?P<number>\d*)")

_GENTOO_PRE_LABELS = {"alpha": "a", "beta": "b", "pre": "pre", "rc": "rc"}


def _translate_gentoo_suffix(match: re.Match[str]) -> str:
    label = match.group("label").lower()
    number = match.group("number") or "0"
    if label == "p":
        # Gentoo patch levels are patches applied on top of the upstream
        # release: a post-release in PEP 440 terms.
        return f".post{number}"
    return f"{_GENTOO_PRE_LABELS[label]}{number}"


def normalise_gentoo_version(text: str) -> str:
    """Translate Gentoo version syntax into the PEP 440 form comparisons use.

    ``5.7_p1`` becomes ``5.7.post1`` and ``0.1.14_p20260721-r0`` becomes
    ``0.1.14.post20260721``. The translation is mechanical, so an unsupported
    dialect still raises from :func:`_parse_version` and is reported as a
    controlled problem by :func:`check`.
    """
    without_revision = _GENTOO_REVISION.sub("", text.strip())
    return _GENTOO_SUFFIX.sub(_translate_gentoo_suffix, without_revision)


def _parse_version(text: str) -> _ParsedVersion:
    match = _VERSION_RE.match(normalise_gentoo_version(text))
    if match is None:
        raise ValueError(f"not a PEP 440 version: {text!r}")
    release = tuple(int(part) for part in match.group("release").split("."))

    pre_label = (match.group("pre_label") or "").lower()
    post_implicit = match.group("post_implicit")
    post_label = (match.group("post_label") or "").lower()
    dev_label = (match.group("dev_label") or "").lower()

    if pre_label:
        pre = (0, _PRE_RANK[pre_label], int(match.group("pre_number") or 0))
    elif dev_label and not (post_implicit or post_label):
        # A dev release of a final version sorts before every pre-release.
        pre = (0, -1, 0)
    else:
        pre = (1, 0, 0)

    if post_implicit:
        post = (1, int(post_implicit))
    elif post_label:
        post = (1, int(match.group("post_number") or 0))
    else:
        post = (0, 0)

    dev = (0, int(match.group("dev_number") or 0)) if dev_label else (1, 0)

    local = match.group("local")
    local_key: tuple[int, Any] = _local_key(local) if local else (0, ())

    return _ParsedVersion(
        epoch=int(match.group("epoch") or 0),
        release=release,
        pre=pre,
        post=post,
        dev=dev,
        local=local_key,
    )


def compare_versions(left: str, right: str) -> int:
    """Return -1, 0 or 1 for ``left`` compared with ``right`` under PEP 440."""
    left_key = _parse_version(left).key
    right_key = _parse_version(right).key
    if left_key < right_key:
        return -1
    if left_key > right_key:
        return 1
    return 0


# --------------------------------------------------------------------------- #
# Requirements and Gentoo atoms
# --------------------------------------------------------------------------- #


def normalise_name(name: str) -> str:
    """PEP 503 normalisation: ``PyJWT`` -> ``pyjwt``, ``Pillow`` -> ``pillow``."""
    return _NAME_SEPARATORS.sub("-", name.strip()).lower()


@dataclass(frozen=True)
class Requirement:
    """One ``Requires-Dist`` (or ``[project].dependencies``) entry."""

    name: str
    operator: str
    version: str
    raw: str


@dataclass(frozen=True)
class Atom:
    """One parsed ``dev-python`` package atom from the ebuild's ``RDEPEND``."""

    operator: str
    package: str
    version: str
    revision: str = ""

    @property
    def name(self) -> str:
        return normalise_name(self.package)

    def describe(self) -> str:
        return f"{self.operator}{OVERLAY_CATEGORY}{self.package}-{self.version}{self.revision}"


@dataclass
class DependencySet:
    """The runtime dependencies plus the per-extra build-time dependencies."""

    runtime: list[Requirement] = field(default_factory=list)
    extras: dict[str, list[Requirement]] = field(default_factory=dict)

    def extra_owner(self, name: str) -> str | None:
        for extra, requirements in self.extras.items():
            if any(requirement.name == name for requirement in requirements):
                return extra
        return None


_REQUIREMENT_RE = re.compile(
    r"""
    ^
    (?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)
    \s*
    (?:\[(?P<extras>[^\]]*)\])?
    \s*
    (?P<operator>===|==|>=|<=|~=|!=|<|>)?
    \s*
    (?P<version>[^;,\s]*)?
    \s*
    (?:;\s*(?P<marker>.*))?
    $
    """,
    re.VERBOSE,
)

_ATOM_RE = re.compile(
    r"""
    ^
    (?P<operator>[<>=~!]+)?
    (?P<category>[A-Za-z0-9][A-Za-z0-9+_-]*/)?
    (?P<package>[A-Za-z0-9][A-Za-z0-9+._-]*?)
    (?:-(?P<version>\d[0-9A-Za-z._+]*))?
    (?P<revision>-r\d+)?
    $
    """,
    re.VERBOSE,
)

#: Operators that state a *minimum* version. Anything else — a blocker
#: (``!``), an upper bound (``<``/``<=``) or an exclusion (``!=``) — cannot
#: stand in for the floor a metadata requirement asks for.
FLOOR_OPERATORS = frozenset({"", ">=", "="})

#: Operators whose meaning survives rendering into a ``>=dev-python/…`` atom.
RENDERABLE_OPERATORS = frozenset({"", ">="})


def parse_requirement(text: str) -> Requirement:
    """Parse ``PyJWT>=2.8`` or ``pytest>=8.0; extra == 'dev'`` into a requirement."""
    match = _REQUIREMENT_RE.match(text.strip())
    if match is None:
        raise ValueError(f"cannot parse requirement: {text!r}")
    return Requirement(
        name=normalise_name(match.group("name")),
        operator=match.group("operator") or "",
        version=match.group("version") or "",
        raw=text.strip(),
    )


def marker_of(requirement_text: str) -> str:
    """Return the environment marker of a requirement, or an empty string."""
    _, _, rest = requirement_text.partition(";")
    return rest.strip()


def iter_atoms(rdepend_text: str) -> list[Atom]:
    """Extract every ``dev-python`` atom from evaluated ``RDEPEND`` text.

    USE-dependency suffixes (``[${PYTHON_USEDEP}]`` and its expanded
    ``[python_targets_…]`` form) are stripped first, quotes from the
    ``$(python_gen_cond_dep '…')`` wrapper are discarded, and atoms outside
    ``dev-python/`` — ``dev-lang/python:3.12`` and friends — are ignored.
    """
    cleaned = _USE_DEPENDENCY.sub(" ", rdepend_text)
    cleaned = cleaned.replace("'", " ").replace('"', " ")
    atoms: list[Atom] = []
    for token in cleaned.split():
        if OVERLAY_CATEGORY not in token:
            continue
        match = _ATOM_RE.match(token)
        if match is None:
            continue
        if (match.group("category") or "") != OVERLAY_CATEGORY:
            continue
        atoms.append(
            Atom(
                operator=match.group("operator") or "",
                package=match.group("package"),
                version=match.group("version") or "",
                revision=match.group("revision") or "",
            )
        )
    return atoms


# --------------------------------------------------------------------------- #
# Reading the dependency set
# --------------------------------------------------------------------------- #


def read_pyproject(path: Path) -> DependencySet:
    """Read ``[project].dependencies`` and ``[project.optional-dependencies]``."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    project = data.get("project", {})
    dependency_set = DependencySet(
        runtime=[parse_requirement(item) for item in project.get("dependencies", [])]
    )
    for extra, items in project.get("optional-dependencies", {}).items():
        dependency_set.extras[extra] = [parse_requirement(item) for item in items]
    return dependency_set


def read_metadata(path: Path) -> DependencySet:
    """Read the wheel ``METADATA`` ``Requires-Dist`` entries.

    An entry whose marker carries ``extra == '…'`` is build-time only and goes
    into :attr:`DependencySet.extras`; every other entry is a runtime
    dependency.
    """
    dependency_set = DependencySet()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("Requires-Dist:"):
            continue
        payload = line[len("Requires-Dist:") :].strip()
        if not payload:
            continue
        requirement = parse_requirement(payload)
        extra = _EXTRA_MARKER.search(marker_of(payload))
        if extra is None:
            dependency_set.runtime.append(requirement)
        else:
            dependency_set.extras.setdefault(extra.group("extra"), []).append(requirement)
    return dependency_set


def default_pyproject() -> Path:
    """``tools/ebuild_deps.py`` -> the repository root's ``pyproject.toml``."""
    return Path(__file__).resolve().parent.parent / "pyproject.toml"


# --------------------------------------------------------------------------- #
# The parity check itself
# --------------------------------------------------------------------------- #


def _release_of(text: str) -> tuple[int, ...]:
    return _parse_version(text).release


def satisfies_floor(atom_version: str, requirement: Requirement) -> bool:
    """Does the ebuild atom's version satisfy the metadata requirement?

    A *stricter* ebuild floor passes: ``>=dev-python/httpx-0.28`` satisfies
    ``httpx>=0.27``. Only a weaker floor fails.
    """
    if not requirement.version:
        return True
    if not atom_version:
        return False
    meta = requirement.version
    operator = requirement.operator or ">="
    if meta.endswith(".*"):
        prefix = meta[:-2]
        return atom_version == prefix or atom_version.startswith(prefix + ".")
    if operator == "===":
        return atom_version == meta
    if operator == "==":
        return compare_versions(atom_version, meta) == 0
    if operator == ">=":
        return compare_versions(atom_version, meta) >= 0
    if operator == ">":
        return compare_versions(atom_version, meta) > 0
    if operator == "<=":
        return compare_versions(atom_version, meta) <= 0
    if operator == "<":
        return compare_versions(atom_version, meta) < 0
    if operator == "!=":
        return compare_versions(atom_version, meta) != 0
    if operator == "~=":
        release = _release_of(meta)
        if len(release) < 2:
            return False
        prefix = release[:-1]
        return (
            compare_versions(atom_version, meta) >= 0
            and _release_of(atom_version)[: len(prefix)] == prefix
        )
    return False


def check(
    dependency_set: DependencySet,
    atoms: Iterable[Atom],
    allow_extra: Iterable[str] = (),
) -> tuple[list[str], list[str]]:
    """Compare an ebuild's atoms with the metadata; return (problems, notes)."""
    problems: list[str] = []
    notes: list[str] = []
    allowlisted = {normalise_name(name) for name in allow_extra}
    runtime_names = {requirement.name for requirement in dependency_set.runtime}
    atom_list = list(atoms)

    # An atom that does not state a minimum cannot satisfy a runtime
    # requirement. Report it once, and remember the name so the requirement
    # loop does not repeat the same finding as "missing".
    floors_by_name: dict[str, Atom] = {}
    non_floor_names: set[str] = set()
    for atom in atom_list:
        if atom.operator not in FLOOR_OPERATORS:
            problems.append(
                f"atom operator {atom.operator!r} does not provide a floor: {atom.describe()} "
                f"(RDEPEND must express a minimum with '>=')"
            )
            non_floor_names.add(atom.name)
            continue
        floors_by_name.setdefault(atom.name, atom)

    for requirement in dependency_set.runtime:
        atom = floors_by_name.get(requirement.name)
        if atom is None:
            if requirement.name not in non_floor_names:
                problems.append(
                    f"missing runtime dependency: '{requirement.name}' has no "
                    f"{OVERLAY_CATEGORY} atom in RDEPEND (the metadata requires {requirement.raw})"
                )
            continue
        try:
            floor_is_satisfied = satisfies_floor(atom.version, requirement)
        except ValueError as exc:
            problems.append(f"cannot compare versions for '{requirement.name}': {exc}")
            continue
        if not floor_is_satisfied:
            problems.append(
                f"weaker version floor: {atom.describe()} does not satisfy the metadata "
                f"requirement {requirement.raw}"
            )

    reported_extras: set[str] = set()
    for atom in atom_list:
        if atom.operator not in FLOOR_OPERATORS:
            continue
        if atom.name in runtime_names or atom.name in reported_extras:
            continue
        reported_extras.add(atom.name)
        if atom.name in allowlisted:
            notes.append(f"allowlisted extra runtime dependency: {atom.describe()}")
            continue
        owner = dependency_set.extra_owner(atom.name)
        if owner is not None:
            problems.append(
                f"{atom.describe()} is a build-time dependency (extra '{owner}') and does not "
                f"belong in RDEPEND"
            )
        else:
            problems.append(
                f"{atom.describe()} is an extra dependency that is not in the package metadata "
                f"and does not belong in RDEPEND"
            )
    return problems, notes


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #


def render_atoms(dependency_set: DependencySet) -> list[str]:
    """Render one ``>=dev-python/<name>-<version>[${PYTHON_USEDEP}]`` per dependency.

    Only a minimum constraint can be expressed as a ``>=`` atom. Anything else
    — an upper bound, an exact match, a compatible release, an exclusion —
    would silently change meaning if rendered, so it raises instead.
    """
    atoms: list[str] = []
    for requirement in dependency_set.runtime:
        if not requirement.version:
            raise ValueError(f"cannot render a requirement without a version: {requirement.raw}")
        if requirement.operator not in RENDERABLE_OPERATORS:
            raise ValueError(
                f"cannot render {requirement.raw!r} as a '>=' atom: only a minimum constraint "
                f"can be rendered into RDEPEND"
            )
        atoms.append(f">={OVERLAY_CATEGORY}{requirement.name}-{requirement.version}{USEDEP_SUFFIX}")
    return atoms


def render_block(dependency_set: DependencySet) -> str:
    """Render the complete ``RDEPEND="… python_gen_cond_dep …"`` block."""
    body = "".join(f"\t\t{atom}\n" for atom in render_atoms(dependency_set))
    return "RDEPEND=\"\n\t$(python_gen_cond_dep '\n" + body + "\t')\n\"\n"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def _add_source_arguments(parser: argparse.ArgumentParser) -> None:
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--pyproject",
        type=Path,
        default=None,
        metavar="PATH",
        help="pyproject.toml to read [project].dependencies from (the default)",
    )
    source.add_argument(
        "--metadata",
        type=Path,
        default=None,
        metavar="PATH",
        help="wheel METADATA file to read Requires-Dist from instead of pyproject.toml",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ebuild_deps.py",
        description=(
            "Render and verify the Gentoo RDEPEND block for book-doctor's runtime dependencies."
        ),
    )
    subcommands = parser.add_subparsers(dest="command", required=True)

    render = subcommands.add_parser(
        "render",
        help="emit the dev-python atoms for the ebuild's python_gen_cond_dep block",
        description=(
            "Emit one tab-indented >=dev-python/<name>-<version>[${PYTHON_USEDEP}] atom per "
            "runtime dependency, in source-file order."
        ),
    )
    _add_source_arguments(render)
    render.add_argument(
        "--wrapper",
        action="store_true",
        help='emit the whole RDEPEND="$(python_gen_cond_dep ...)" block instead of bare atoms',
    )

    check = subcommands.add_parser(
        "check",
        help="verify an ebuild's RDEPEND against the package metadata",
        description=(
            "Exit non-zero when a runtime dependency has no atom, when an atom's floor is weaker "
            "than the metadata's, or when an extra atom is present."
        ),
    )
    _add_source_arguments(check)
    check.add_argument(
        "--rdepend",
        type=Path,
        required=True,
        metavar="FILE",
        help="file holding the ebuild's evaluated RDEPEND text",
    )
    check.add_argument(
        "--allow-extra",
        action="append",
        default=[],
        metavar="NAME",
        help=(
            "permit an extra dev-python atom by name (reviewed distro-only runtime dependency); "
            "repeatable. Empty by default: no extra atom is legitimate today."
        ),
    )
    return parser


def _source_path(args: argparse.Namespace) -> Path:
    """The file the dependency set is read from — named in error messages."""
    if args.metadata is not None:
        return Path(args.metadata)
    return Path(args.pyproject) if args.pyproject is not None else default_pyproject()


def _load_dependency_set(args: argparse.Namespace) -> DependencySet:
    if args.metadata is not None:
        return read_metadata(Path(args.metadata))
    return read_pyproject(_source_path(args))


def _run_render(args: argparse.Namespace, dependency_set: DependencySet) -> int:
    if args.wrapper:
        sys.stdout.write(render_block(dependency_set))
        return 0
    for atom in render_atoms(dependency_set):
        sys.stdout.write(f"\t{atom}\n")
    return 0


def _run_check(args: argparse.Namespace, dependency_set: DependencySet) -> int:
    rdepend_path = Path(args.rdepend)
    if not rdepend_path.exists():
        print(f"error: RDEPEND file not found: {rdepend_path}", file=sys.stderr)
        return 1
    if not rdepend_path.is_file():
        print(f"error: RDEPEND path is not a file: {rdepend_path}", file=sys.stderr)
        return 1
    text = rdepend_path.read_text(encoding="utf-8")
    if not text.strip():
        print(f"error: RDEPEND file is empty: {rdepend_path}", file=sys.stderr)
        return 1

    problems, notes = check(dependency_set, iter_atoms(text), args.allow_extra)
    for note in notes:
        print(note)
    if problems:
        for problem in problems:
            print(f"error: {problem}", file=sys.stderr)
        print(
            f"RDEPEND parity check FAILED: {len(problems)} problem(s) against {rdepend_path}",
            file=sys.stderr,
        )
        return 1

    print(
        f"OK: RDEPEND declares all {len(dependency_set.runtime)} runtime dependencies with "
        f"floors at least as strict as the metadata"
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        dependency_set = _load_dependency_set(args)
    except (OSError, ValueError, tomllib.TOMLDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not dependency_set.runtime:
        # A checker with nothing to check would report success for any input:
        # an empty [project].dependencies, or a metadata file whose entries are
        # all extra-gated, must fail loudly instead.
        print(
            f"error: no runtime dependencies found in {_source_path(args)}",
            file=sys.stderr,
        )
        return 2
    if args.command == "render":
        try:
            return _run_render(args, dependency_set)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    return _run_check(args, dependency_set)


if __name__ == "__main__":
    raise SystemExit(main())
