"""Regression tests for the opencode v1/v2 packaging split in haven-overlay.

dev-util/opencode and dev-util/opencode-bin track the frozen v1 line; upstream
now publishes the v2 line as full GitHub releases too, so the v1 discover
hooks must exclude v2 tags. nvchecker applies exclude_regex with re.fullmatch
to the raw tag name (prefix stripping happens later), so the regex must match
the whole tag.
"""

from pathlib import Path
import re
import tomllib

import pytest

OVERLAY_ROOT = Path(__file__).resolve().parent.parent.parent

V1_PACKAGES = ["opencode", "opencode-bin"]
V1_HOOKS = [
    OVERLAY_ROOT / "metadata" / "discover-hooks" / "dev-util" / "opencode",
    OVERLAY_ROOT / "metadata" / "discover-hooks" / "dev-util" / "opencode-bin",
]
V2_HOOK = OVERLAY_ROOT / "metadata" / "discover-hooks" / "dev-util" / "opencode2"


def load_hook(hook_path: Path) -> dict:
    with hook_path.open("rb") as handle:
        return tomllib.load(handle)


@pytest.mark.parametrize("package", V1_PACKAGES)
def test_v1_package_has_no_v2_ebuilds(package: str) -> None:
    pkg_dir = OVERLAY_ROOT / "dev-util" / package
    pattern = re.compile(rf"^{re.escape(package)}-(\d+)\.")
    for ebuild in sorted(pkg_dir.glob("*.ebuild")):
        match = pattern.match(ebuild.name)
        assert match is not None, f"unexpected ebuild name: {ebuild.name}"
        major = int(match.group(1))
        assert major < 2, f"{package} must stay on the v1 line, found {ebuild.name}"


@pytest.mark.parametrize("hook", V1_HOOKS, ids=lambda path: path.name)
def test_v1_discover_hook_selects_v1_only(hook: Path) -> None:
    config = load_hook(hook)
    assert config["source"] == "github"
    assert config["use_max_tag"] is True
    assert config["prefix"] == "v"
    exclude_regex = re.compile(config["exclude_regex"])
    assert exclude_regex.fullmatch("v2.6.4"), f"{hook}: v2.6.4 must be excluded"
    assert exclude_regex.fullmatch("v1.19.6") is None, f"{hook}: v1.19.6 must be allowed"


def test_v2_discover_hook_still_selects_v2() -> None:
    config = load_hook(V2_HOOK)
    assert config["use_max_tag"] is True
    exclude_regex = re.compile(config["exclude_regex"])
    assert exclude_regex.fullmatch("v2.6.4") is None, "v2.6.4 must stay selectable for opencode2"
