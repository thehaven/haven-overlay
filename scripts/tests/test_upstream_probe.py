"""Self-tests for ``upstream_probe``: absence must not look like unavailability.

The defect these guard against: a lookup helper that catches every exception
and returns ``None`` reports "the package is not on PyPI" when the truth is
"DNS did not resolve".  Every assertion below pins one half of that split:

* a definitive absence (HTTP 404/410, or a 200 body with no release metadata)
  is reported as ABSENT;
* a transport failure (refused connection, unresolvable host, 5xx, 429,
  unparseable body) raises :class:`UpstreamUnavailable` and never claims
  absence.

All fixtures are local (``127.0.0.1`` / ``.invalid``), so this file passes with
the network unplugged.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import upstream_probe
from upstream_probe import (
    UpstreamUnavailable,
    probe_distfile,
    probe_url,
    pypi_release,
    pypi_release_or_skip,
)

# --------------------------------------------------------------------------- #
# A local stub PyPI: no network, deterministic answers.
# --------------------------------------------------------------------------- #

_STUB_ROUTES: dict[str, tuple[int, bytes]] = {
    "/pypi/present/1.0/json": (
        200,
        json.dumps({"info": {"version": "1.0", "requires_python": ">=3.9"}}).encode(),
    ),
    "/pypi/hollow/1.0/json": (200, json.dumps({"info": {}}).encode()),
    "/pypi/garbage/1.0/json": (200, b"<html>not json</html>"),
    "/pypi/missing/9.9/json": (404, json.dumps({"message": "Not Found"}).encode()),
    "/pypi/gone/9.9/json": (410, b"gone"),
    "/pypi/broken/1.0/json": (500, b"internal error"),
    "/pypi/throttled/1.0/json": (429, b"slow down"),
    "/pypi/forbidden/1.0/json": (403, b"nope"),
    "/distfiles/present.tar.gz": (200, b"tarball"),
    "/distfiles/missing.tar.gz": (404, b"not found"),
}


class _StubHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self._respond()

    def do_HEAD(self) -> None:
        self._respond()

    def _respond(self) -> None:
        status, body = _STUB_ROUTES.get(self.path, (404, b"default not found"))
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        """Silence the default stderr access log."""


@pytest.fixture(scope="module")
def stub_base_url() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


# --------------------------------------------------------------------------- #
# ABSENT: PyPI answered definitively that there is nothing there.
# --------------------------------------------------------------------------- #


def test_404_is_reported_as_absent(stub_base_url: str) -> None:
    assert pypi_release("missing", "9.9", base_url=stub_base_url, timeout=5) is None


def test_410_is_reported_as_absent(stub_base_url: str) -> None:
    assert pypi_release("gone", "9.9", base_url=stub_base_url, timeout=5) is None


def test_200_without_release_metadata_is_reported_as_absent(
    stub_base_url: str,
) -> None:
    """A well-formed body that lacks the version is absence, not a failure."""
    assert pypi_release("hollow", "1.0", base_url=stub_base_url, timeout=5) is None


def test_present_release_returns_the_payload(stub_base_url: str) -> None:
    payload = pypi_release("present", "1.0", base_url=stub_base_url, timeout=5)
    assert payload is not None
    assert payload["info"]["requires_python"] == ">=3.9"


# --------------------------------------------------------------------------- #
# UNAVAILABLE: the lookup could not be completed, so absence is NOT claimed.
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("slug", ["broken", "throttled", "forbidden"])
def test_non_404_http_failures_raise_unavailable(stub_base_url: str, slug: str) -> None:
    """5xx, 429 and 403 all mean "could not look", never "not there"."""
    with pytest.raises(UpstreamUnavailable) as excinfo:
        pypi_release(slug, "1.0", base_url=stub_base_url, timeout=5)
    assert excinfo.value.status is not None
    assert excinfo.value.status in {403, 429, 500}


def test_429_detail_names_rate_limiting(stub_base_url: str) -> None:
    """ "Rate limited" must be visible in the skip reason, not silently absent."""
    with pytest.raises(UpstreamUnavailable) as excinfo:
        pypi_release("throttled", "1.0", base_url=stub_base_url, timeout=5)
    assert "429" in str(excinfo.value)


def test_unparseable_200_body_raises_unavailable(stub_base_url: str) -> None:
    """A truncated/garbage body is a transport problem, not an absence."""
    with pytest.raises(UpstreamUnavailable) as excinfo:
        pypi_release("garbage", "1.0", base_url=stub_base_url, timeout=5)
    assert "JSON" in str(excinfo.value) or "decode" in str(excinfo.value).lower()


def test_connection_refused_raises_unavailable() -> None:
    """Port 1 on loopback is closed: ECONNREFUSED, never "absent"."""
    with pytest.raises(UpstreamUnavailable) as excinfo:
        pypi_release("present", "1.0", base_url="http://127.0.0.1:1", timeout=5)
    assert excinfo.value.status is None


def test_unresolvable_host_raises_unavailable() -> None:
    """``.invalid`` never resolves (RFC 2606): a DNS failure, never "absent"."""
    with pytest.raises(UpstreamUnavailable) as excinfo:
        pypi_release(
            "present", "1.0", base_url="http://no-such-host.invalid", timeout=5
        )
    assert excinfo.value.status is None


# --------------------------------------------------------------------------- #
# The pytest bridge: UNAVAILABLE skips loudly, absence still returns None.
# --------------------------------------------------------------------------- #


def test_skip_message_names_the_transport_failure(
    stub_base_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(upstream_probe.STRICT_ENV_VAR, raising=False)
    with pytest.raises(pytest.skip.Exception) as excinfo:
        pypi_release_or_skip("broken", "1.0", base_url=stub_base_url, timeout=5)
    message = str(excinfo.value)
    assert "HTTP 500" in message
    assert "absence not established" in message


def test_strict_mode_turns_the_skip_into_a_failure(
    stub_base_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CI that believes it has network must not silently skip."""
    monkeypatch.setenv(upstream_probe.STRICT_ENV_VAR, "1")
    with pytest.raises(UpstreamUnavailable):
        pypi_release_or_skip("broken", "1.0", base_url=stub_base_url, timeout=5)


