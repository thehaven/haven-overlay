"""Ratchet guard: every ebuild with its distfiles present must reach ``src_install``.

Every guard written before this one inspects an ebuild as *text*: does the
``PATCHES`` entry exist, does ``FILESDIR`` resolve, does the PEP517 backend
match upstream, does ``${P}`` expand.  ``www-apps/code-server-bin`` defeated
the lot, because nothing had ever executed a phase of it: ten versions shipped
with a missing patch, a renamed upstream path and install assets that never
existed, and every text guard was satisfied.  The invariant that subsumes the
others is the one this module enforces -- **the ebuild reaches ``src_install``**
-- and the cheapest honest way to test it is to run the last phase before
``compile``: ``src_prepare``.

The probe, per ebuild::

    ebuild <path> clean unpack prepare

An ebuild that finishes ``prepare`` will be compiled; an ebuild that dies in
``depend``, ``unpack`` or ``prepare`` cannot be built at all.  Nothing here
repairs anything: the probe writes only to its own throwaway ``PORTAGE_TMPDIR``
and never to the overlay, so a run leaves ``git status`` clean.

Two safety rails, both deliberate:

* **Offline.** ``FETCHCOMMAND`` and ``RESUMECOMMAND`` are replaced with a
  command that fails, because ``ebuild ... unpack`` silently downloads a
  missing distfile.  A missing distfile therefore aborts in about a second
  instead of reaching the network, and the ebuild is recorded as a *skip*, not
  a failure -- the probe only judges ebuilds whose sources are already on
  disk.  ebuilds whose sources come from ``git-r3`` (``EGIT_REPO_URI``) are
  excluded up front for the same reason: they have no distfile to unpack.
* **Unprivileged.** No root is needed and none is wanted.  ``ebuild`` runs as
  the invoking user provided ``PORTAGE_TMPDIR`` is writable and ``${DISTDIR}``
  readable (the operator is in the ``portage`` group on this host), so the
  probe points ``PORTAGE_TMPDIR`` at a directory it owns -- default
  ``<overlay>/.prepare-probe-tmp``, override with ``PREPARE_PROBE_TMPDIR``.
  A permission or missing-Portage problem surfaces as ``ProbeUnavailable``,
  which the tests report as a skip with a message, never a traceback.

A gate that takes minutes and can be red for pre-existing reasons is a gate
that gets ignored, so this one is opt-in and ratchets:

* The probe only runs when ``PREPARE_PROBE=1`` is set; without it the two
  probe tests skip and the default ``pytest scripts/tests/`` run is unchanged
  (the module's pure-function tests still run, and cost microseconds).
* Known-broken ``cat/pkg-version`` entries live in
  ``prepare_known_broken.txt`` next to this file.  The ratchet fails only on
  entries that are NOT in that baseline.
* A second test fails when a baseline line no longer reproduces, so the
  baseline cannot rot; a third keeps the file sorted and duplicate-free.
* ``PREPARE_STRICT=1`` ignores the baseline and reports every failure.

Usage::

    # run the probe against the ratchet (minutes: it unpacks sources)
    PREPARE_PROBE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \\
        pytest scripts/tests/test_ebuild_prepare.py -q

    # audit every failure, ignoring the baseline (the stale-entry test skips
    # automatically when PREPARE_STRICT=1 is set)
    PREPARE_PROBE=1 PREPARE_STRICT=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \\
        pytest scripts/tests/test_ebuild_prepare.py -q

    # list the ebuilds the probe would test, without running any
    python3 scripts/tests/test_ebuild_prepare.py --list

    # regenerate the baseline after an intentional change (review the diff)
    python3 scripts/tests/test_ebuild_prepare.py --write-baseline

Environment:

``PREPARE_PROBE=1``
    enable the probe (the ratchet tests skip without it).
``PREPARE_STRICT=1``
    ignore the baseline and fail on every prepare failure.
``PREPARE_PROBE_TMPDIR``
    directory used as ``PORTAGE_TMPDIR`` (default
    ``<overlay>/.prepare-probe-tmp``).
``PREPARE_PROBE_TIMEOUT``
    per-ebuild timeout in seconds (default 300).
``PREPARE_PROBE_PROGRESS``
    set to anything to print one progress line per ebuild on stderr.

On this host a full run probes 272 ebuilds in about 22 minutes (measured
2026-12-11, Portage 3.0.84): 246 pass, 20 fail, 6 skip.  That is why the
probe is opt-in rather than part of the default suite.

Coverage and determinism, stated plainly:

* An ebuild is probed when its package ``Manifest`` has a ``DIST`` entry that
  is present in ``${DISTDIR}`` **and** that entry mentions the ebuild's version
  (or the whole ``DIST`` set is present).  This is what excludes stale
  versions: ``argocd-cli-3.5.4`` is not probed while only
  ``argocd-cli-3.6.6.tar.gz`` is on disk.  The filter over-includes rather
  than under-includes; an over-included ebuild simply fails to unpack and is
  recorded as a skip.
* The probe uses the host's current profile and ``USE`` flags, exactly as
  ``emerge`` would.  A failure caused by a missing *tool* rather than a broken
  ebuild is indistinguishable from the outside, so such entries belong in the
  baseline like any other pre-existing breakage.
* ebuilds are probed sequentially, so the result order is stable.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import pytest

OVERLAY_ROOT = Path(__file__).resolve().parents[2]
BASELINE_PATH = Path(__file__).resolve().parent / "prepare_known_broken.txt"

STRICT_ENV_VAR = "PREPARE_STRICT"
OPT_IN_ENV_VAR = "PREPARE_PROBE"
TMPDIR_ENV_VAR = "PREPARE_PROBE_TMPDIR"
TIMEOUT_ENV_VAR = "PREPARE_PROBE_TIMEOUT"

DEFAULT_TIMEOUT = 300

#: Directories at the top of the tree that hold no packages.
SKIP_TOP_LEVEL = frozenset({"metadata"})

#: ``<PN>-<PVR>.ebuild``: the version starts with a digit and the only hyphen
#: it may contain is the ``-rN`` revision suffix.
_EBUILD_NAME_RE = re.compile(r"^(?P<pn>.+?)-(?P<pvr>[0-9][^-]*(?:-r[0-9]+)?)\.ebuild$")

#: Sources that are not distfiles: there is nothing to unpack, and letting
#: ``unpack`` run would reach for the network.
_EGIT_RE = re.compile(r"EGIT_REPO_URI|\binherit\b[^\n]*\bgit-r3\b")

#: ``\x1b[33m`` and friends; Portage colours its ``!!!`` diagnostics even when
#: ``--color n`` is passed by an eclass, and the codes end up in the log.
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

#: Portage prints this while aborting a phase.
_FAILURE_MARKER = "!!! "

#: Modern Portage (3.x) failure block: ``* ERROR: cat/pkg-ver::repo failed
#: (prepare phase):``, always followed by an indented ``*   <reason>`` line.
_PHASE_ERROR_RE = re.compile(
    r"\*\s*ERROR:\s*\S+ failed \((?P<phase>[A-Za-z0-9_+.-]+) phase\)"
)
_ERROR_LINE_RE = re.compile(r"^\s*\*\s*ERROR:")

#: Environmental noise that appears in almost every log on this host (an
#: eclass runs ``git`` and git cannot lock the root-owned /etc/gitconfig).  It
#: is never the reason a phase failed.
_NOISE_RE = re.compile(r"could not lock config file")

#: Lines that belong to a Portage call stack rather than to the reason.
_STACK_PREFIXES = ("Call stack:", "ebuild.sh,", "environment,", "phase-")

#: What Portage prints when a phase died without emitting its own message.
_NO_ERROR_MESSAGE = "(no error message)"

#: Phase markers in the order Portage prints them.
_UNPACK_MARKER = ">>> Unpacking source"
_PREPARE_MARKER = ">>> Preparing source in"

#: What ``ebuild ... unpack`` prints when a distfile is absent and fetching is
#: disabled.  This is a skip, not a defect: the probe only judges sources that
#: are already on disk.
_MISSING_DISTFILE_MARKERS = (
    "Couldn't download",
    "does not exist in DISTDIR",
)

#: ``FETCHCOMMAND`` must contain ``${FILE}`` or Portage rejects it, so the
#: guard keeps the placeholder and runs a command that always fails.
_DISABLED_FETCH = "false ${FILE}"

MAX_REASON_LENGTH = 200


class Outcome(str, Enum):
    """How one ebuild fared."""

    PASS = "pass"
    FAIL = "fail"
    SKIP = "skip"


class ProbeUnavailable(RuntimeError):
    """Portage or its distfile directory is missing: the probe cannot run."""


@dataclass(frozen=True)
class Candidate:
    """An ebuild the probe will execute."""

    ebuild: Path
    cpv: str
    distfiles: tuple[str, ...]

    @property
    def relative_path(self) -> str:
        return _display(self.ebuild)


@dataclass(frozen=True)
class ProbeResult:
    """The verdict for one ebuild."""

    cpv: str
    ebuild: str
    outcome: Outcome
    phase: str
    reason: str
    log: str = ""
    seconds: float = 0.0

    @property
    def failed(self) -> bool:
        return self.outcome is Outcome.FAIL

    def __str__(self) -> str:
        detail = f" [{self.reason}]" if self.reason else ""
        return f"{self.cpv} ({self.phase}){detail}"


# ---------------------------------------------------------------------------
# Discovery: which ebuilds can be probed offline.
# ---------------------------------------------------------------------------


def _display(path: Path) -> str:
    try:
        return str(path.relative_to(OVERLAY_ROOT))
    except ValueError:
        return str(path)


def iter_ebuilds(root: Path = OVERLAY_ROOT) -> Iterator[Path]:
    """Yield every ebuild, skipping dot-directories and ``metadata/``."""
    for path in sorted(root.rglob("*.ebuild")):
        parts = path.relative_to(root).parts
        if any(part.startswith(".") for part in parts):
            continue
        if parts[0] in SKIP_TOP_LEVEL:
            continue
        yield path


def parse_manifest_dists(text: str) -> set[str]:
    """Return the ``DIST`` filenames declared by a ``Manifest``."""
    names: set[str] = set()
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "DIST":
            names.add(parts[1])
    return names


def manifest_dists(package_dir: Path) -> set[str]:
    """Read a package's ``Manifest``; a missing file reads as no distfiles."""
    manifest = package_dir / "Manifest"
    if not manifest.is_file():
        return set()
    return parse_manifest_dists(manifest.read_text(errors="ignore"))


