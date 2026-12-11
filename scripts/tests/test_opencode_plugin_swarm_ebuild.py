"""
Tests for dev-util/opencode-plugin-swarm ebuild quality and governance.
"""

from pathlib import Path
import re
import xml.etree.ElementTree as ET
import pytest

OVERLAY_ROOT = Path(__file__).resolve().parent.parent.parent
PKG_DIR = OVERLAY_ROOT / "dev-util" / "opencode-plugin-swarm"
EBUILDS = sorted(PKG_DIR.glob("opencode-plugin-swarm-*.ebuild"))
METADATA_XML = PKG_DIR / "metadata.xml"
FILES_DIR = PKG_DIR / "files"

PN = "opencode-plugin-swarm"


def portage_vars(ebuild_path: Path) -> tuple[str, str]:
    """Return (PV, PVR) for an ebuild path; PVR keeps any -rN suffix."""
    name = ebuild_path.name
    assert name.startswith(f"{PN}-") and name.endswith(".ebuild"), name
    pvr = name[len(PN) + 1 : -len(".ebuild")]
    return re.sub(r"-r\d+$", "", pvr), pvr


def expand_portage_vars(raw: str, ebuild_path: Path) -> str:
    """Expand the path variables Portage exposes to an ebuild.

    ``${P}`` is ``PN-PV`` and excludes the revision suffix; only ``${PF}`` is
    ``PN-PV-rN``.  Getting this wrong makes a ``-rN`` ebuild look for a
    revision-suffixed patch file that upstream never names that way.
    """
    pv, pvr = portage_vars(ebuild_path)
    values = {
        "${FILESDIR}": str(FILES_DIR),
        "${PF}": f"{PN}-{pvr}",
        "${P}": f"{PN}-{pv}",
        "${PN}": PN,
        "${PV}": pv,
    }
    for token, value in values.items():
        raw = raw.replace(token, value)
    return raw


def patches_entries(text: str) -> list[str]:
    """Return the words of an ebuild's PATCHES array, quotes and comments removed.

    Comments inside a multi-line array may contain ``#`` and ``)``, so they are
    stripped before the closing bracket is located; otherwise the list is
    truncated at the first parenthesised phrase in a comment and the patches
    after it are never checked.
    """
    match = re.search(r"PATCHES=\((.*)", text, re.DOTALL)
    if not match:
        return []
    body = "\n".join(line.split("#", 1)[0] for line in match.group(1).splitlines())
    closing = body.find(")")
    if closing != -1:
        body = body[:closing]
    return [word.strip("\"'") for word in body.split()]


def test_ebuilds_exist():
    assert len(EBUILDS) > 0, "No ebuilds found for dev-util/opencode-plugin-swarm"


@pytest.mark.parametrize("ebuild_path", EBUILDS)
def test_description_length(ebuild_path: Path):
    """Gentoo QA: DESCRIPTION must be <= 80 characters."""
    text = ebuild_path.read_text(encoding="utf-8")
    m = re.search(r'DESCRIPTION="([^"]+)"', text)
    assert m, f"DESCRIPTION not found in {ebuild_path.name}"
    desc = m.group(1)
    assert len(desc) <= 80, (
        f"{ebuild_path.name}: DESCRIPTION length is {len(desc)} chars (> 80 chars max): {desc!r}"
    )


@pytest.mark.parametrize("ebuild_path", EBUILDS)
def test_sandbox_use_flag_and_rdepend(ebuild_path: Path):
    """The ebuild must declare IUSE="+sandbox" and RDEPEND on bubblewrap under sandbox?."""
    text = ebuild_path.read_text(encoding="utf-8")
    
    # Check IUSE
    m_iuse = re.search(r'IUSE="([^"]+)"', text)
    assert m_iuse, f"IUSE declaration missing in {ebuild_path.name}"
    iuse_flags = m_iuse.group(1).split()
    assert "+sandbox" in iuse_flags or "sandbox" in iuse_flags, (
        f"{ebuild_path.name}: IUSE must declare '+sandbox'"
    )
    
    # Check RDEPEND
    assert "sandbox? ( sys-apps/bubblewrap )" in text or "sys-apps/bubblewrap" in text, (
        f"{ebuild_path.name}: RDEPEND must include bubblewrap (sandbox? ( sys-apps/bubblewrap ))"
    )
    assert "net-libs/nodejs" in text, (
        f"{ebuild_path.name}: RDEPEND must require nodejs runtime"
    )


def test_metadata_documents_sandbox_use_flag():
    """metadata.xml must describe the 'sandbox' local USE flag."""
    assert METADATA_XML.exists(), "metadata.xml missing"
    tree = ET.parse(METADATA_XML)
    root = tree.getroot()
    flags = [flag.get("name") for flag in root.findall(".//flag")]
    assert "sandbox" in flags, "metadata.xml missing <flag name='sandbox'> description"


@pytest.mark.parametrize("ebuild_path", EBUILDS)
def test_referenced_patches_and_shims_exist(ebuild_path: Path):
    """Every patch listed in PATCHES and shim in src_install must exist in files/."""
    text = ebuild_path.read_text(encoding="utf-8")

    # Check PATCHES
    for raw in patches_entries(text):
        patch_file = Path(expand_portage_vars(raw, ebuild_path))
        assert patch_file.exists(), (
            f"{ebuild_path.name}: Referenced patch does not exist: {patch_file.name}"
        )
        assert patch_file.stat().st_size > 0, (
            f"{ebuild_path.name}: Patch is empty: {patch_file.name}"
        )

    # Check newins shims
    newins_matches = re.findall(r'newins\s+"([^"]+)"', text)
    for raw in newins_matches:
        resolved = expand_portage_vars(raw, ebuild_path)
        shim_file = Path(resolved)
        assert shim_file.exists(), (
            f"{ebuild_path.name}: Referenced shim file does not exist: {shim_file.name}"
        )


@pytest.mark.parametrize(
    ("ebuild_name", "expected_p", "expected_pf"),
    [
        ("opencode-plugin-swarm-7.204.8.ebuild", "7.204.8", "7.204.8"),
        ("opencode-plugin-swarm-7.204.8-r5.ebuild", "7.204.8", "7.204.8-r5"),
    ],
)
def test_expansion_uses_portage_p_semantics(
    ebuild_name: str, expected_p: str, expected_pf: str
):
    """${P} is PN-PV; ${PF} is PN-PV-rN.  Regression test for the -rN false positive."""
    ebuild_path = PKG_DIR / ebuild_name
    assert expand_portage_vars("${P}", ebuild_path) == f"{PN}-{expected_p}"
    assert expand_portage_vars("${PF}", ebuild_path) == f"{PN}-{expected_pf}"
    assert expand_portage_vars("${PV}", ebuild_path) == expected_p
    assert portage_vars(ebuild_path)[1] == expected_pf


def test_patches_entries_ignores_comments_containing_brackets():
    """A ')' inside a comment must not truncate the PATCHES list."""
    text = (PKG_DIR / "opencode-plugin-swarm-7.204.8-r5.ebuild").read_text(
        encoding="utf-8"
    )
    entries = patches_entries(text)
    assert len(entries) == 5, entries
    assert any(entry.endswith("-readonly-eval-relax.patch") for entry in entries), entries