def test_absence_is_not_skipped_even_in_strict_mode(
    stub_base_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real 404 must still reach the caller's assertion in every mode."""
    monkeypatch.setenv(upstream_probe.STRICT_ENV_VAR, "1")
    assert (
        pypi_release_or_skip("missing", "9.9", base_url=stub_base_url, timeout=5)
        is None
    )


# --------------------------------------------------------------------------- #
# probe_distfile / probe_url: the SRC_URI guard's primitive.
# --------------------------------------------------------------------------- #


def test_probe_url_classifies_each_outcome(stub_base_url: str) -> None:
    ok = probe_url(f"{stub_base_url}/distfiles/present.tar.gz", timeout=5)
    absent = probe_url(f"{stub_base_url}/distfiles/missing.tar.gz", timeout=5)
    unavailable = probe_url(f"{stub_base_url}/pypi/broken/1.0/json", timeout=5)
    assert ok.ok and not ok.absent and not ok.unavailable
    assert absent.absent and not absent.ok
    assert unavailable.unavailable and not unavailable.absent


def test_probe_distfile_falls_back_to_ranged_get(stub_base_url: str) -> None:
    outcome = probe_distfile(f"{stub_base_url}/distfiles/present.tar.gz", timeout=5)
    assert outcome.ok


def test_probe_distfile_keeps_a_definitive_404(stub_base_url: str) -> None:
    outcome = probe_distfile(f"{stub_base_url}/distfiles/missing.tar.gz", timeout=5)
    assert outcome.absent, outcome.describe()


def test_probe_distfile_reports_unavailable_not_dead() -> None:
    outcome = probe_distfile("http://no-such-host.invalid/x.tar.gz", timeout=5)
    assert outcome.unavailable, outcome.describe()
    assert not outcome.absent