def ebuild_identity(ebuild: Path) -> tuple[str, str, str]:
    """Return ``(cpv, pn, pv)`` for one ebuild path."""
    pn = ebuild.parent.name
    category = ebuild.parent.parent.name
    match = _EBUILD_NAME_RE.match(ebuild.name)
    pvr = match.group("pvr") if match else ""
    pv = pvr.partition("-r")[0]
    return f"{category}/{pn}-{pvr}", pn, pv


def version_mentioned(distfile: str, pv: str) -> bool:
    """True when ``distfile`` names ``pv`` as a whole version number.

    ``argocd-cli-3.6.6.tar.gz`` mentions ``3.6.6``; ``argocd-cli-3.6.60.tar.gz``
    does not, and neither does the ``3.6`` prefix of ``3.6.6``.
    """
    if not pv:
        return False
    return (
        re.search(rf"(?<![0-9.]){re.escape(pv)}(?![0-9]|\.[0-9])", distfile) is not None
    )


def candidate_reason(text: str, present: set[str], declared: set[str], pv: str) -> str:
    """Return why an ebuild is or is not a probe candidate.

    The empty string means "probe it"; anything else is the skip reason and is
    reported so a run never silently shrinks its own coverage.
    """
    if _EGIT_RE.search(text):
        return "git-r3 sources (no distfile)"
    if not declared:
        return "no DIST entries in Manifest"
    if not present:
        return "no distfile present in DISTDIR"
    if any(version_mentioned(distfile, pv) for distfile in present):
        return ""
    if present == declared:
        return ""
    return f"only unrelated distfiles present ({len(present)}/{len(declared)})"


