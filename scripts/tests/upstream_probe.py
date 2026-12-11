"""Tell "the upstream has nothing there" apart from "I could not look".

Why this module exists
----------------------
The overlay's PyPI-backed guards used to answer both questions with ``None``::

    def _pypi_info(package, version):
        try:
            ...
        except Exception:
            return None

``except Exception`` collapsed every transport failure (DNS, TLS, timeout,
connection refused, 429 rate limiting, 5xx) into the same answer as a genuine
404, so a broken resolver reported 44 healthy ebuilds as "not on PyPI"
(observed 2026-12-11: ``pypi.org`` did not resolve for the CPython resolver
while ``curl`` fetched the same JSON with HTTP 200).

The split enforced here
-----------------------
``ABSENT``      PyPI answered definitively that the release is not there:
                HTTP 404, HTTP 410, or a 200 whose well-formed body carries no
                release metadata.  Callers see ``None`` and their assertion
                fires — a real finding.

``UNAVAILABLE`` The question was never answered: DNS, TLS, timeout, refused
                connection, any status other than 2xx/404/410 (429 and 5xx
                included), or a 200 body that will not parse.  Callers get
                :class:`UpstreamUnavailable`.  It is never reported as absence.

Network policy
--------------
These guards validate ebuild metadata against live upstream services, so they
are network-dependent by nature; a failure to reach PyPI says nothing about the
ebuild.  The default is therefore to **skip with the transport failure named**,
which is honest (neither passed nor "missing") and keeps an offline
``pytest scripts/tests/`` green.  Set ``HAVEN_OVERLAY_NET_STRICT=1`` to fail
instead — for CI that believes it has network, where a silent skip would hide a
broken egress path.  The strict switch mirrors the tree's existing
``PATCH_FILES_STRICT`` convention.

Point ``HAVEN_OVERLAY_PYPI_BASE_URL`` at a stub to exercise the same code paths
without the network (see ``test_upstream_probe.py``).
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from http.client import HTTPException
from typing import Any, Final
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pytest

DEFAULT_TIMEOUT: Final[float] = 15.0

STRICT_ENV_VAR: Final[str] = "HAVEN_OVERLAY_NET_STRICT"
PYPI_BASE_URL_ENV_VAR: Final[str] = "HAVEN_OVERLAY_PYPI_BASE_URL"
DEFAULT_PYPI_BASE_URL: Final[str] = "https://pypi.org"

USER_AGENT: Final[str] = (
    "Mozilla/5.0 (X11; Linux x86_64) haven-overlay-scripts-tests/1.0"
)

#: Statuses that answer "there is nothing there".  Deliberately narrow: every
#: other non-2xx status is a failure to answer, not an answer.
ABSENT_STATUSES: Final[frozenset[int]] = frozenset({404, 410})

OUTCOME_OK: Final[str] = "ok"
OUTCOME_ABSENT: Final[str] = "absent"
OUTCOME_UNAVAILABLE: Final[str] = "unavailable"

#: Preference order when two probes of one URL disagree.  A success wins over a
#: definitive absence (servers that 404 on ``HEAD`` but serve ``GET``), and a
#: definitive absence wins over "could not look".
_OUTCOME_RANK: Final[dict[str, int]] = {
    OUTCOME_OK: 2,
    OUTCOME_ABSENT: 1,
    OUTCOME_UNAVAILABLE: 0,
}


class UpstreamUnavailable(RuntimeError):
    """A lookup could not be completed, so absence was NOT established.

    Attributes
    ----------
    url:
        The URL that could not be read.
    detail:
        The transport failure in human terms (``gaierror(-2, ...)``,
        ``HTTP 429 Rate limited``, ``connection refused``).
    status:
        The HTTP status when one was received, else ``None``.
    """

    def __init__(self, url: str, detail: str, *, status: int | None = None) -> None:
        super().__init__(f"{url}: {detail}")
        self.url = url
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class FetchOutcome:
    """The classification of one URL probe."""

    url: str
    outcome: str
    detail: str = ""
    status: int | None = None

    @property
    def ok(self) -> bool:
        return self.outcome == OUTCOME_OK

    @property
    def absent(self) -> bool:
        return self.outcome == OUTCOME_ABSENT

    @property
    def unavailable(self) -> bool:
        return self.outcome == OUTCOME_UNAVAILABLE

    def describe(self) -> str:
        bits = [self.outcome]
        if self.status is not None:
            bits.append(f"HTTP {self.status}")
        if self.detail:
            bits.append(self.detail)
        return " ".join(bits)


def net_strict() -> bool:
    """True when unreachability must fail rather than skip."""
    return os.environ.get(STRICT_ENV_VAR) == "1"


# --------------------------------------------------------------------------- #
# One transport primitive: every classification decision flows through it.
# --------------------------------------------------------------------------- #


def _request(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    method: str = "GET",
    headers: Mapping[str, str] | None = None,
) -> tuple[int, bytes]:
    """Perform one request, returning ``(status, body)``.

    Raises
    ------
    UpstreamUnavailable
        For every failure that prevents reading a status line: DNS, TLS,
        timeout, refused connection, an unreadable body, or a truncated read.
    """
    request_headers = {"User-Agent": USER_AGENT}
    if headers:
        request_headers.update(headers)
    request = Request(url, method=method, headers=request_headers)
    try:
        with urlopen(request, timeout=timeout) as response:
            return int(response.status), response.read()
    except HTTPError as exc:
        # A status line WAS received: hand it to the caller to classify.
        try:
            body = exc.read()
        except (OSError, HTTPException):
            body = b""
        return int(exc.code), body
    except URLError as exc:
        raise UpstreamUnavailable(url, f"transport failure: {exc.reason!r}") from exc
    except (OSError, HTTPException) as exc:
        raise UpstreamUnavailable(
            url, f"transport failure: {type(exc).__name__}: {exc}"
        ) from exc


def _classify(url: str, status: int, detail: str = "") -> FetchOutcome:
    if 200 <= status < 400:
        return FetchOutcome(url, OUTCOME_OK, detail, status)
    if status in ABSENT_STATUSES:
        return FetchOutcome(url, OUTCOME_ABSENT, f"HTTP {status}", status)
    reason = detail or f"HTTP {status}"
    return FetchOutcome(url, OUTCOME_UNAVAILABLE, reason, status)


def probe_url(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    method: str = "GET",
    headers: Mapping[str, str] | None = None,
) -> FetchOutcome:
    """Probe one URL and classify the result as ok / absent / unavailable."""
    try:
        status, _ = _request(url, timeout=timeout, method=method, headers=headers)
    except UpstreamUnavailable as exc:
        return FetchOutcome(url, OUTCOME_UNAVAILABLE, exc.detail, exc.status)
    return _classify(url, status)


def best_of(*outcomes: FetchOutcome) -> FetchOutcome:
    """Combine probes of the same URL, preferring the strongest answer."""
    return max(outcomes, key=lambda outcome: _OUTCOME_RANK[outcome.outcome])


def probe_distfile(url: str, *, timeout: float = DEFAULT_TIMEOUT) -> FetchOutcome:
    """Probe a distfile URL: ``HEAD``, then a one-byte ranged ``GET``.

    The fallback exists because some mirrors reject ``HEAD`` (405/403) while
    serving ``GET`` happily — treating that as a dead tarball would be the same
    defect in a different costume.  :func:`best_of` keeps a definitive answer
    over an inconclusive one in both directions.
    """
    head = probe_url(url, timeout=timeout, method="HEAD")
    if head.ok:
        return head
    get = probe_url(url, timeout=timeout, method="GET", headers={"Range": "bytes=0-0"})
    return best_of(head, get)


# --------------------------------------------------------------------------- #
# PyPI release lookups.
# --------------------------------------------------------------------------- #


def pypi_base_url() -> str:
    """The PyPI root to query, honouring ``HAVEN_OVERLAY_PYPI_BASE_URL``."""
    base = os.environ.get(PYPI_BASE_URL_ENV_VAR) or DEFAULT_PYPI_BASE_URL
    return base.rstrip("/")


def pypi_release(
    package: str,
    version: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    base_url: str | None = None,
) -> dict[str, Any] | None:
    """Return the PyPI JSON payload for ``package==version``, or ``None`` if ABSENT.

    Raises
    ------
    UpstreamUnavailable
        When the lookup could not be completed.  Absence is never inferred
        from a failure to communicate.
    """
    base = (base_url or pypi_base_url()).rstrip("/")
    url = f"{base}/pypi/{package}/{version}/json"
    status, body = _request(url, timeout=timeout)
    if status in ABSENT_STATUSES:
        return None
    if not 200 <= status < 400:
        raise UpstreamUnavailable(url, f"HTTP {status}", status=status)
    try:
        payload: Any = json.loads(body)
    except ValueError as exc:
        raise UpstreamUnavailable(
            url, f"unparseable JSON body: {exc}", status=status
        ) from exc
    info = payload.get("info") if isinstance(payload, dict) else None
    if not isinstance(info, dict) or not info.get("version"):
        # A 200 that carries no release metadata is a well-formed answer
        # saying "there is no such release here".
        return None
    return payload


def pypi_release_or_skip(
    package: str,
    version: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    base_url: str | None = None,
) -> dict[str, Any] | None:
    """``pypi_release`` for a test body: skip loudly when PyPI is unreachable.

    ``None`` (ABSENT) is returned unchanged so the caller's existing
    ``assert info is not None`` still fires on a genuine 404.
    """
    try:
        return pypi_release(package, version, timeout=timeout, base_url=base_url)
    except UpstreamUnavailable as exc:
        if net_strict():
            raise
        pytest.skip(
            f"PyPI unreachable, absence not established: {exc.detail} "
            f"[{exc.url}] — set {STRICT_ENV_VAR}=1 to fail instead"
        )


# --------------------------------------------------------------------------- #
# Reporting helpers.
# --------------------------------------------------------------------------- #


def summarise_unreachable(
    outcomes: Mapping[str, FetchOutcome], *, limit: int = 5
) -> str:
    """One line per unreachable URL, naming the transport failure."""
    lines = [
        f"  {url}  ({outcome.describe()})"
        for url, outcome in sorted(outcomes.items())[:limit]
    ]
    if len(outcomes) > limit:
        lines.append(f"  ... and {len(outcomes) - limit} more")
    return "\n".join(lines)