def discover(
    root: Path = OVERLAY_ROOT, distdir: Path | None = None
) -> tuple[list[Candidate], Counter[str]]:
    """Find every ebuild the probe can run offline.

    Returns the candidates and a counter of skip reasons, so the caller can
    report how much of the overlay was actually covered.
    """
    distdir = Path(distdir) if distdir is not None else distdir_path()
    try:
        present_names = {entry.name for entry in distdir.iterdir()}
    except OSError as exc:
        raise ProbeUnavailable(f"cannot read DISTDIR {distdir}: {exc}") from exc
    manifest_cache: dict[Path, set[str]] = {}
    candidates: list[Candidate] = []
    skipped: Counter[str] = Counter()

    for ebuild in iter_ebuilds(root):
        package_dir = ebuild.parent
        if package_dir not in manifest_cache:
            manifest_cache[package_dir] = manifest_dists(package_dir)
        declared = manifest_cache[package_dir]
        present = {name for name in declared if name in present_names}
        cpv, _pn, pv = ebuild_identity(ebuild)
        reason = candidate_reason(
            ebuild.read_text(errors="ignore"), present, declared, pv
        )
        if reason:
            # Bucket the per-package detail ("(7/10)") into one summary line.
            skipped[reason.partition(" (")[0]] += 1
            continue
        candidates.append(
            Candidate(ebuild=ebuild, cpv=cpv, distfiles=tuple(sorted(present)))
        )

    return candidates, skipped


# ---------------------------------------------------------------------------
# Execution: the probe itself.
# ---------------------------------------------------------------------------


def distdir_path() -> Path:
    """``${DISTDIR}`` as Portage sees it."""
    return Path(portage_envvar("DISTDIR"))


def portage_envvar(name: str) -> str:
    """Ask Portage for one configuration value."""
    try:
        completed = subprocess.run(
            ["portageq", "envvar", name],
            capture_output=True,
            text=True,
            check=True,
        )
    except FileNotFoundError as exc:
        raise ProbeUnavailable(
            "portageq is not installed; this probe requires Gentoo Portage"
        ) from exc
    except subprocess.CalledProcessError as exc:
        raise ProbeUnavailable(
            f"portageq envvar {name} failed: {exc.stderr.strip()}"
        ) from exc
    value = completed.stdout.strip()
    if not value:
        raise ProbeUnavailable(f"portageq envvar {name} returned nothing")
    return value


def probe_timeout() -> int:
    raw = os.environ.get(TIMEOUT_ENV_VAR, "")
    if not raw:
        return DEFAULT_TIMEOUT
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_TIMEOUT


def workspace_root() -> Path:
    """The ``PORTAGE_TMPDIR`` the probe will use."""
    raw = os.environ.get(TMPDIR_ENV_VAR, "")
    if raw:
        return Path(raw).expanduser()
    return OVERLAY_ROOT / ".prepare-probe-tmp"


def probe_environment(
    workspace: Path, base: dict[str, str] | None = None
) -> dict[str, str]:
    """Build the environment for one ``ebuild`` invocation.

    ``FETCHCOMMAND``/``RESUMECOMMAND`` are replaced with a command that always
    fails, because ``ebuild ... unpack`` otherwise downloads a missing
    distfile.  Everything else is the invoking user's environment: the probe
    must see the same profile and ``USE`` flags ``emerge`` would.
    """
    env = dict(os.environ if base is None else base)
    env.update(
        {
            "PORTAGE_TMPDIR": str(workspace),
            "FETCHCOMMAND": _DISABLED_FETCH,
            "RESUMECOMMAND": _DISABLED_FETCH,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_ASKPASS": "/bin/false",
        }
    )
    return env


def classify(
    cpv: str,
    ebuild: str,
    log: str,
    returncode: int,
    *,
    seconds: float = 0.0,
    timed_out: bool = False,
    timeout: int = DEFAULT_TIMEOUT,
) -> ProbeResult:
    """Turn an ``ebuild`` exit status and log into a verdict (pure function)."""
    if timed_out:
        return ProbeResult(
            cpv=cpv,
            ebuild=ebuild,
            outcome=Outcome.FAIL,
            phase=_phase(log),
            reason=f"timed out after {timeout}s",
            log=log,
            seconds=seconds,
        )
    if returncode == 0:
        return ProbeResult(
            cpv=cpv,
            ebuild=ebuild,
            outcome=Outcome.PASS,
            phase="prepare",
            reason="",
            log=log,
            seconds=seconds,
        )
    if any(marker in log for marker in _MISSING_DISTFILE_MARKERS):
        return ProbeResult(
            cpv=cpv,
            ebuild=ebuild,
            outcome=Outcome.SKIP,
            phase=_phase(log),
            reason="distfile not present in DISTDIR",
            log=log,
            seconds=seconds,
        )
    return ProbeResult(
        cpv=cpv,
        ebuild=ebuild,
        outcome=Outcome.FAIL,
        phase=_phase(log),
        reason=_reason(log),
        log=log,
        seconds=seconds,
    )


def _clean_lines(log: str) -> list[str]:
    """Log lines with Portage's colour codes removed and trailing space trimmed."""
    return [_ANSI_RE.sub("", line).rstrip() for line in log.splitlines()]


def _phase(log: str) -> str:
    """The phase that failed, or ``-`` if Portage never announced one."""
    cleaned = "\n".join(_clean_lines(log))
    match = _PHASE_ERROR_RE.search(cleaned)
    if match:
        return match.group("phase")
    if _PREPARE_MARKER in cleaned:
        return "prepare"
    if _UNPACK_MARKER in cleaned:
        return "unpack"
    return "-"


def _reason(log: str) -> str:
    """The most informative failure line Portage printed."""
    lines = _clean_lines(log)

    for index, line in enumerate(lines):
        if not _ERROR_LINE_RE.match(line):
            continue
        detail = ""
        for follow in lines[index + 1 : index + 4]:
            text = follow.strip().lstrip("*").strip()
            if text and not text.startswith(_STACK_PREFIXES):
                detail = text
                break
        if not detail or detail == _NO_ERROR_MESSAGE:
            # Portage emitted no message of its own: the failing command's own
            # output (just above) or the die snippet explains it far better.
            detail = (
                _context_before_error(lines, index)
                or _die_snippet(lines, index)
                or detail
            )
        return _shorten_paths(detail or line.strip())

    for line in reversed(lines):
        text = line.strip()
        if text.startswith(_FAILURE_MARKER):
            return _shorten_paths(text[len(_FAILURE_MARKER) :])

    for line in reversed(lines):
        text = line.strip()
        if not text or _NOISE_RE.search(text):
            continue
        lowered = text.lower()
        if "error" in lowered or "failed" in lowered:
            return _shorten_paths(text)

    for line in reversed(lines):
        text = line.strip()
        if text and not _NOISE_RE.search(text):
            return text[:MAX_REASON_LENGTH]
    return "unknown failure"


def _context_before_error(lines: list[str], index: int) -> str:
    """The last meaningful line printed before Portage's error block."""
    for line in reversed(lines[max(0, index - 5) : index]):
        text = line.strip()
        if not text or text.startswith(">>>") or _NOISE_RE.search(text):
            continue
        return text
    return ""


def _die_snippet(lines: list[str], index: int) -> str:
    """The ``die`` line Portage quotes when the phase printed no message."""
    for position, line in enumerate(lines[index : index + 60], start=index):
        if "The specific snippet of code:" not in line:
            continue
        for follow in lines[position + 1 : position + 4]:
            text = follow.strip().lstrip("*").strip()
            if text:
                return text
    return ""


def _shorten_paths(text: str) -> str:
    """Collapse quoted absolute paths to basenames, so a reason reads the same
    on any host and groups cleanly in the run summary."""
    shortened = re.sub(r"'(/[^']*)'", lambda m: f"'{Path(m.group(1)).name}'", text)
    return shortened[:MAX_REASON_LENGTH]


def _remove_package_workdir(workspace: Path, cpv: str) -> None:
    """Delete one package's work directory, so a run does not fill the disk."""
    category, _, pf = cpv.partition("/")
    if not pf:
        return
    workdir = workspace / "portage" / category / pf
    if workdir.is_dir():
        shutil.rmtree(workdir, ignore_errors=True)


def run_probe(
    candidate: Candidate,
    *,
    workspace: Path | None = None,
    timeout: int | None = None,
    ebuild_binary: str = "ebuild",
) -> ProbeResult:
    """Run ``ebuild <path> clean unpack prepare`` and classify the outcome."""
    workspace = workspace_root() if workspace is None else workspace
    timeout = probe_timeout() if timeout is None else timeout
    workspace.mkdir(parents=True, exist_ok=True)

    command = [ebuild_binary, str(candidate.ebuild), "--color", "n", "clean"]
    command += ["unpack", "prepare"]
    started = time.monotonic()
    try:
        process = subprocess.Popen(
            command,
            cwd=str(OVERLAY_ROOT),
            env=probe_environment(workspace),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            # Own session: a timeout can then reap the phase helper processes
            # too, instead of leaving them writing into a workdir we delete.
            start_new_session=True,
        )
    except FileNotFoundError as exc:
        raise ProbeUnavailable(f"{ebuild_binary} is not installed") from exc

    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_process_group(process)
        stdout, stderr = "", ""
        try:
            stdout, stderr = process.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            pass
        return classify(
            candidate.cpv,
            candidate.relative_path,
            _decode(stdout) + _decode(stderr),
            returncode=-1,
            seconds=time.monotonic() - started,
            timed_out=True,
            timeout=timeout,
        )
    finally:
        _remove_package_workdir(workspace, candidate.cpv)

    return classify(
        candidate.cpv,
        candidate.relative_path,
        _decode(stdout) + _decode(stderr),
        process.returncode if process.returncode is not None else -1,
        seconds=time.monotonic() - started,
    )


def _kill_process_group(process: subprocess.Popen) -> None:
    """Terminate a timed-out probe and every child it started."""
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        process.kill()


def _decode(value: bytes | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value


def run_probes(
    candidates: Iterable[Candidate],
    *,
    workspace: Path | None = None,
    timeout: int | None = None,
    progress: bool = False,
    stream=sys.stderr,
) -> list[ProbeResult]:
    """Probe every candidate in order and return the verdicts."""
    candidates = list(candidates)
    workspace = workspace_root() if workspace is None else workspace
    results: list[ProbeResult] = []
    for index, candidate in enumerate(candidates, start=1):
        result = run_probe(candidate, workspace=workspace, timeout=timeout)
        results.append(result)
        if progress:
            print(
                f"[{index}/{len(candidates)}] {result.outcome.value.upper():4} "
                f"{result.cpv} ({result.seconds:.1f}s)"
                + (f" {result.reason}" if result.reason else ""),
                file=stream,
                flush=True,
            )
    return results


# ---------------------------------------------------------------------------
# The ratchet: baseline handling.
# ---------------------------------------------------------------------------


def baseline_key(result: ProbeResult) -> str:
    """Identity used by the ratchet: ``cat/pkg-version``."""
    return result.cpv


def failures(results: Iterable[ProbeResult]) -> list[ProbeResult]:
    return [result for result in results if result.failed]


def baseline_lines(results: Iterable[ProbeResult]) -> list[str]:
    """Canonical baseline lines for a run (sorted, deduplicated)."""
    return sorted({baseline_key(result) for result in failures(results)})


def load_baseline(path: Path = BASELINE_PATH) -> list[str]:
    """Read the committed baseline; a missing file reads as an empty baseline."""
    if not path.is_file():
        return []
    return path.read_text().splitlines()


def strict_mode() -> bool:
    """``PREPARE_STRICT=1`` ignores the baseline and reports everything."""
    return os.environ.get(STRICT_ENV_VAR) == "1"


def probe_enabled() -> bool:
    """``PREPARE_PROBE=1`` opts in to a run that unpacks sources."""
    return os.environ.get(OPT_IN_ENV_VAR) == "1"


def new_failures(
    results: Iterable[ProbeResult], baseline: list[str]
) -> list[ProbeResult]:
    """Failures that are not covered by the baseline (the ratchet's delta)."""
    known = set(baseline)
    return [result for result in failures(results) if baseline_key(result) not in known]


def stale_baseline_lines(
    results: Iterable[ProbeResult], baseline: list[str]
) -> list[str]:
    """Baseline lines that no longer reproduce and must be deleted."""
    reproduced = {baseline_key(result) for result in failures(results)}
    return [line for line in baseline if line not in reproduced]


def summarise(results: Iterable[ProbeResult]) -> tuple[Counter[str], Counter[str]]:
    """Outcome counts and the most common failure reasons."""
    results = list(results)
    outcomes = Counter(result.outcome.value for result in results)
    reasons = Counter(result.reason for result in failures(results) if result.reason)
    return outcomes, reasons


def _format_summary(results: list[ProbeResult], skipped_reasons: Counter[str]) -> str:
    outcomes, reasons = summarise(results)
    lines = [
        (
            f"probed {len(results)} ebuilds: "
            f"{outcomes[Outcome.PASS.value]} pass, "
            f"{outcomes[Outcome.FAIL.value]} fail, "
            f"{outcomes[Outcome.SKIP.value]} skip"
        )
    ]
    for reason, count in reasons.most_common():
        lines.append(f"  fail  {count:4}  {reason}")
    for reason, count in skipped_reasons.most_common():
        lines.append(f"  skip  {count:4}  {reason}")
    return "\n".join(lines)


_RESULT_CACHE: list[ProbeResult] | None = None
_CANDIDATE_CACHE: tuple[list[Candidate], Counter[str]] | None = None


def all_candidates() -> tuple[list[Candidate], Counter[str]]:
    """Discover candidates once per process."""
    global _CANDIDATE_CACHE
    if _CANDIDATE_CACHE is None:
        _CANDIDATE_CACHE = discover()
    return _CANDIDATE_CACHE


def all_results() -> list[ProbeResult]:
    """Probe every candidate once per process (both ratchet tests share it)."""
    global _RESULT_CACHE
    if _RESULT_CACHE is None:
        candidates, _ = all_candidates()
        _RESULT_CACHE = run_probes(
            candidates, progress=bool(os.environ.get("PREPARE_PROBE_PROGRESS"))
        )
    return _RESULT_CACHE


def write_baseline(
    path: Path = BASELINE_PATH,
) -> tuple[list[ProbeResult], list[str], Counter[str]]:
    """Regenerate the baseline from the current tree (``--write-baseline``)."""
    candidates, skipped_reasons = all_candidates()
    results = run_probes(candidates, progress=True)
    lines = baseline_lines(results)
    path.write_text("\n".join(lines) + ("\n" if lines else ""))
    return results, lines, skipped_reasons


def _require_portage() -> Path:
    """Return ``${DISTDIR}`` or fail with a message an operator can act on."""
    return distdir_path()


def _print_skips(skipped_reasons: Counter[str]) -> None:
    for reason, count in skipped_reasons.most_common():
        print(f"  skip  {count:4}  {reason}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--write-baseline",
        action="store_true",
        help="rewrite prepare_known_broken.txt from the current tree",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="print the ebuilds the probe would run, then exit",
    )
    args = parser.parse_args(argv)
    if not (args.write_baseline or args.list):
        parser.error("nothing to do; pass --write-baseline or --list")

    try:
        distdir = _require_portage()
        candidates, skipped_reasons = all_candidates()
    except ProbeUnavailable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.list:
        print(f"DISTDIR: {distdir}")
        for candidate in candidates:
            print(
                f"{candidate.relative_path}  <- {len(candidate.distfiles)} distfile(s)"
            )
        print("skipped:")
        _print_skips(skipped_reasons)
        print(f"{len(candidates)} candidate ebuild(s)")
        return 0

    try:
        results, lines, skipped_reasons = write_baseline()
    except ProbeUnavailable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\ninterrupted: baseline left untouched", file=sys.stderr)
        return 130

    print(_format_summary(results, skipped_reasons))
    print(f"wrote {len(lines)} entries to {_display(BASELINE_PATH)}")
    return 0


# ---------------------------------------------------------------------------
# Pure-function coverage.  These run in the default suite: they cost
# microseconds and they fail if the classifier or the filter regresses.
# ---------------------------------------------------------------------------

requires_probe = pytest.mark.skipif(
    not probe_enabled(),
    reason=f"{OPT_IN_ENV_VAR}=1 not set (the probe unpacks sources and takes minutes)",
)


def test_parse_manifest_dists_reads_only_dist_lines():
    text = (
        "DIST foo-1.0.tar.gz 1234 BLAKE2B abc SHA512 def\n"
        "EBUILD foo-1.0.ebuild 99 BLAKE2B abc SHA512 def\n"
        "AUX foo.conf 12 BLAKE2B abc SHA512 def\n"
        "DIST bar-2.0.tar.gz 5 BLAKE2B abc SHA512 def\n"
    )

    assert parse_manifest_dists(text) == {"foo-1.0.tar.gz", "bar-2.0.tar.gz"}


def test_manifest_dists_missing_file_is_empty(tmp_path):
    assert manifest_dists(tmp_path) == set()


def test_version_match_requires_a_whole_version_number():
    assert version_mentioned("argocd-cli-3.6.6.tar.gz", "3.6.6")
    assert version_mentioned("mcp-forge-v0.24.2.tar.gz", "0.24.2")
    assert version_mentioned("grafana-image-renderer-5.12.14", "5.12.14")

    assert not version_mentioned("argocd-cli-3.6.60.tar.gz", "3.6.6")
    assert not version_mentioned("argocd-cli-3.6.6.tar.gz", "3.6")
    assert not version_mentioned("argocd-cli-4.6.6.tar.gz", "3.6.6")
    assert not version_mentioned("anything.tar.gz", "")


def test_candidate_reason_excludes_sources_without_distfiles():
    reason = candidate_reason(
        'EGIT_REPO_URI="https://example.invalid/repo.git"', set(), set(), "1.0"
    )
    assert "git-r3 sources" in reason

    reason = candidate_reason("inherit git-r3\n", set(), set(), "1.0")
    assert "git-r3 sources" in reason

    assert candidate_reason("", set(), set(), "1.0") == "no DIST entries in Manifest"
    assert (
        candidate_reason("", set(), {"foo-1.0.tar.gz"}, "1.0")
        == "no distfile present in DISTDIR"
    )


def test_candidate_reason_accepts_version_matches_and_complete_sets():
    declared = {"foo-1.0.tar.gz", "crate-0.1.0.crate"}
    assert candidate_reason("", {"foo-1.0.tar.gz"}, declared, "1.0") == ""
    # Every declared distfile is present: no version in the names, still fine.
    assert candidate_reason("", set(declared), declared, "1.0") == ""


def test_candidate_reason_rejects_a_stale_version():
    declared = {"argocd-cli-3.5.4.tar.gz", "argocd-cli-3.6.6.tar.gz"}
    reason = candidate_reason("", {"argocd-cli-3.6.6.tar.gz"}, declared, "3.5.4")
    assert "only unrelated distfiles present" in reason


def test_ebuild_identity_parses_revisions():
    ebuild = OVERLAY_ROOT / "app-benchmarks" / "wrk" / "wrk-4.1.0-r2.ebuild"
    assert ebuild_identity(ebuild) == ("app-benchmarks/wrk-4.1.0-r2", "wrk", "4.1.0")

    ebuild = OVERLAY_ROOT / "dev-util" / "opencode2" / "opencode2-2.5.1.ebuild"
    assert ebuild_identity(ebuild) == ("dev-util/opencode2-2.5.1", "opencode2", "2.5.1")


SUCCESS_LOG = """
>>> Unpacking source...
>>> Source unpacked in /tmp/work
>>> Preparing source in /tmp/work/foo-1.0 ...
>>> Source prepared.
"""

UNPACK_LOG = """
>>> Unpacking source...
!!! A file is not listed in the Manifest: '/tmp/x'
"""

PREPARE_LOG = """
>>> Unpacking source...
>>> Source unpacked in /tmp/work
>>> Preparing source in /tmp/work/foo-1.0 ...
 * Applying foo-1.0-fix.patch ...
!!! Failed to apply 'foo-1.0-fix.patch'
"""

MISSING_LOG = """
>>> Downloading 'https://example.invalid/foo-1.0.tar.gz'
!!! Couldn't download 'foo-1.0.tar.gz'. Aborting.
"""


def test_classify_success_is_a_pass():
    result = classify("cat/foo-1.0", "cat/foo/foo-1.0.ebuild", SUCCESS_LOG, 0)

    assert result.outcome is Outcome.PASS
    assert result.phase == "prepare"
    assert not result.failed


def test_classify_prepare_failure_names_the_phase_and_the_reason():
    result = classify("cat/foo-1.0", "cat/foo/foo-1.0.ebuild", PREPARE_LOG, 1)

    assert result.outcome is Outcome.FAIL
    assert result.phase == "prepare"
    assert "Failed to apply" in result.reason
    assert "foo-1.0-fix.patch" in result.reason


def test_classify_unpack_failure_names_the_phase():
    result = classify("cat/foo-1.0", "cat/foo/foo-1.0.ebuild", UNPACK_LOG, 1)

    assert result.outcome is Outcome.FAIL
    assert result.phase == "unpack"
    assert "not listed in the Manifest" in result.reason


def test_classify_missing_distfile_is_a_skip_not_a_failure():
    result = classify("cat/foo-1.0", "cat/foo/foo-1.0.ebuild", MISSING_LOG, 1)

    assert result.outcome is Outcome.SKIP
    assert not result.failed
    assert result.reason == "distfile not present in DISTDIR"


def test_classify_timeout_is_a_failure():
    result = classify(
        "cat/foo-1.0",
        "cat/foo/foo-1.0.ebuild",
        ">>> Preparing source in /tmp/work ...",
        1,
        timed_out=True,
        timeout=42,
    )

    assert result.outcome is Outcome.FAIL
    assert result.phase == "prepare"
    assert result.reason == "timed out after 42s"


def test_classify_reason_strips_portage_colour_codes():
    log = "\x1b[31m!!!\x1b[0m eapply_user failed\n"
    result = classify("cat/foo-1.0", "cat/foo/foo-1.0.ebuild", log, 1)

    assert result.reason == "eapply_user failed"


MODERN_PREPARE_LOG = """
 * Applying redis-5.0-shared.patch ...
Hunk #1 FAILED at 29.
1 out of 2 hunks FAILED -- saving rejects to file src/Makefile.rej
\x1b[31;01m*\x1b[0m ERROR: dev-db/redis-8.12.2::haven-overlay failed (prepare phase):
 *   patch '-p1' '-f' '-g0' '--no-backup-if-mismatch' failed with '/tmp/w/files/redis-5.0-shared.patch'
 *
 * Call stack:
 *               ebuild.sh, line  161:  Called src_prepare
"""

MODERN_DEPEND_LOG = """
error: could not lock config file /etc/gitconfig: Permission denied
 * ERROR: dev-python/foo-1.0::haven-overlay failed (depend phase):
 *   Invalid implementation in PYTHON_COMPAT: python3_15
 *
 * Call stack:
"""


def test_classify_reads_modern_portage_error_block():
    result = classify(
        "dev-db/redis-8.12.2", "dev-db/redis/redis-8.12.2.ebuild", MODERN_PREPARE_LOG, 1
    )

    assert result.outcome is Outcome.FAIL
    assert result.phase == "prepare"
    # The quoted absolute path is shortened to a basename, so the reason is
    # host independent and groups cleanly in the summary.
    assert result.reason == (
        "patch '-p1' '-f' '-g0' '--no-backup-if-mismatch' "
        "failed with 'redis-5.0-shared.patch'"
    )


def test_classify_reads_the_failing_phase_from_the_error_block():
    result = classify(
        "dev-python/foo-1.0", "dev-python/foo/foo-1.0.ebuild", MODERN_DEPEND_LOG, 1
    )

    assert result.phase == "depend"
    assert result.reason == "Invalid implementation in PYTHON_COMPAT: python3_15"


def test_reason_never_reports_the_gitconfig_lock_noise():
    log = "error: could not lock config file /etc/gitconfig: Permission denied\n"

    assert _NOISE_RE.search(_clean_lines(log)[0])
    assert "gitconfig" not in classify("cat/x-1.0", "cat/x/x-1.0.ebuild", log, 1).reason


NO_MESSAGE_LOG = """
mv: cannot move '/tmp/w/package' to a subdirectory of itself, '/tmp/w/package/package'
\x1b[31;01m*\x1b[0m ERROR: dev-nodejs/undici-types-8.14.1::haven-overlay failed (unpack phase):
\x1b[31;01m*\x1b[0m   (no error message)
\x1b[31;01m*\x1b[0m
\x1b[31;01m*\x1b[0m Call stack:
\x1b[31;01m*\x1b[0m   ebuild.sh, line  161:  Called src_unpack
\x1b[31;01m*\x1b[0m The specific snippet of code:
\x1b[31;01m*\x1b[0m           mv "${WORKDIR}/package" "${S}" || die;
"""


def test_reason_falls_back_to_the_failing_command_when_portage_has_no_message():
    result = classify(
        "dev-nodejs/undici-types-8.14.1",
        "dev-nodejs/undici-types/undici-types-8.14.1.ebuild",
        NO_MESSAGE_LOG,
        1,
    )

    assert result.phase == "unpack"
    assert result.reason.startswith("mv: cannot move")
    assert "(no error message)" not in result.reason


def test_reason_falls_back_to_the_die_snippet_when_nothing_precedes_the_error():
    log = (
        " * ERROR: cat/foo-1.0::haven-overlay failed (prepare phase):\n"
        " *   (no error message)\n"
        " * The specific snippet of code:\n"
        ' *   die "no usable sources";\n'
    )
    result = classify("cat/foo-1.0", "cat/foo/foo-1.0.ebuild", log, 1)

    assert result.reason == 'die "no usable sources";'


def test_baseline_key_is_the_cpv():
    result = classify("cat/foo-1.0", "cat/foo/foo-1.0.ebuild", PREPARE_LOG, 1)
    assert baseline_key(result) == "cat/foo-1.0"


def test_ratchet_comparison_reports_only_the_delta():
    known = classify("cat/known-1.0", "cat/known/known-1.0.ebuild", PREPARE_LOG, 1)
    fresh = classify("cat/fresh-1.0", "cat/fresh/fresh-1.0.ebuild", PREPARE_LOG, 1)
    passing = classify(
        "cat/passing-1.0", "cat/passing/passing-1.0.ebuild", SUCCESS_LOG, 0
    )
    skipped = classify(
        "cat/skipped-1.0", "cat/skipped/skipped-1.0.ebuild", MISSING_LOG, 1
    )

    results = [known, fresh, passing, skipped]
    assert new_failures(results, ["cat/known-1.0"]) == [fresh]
    assert stale_baseline_lines(results, ["cat/known-1.0", "cat/gone-1.0"]) == [
        "cat/gone-1.0"
    ]
    assert baseline_lines(results) == ["cat/fresh-1.0", "cat/known-1.0"]


def test_probe_environment_disables_fetching():
    env = probe_environment(Path("/tmp/workspace"), base={"PATH": "/usr/bin"})

    assert env["PORTAGE_TMPDIR"] == "/tmp/workspace"
    assert env["FETCHCOMMAND"] == _DISABLED_FETCH
    assert env["RESUMECOMMAND"] == _DISABLED_FETCH
    # Portage rejects a FETCHCOMMAND without the ${FILE} placeholder.
    assert "${FILE}" in env["FETCHCOMMAND"]
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["PATH"] == "/usr/bin"


def test_baseline_file_is_sorted_and_unique():
    """Runs in the default suite: the committed baseline must stay well-formed."""
    assert BASELINE_PATH.is_file(), (
        f"missing baseline {_display(BASELINE_PATH)}; generate it with:\n"
        f"  python3 {_display(Path(__file__))} --write-baseline"
    )
    lines = load_baseline()

    duplicates = sorted(line for line, count in Counter(lines).items() if count > 1)
    assert (
        not duplicates
    ), f"duplicate line(s) in {_display(BASELINE_PATH)}:\n" + "\n".join(
        f"  {line}" for line in duplicates
    )
    # Codepoint order, not locale collation: the generator sorts the same way,
    # so this is deterministic across hosts.
    assert lines == sorted(lines), (
        f"{_display(BASELINE_PATH)} is not sorted; regenerate it with:\n"
        f"  python3 {_display(Path(__file__))} --write-baseline"
    )


@requires_probe
def test_no_new_prepare_failures():
    """Fail only on ebuilds that are not in the committed baseline."""
    try:
        results = all_results()
    except ProbeUnavailable as exc:
        pytest.skip(f"probe unavailable: {exc}")
    baseline = load_baseline()

    if strict_mode():
        failed = failures(results)
        assert not failed, (
            f"{STRICT_ENV_VAR}=1: {len(failed)} ebuild(s) do not reach "
            f"src_install (baseline ignored):\n"
            + "\n".join(_failure_report(result) for result in failed)
        )
        return

    new = new_failures(results, baseline)
    assert not new, (
        f"{len(new)} NEW ebuild(s) do not reach src_install (not in "
        f"{_display(BASELINE_PATH)}):\n"
        + "\n".join(_failure_report(result) for result in new)
        + "\n\nFix each ebuild. If it is pre-existing breakage owned by another "
        "change, accept it explicitly and regenerate the baseline with:\n"
        f"  python3 {_display(Path(__file__))} --write-baseline"
    )


@requires_probe
def test_baseline_entries_still_reproduce():
    """Fail when a baseline line no longer reproduces, so the baseline cannot rot."""
    if strict_mode():
        pytest.skip(f"{STRICT_ENV_VAR}=1 ignores the baseline")

    try:
        results = all_results()
    except ProbeUnavailable as exc:
        pytest.skip(f"probe unavailable: {exc}")
    stale = stale_baseline_lines(results, load_baseline())

    assert not stale, (
        f"{len(stale)} baseline line(s) no longer reproduce; delete these "
        f"line(s) from {_display(BASELINE_PATH)}:\n"
        + "\n".join(f"  {line}" for line in stale)
    )


def _failure_report(result: ProbeResult) -> str:
    """One failure, with the log an operator needs to diagnose it."""
    lines = _clean_lines(result.log)
    start = next(
        (index for index, line in enumerate(lines) if _ERROR_LINE_RE.match(line)),
        None,
    )
    if start is None:
        excerpt = [line for line in lines if line.strip()][-8:]
    else:
        # A few lines of context before the error block, then the block itself:
        # the trailing "for more information" boilerplate is not diagnostic.
        excerpt = [
            line for line in lines[max(0, start - 4) : start + 7] if line.strip()
        ]
    return f"  {result}\n" + "\n".join(f"      {line.strip()}" for line in excerpt)


if __name__ == "__main__":
    raise SystemExit(main())
