# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

DISTUTILS_USE_PEP517=setuptools
PYTHON_COMPAT=( python3_{12..15} )
inherit distutils-r1

DESCRIPTION="MCP server for LinkedIn profile, company, and job scraping"
HOMEPAGE="https://github.com/stickerdaniel/linkedin-mcp-server"
SRC_URI="https://github.com/stickerdaniel/linkedin-mcp-server/archive/v${PV}.tar.gz -> ${P}.tar.gz"
# The GitHub archive for repo "linkedin-mcp-server" unpacks to
# linkedin-mcp-server-${PV}, not the PN-based ${P} Portage assumes by default.
S="${WORKDIR}/linkedin-mcp-server-${PV}"

LICENSE="Apache-2.0"
SLOT="0"
KEYWORDS="~amd64"
RESTRICT="network-sandbox test"
# network-sandbox: patchright downloads Chromium at runtime (~150MB)
# test: requires LinkedIn credentials and browser automation

python_test() {
	# Auto-generated import check
	local mod candidates
	# Normalize PN by replacing - with _
	local norm_pn="${PN//-/_}"
	# Strip mcp-server- and mcp- prefixes
	local suffix="${PN#mcp-server-}"
	suffix="${suffix#mcp-}"
	local norm_suffix="${suffix//-/_}"

	# PN derivation yields mcp_server_linkedin/linkedin; real module is:
	candidates=(
		"linkedin_mcp_server"
	)

	for mod in "${candidates[@]}"; do
		einfo "Checking import of ${mod}..."
		if ${EPYTHON} -c "import ${mod}" 2>/dev/null; then
			einfo "✅ Import successful: ${mod}"
			return 0
		fi
	done
	die "❌ Import test failed: none of the candidates (${candidates[*]}) could be imported"
}

# Upstream 4.32.0 (pyproject.toml) declares 14 runtime dependencies, 13 of them
# Linux-relevant (pywin32>=312 is Windows-only). This block mirrors that list and
# keeps upstream's ecosystem caps as separate upper-bound atoms:
#
#   fastmcp>=4.2.0,<4.3.0
#   httpx2>=2.16.2,<2.17.0
#   mcp>=2.3.0,<2.4.0
#
# Upstream's own comment calls those caps a "stop at the next minor" policy for
# uvx users rather than a proven API limit (docs/decisions/
# 2026-11-17-cap-the-mcp-ecosystem-at-the-next-minor.md), so they are honoured
# here while the floors follow measured compatibility.
#
# fastmcp floor is 4.1.3, not upstream's 4.2.0: 4.1.3 is the newest fastmcp in
# the tree, and a venv install of this sdist against exactly fastmcp 4.1.3,
# mcp 2.3.0 and httpx2 2.16.2 imports all 112 linkedin_mcp_server submodules and
# builds the application (create_mcp_server() -> FastMCP, 27 tools registered)
# with no error. Evidence: .scratch-linkedin-4.32.0/, 2026-12-09. fastmcp 4.2.0
# does not exist in the tree, so honouring upstream's floor literally would keep
# 4.32.0 uninstallable even after the mask lifts.
#
# NOT INSTALLABLE YET: /etc/portage/package.mask masks >=dev-python/mcp-2.0.0
# (line 20) and >=dev-python/fastmcp-4.0.0 (line 22), so every resolution of this
# atom fails with "masked by: package.mask" until the mcp 2.x cutover unmasks
# them. The ebuild states the real dependency set rather than an installable but
# broken one: the old RDEPEND (fastmcp>=3.0.0, 4 of 14 deps) resolved, installed
# and then died at import.
RDEPEND="
	>=dev-python/anyio-4.13.0[${PYTHON_USEDEP}]
	>=dev-python/cryptography-50.0.1[${PYTHON_USEDEP}]
	>=dev-python/fastmcp-4.1.3[${PYTHON_USEDEP}]
	<dev-python/fastmcp-4.3[${PYTHON_USEDEP}]
	>=dev-python/httpx2-2.16.2[${PYTHON_USEDEP}]
	<dev-python/httpx2-2.17[${PYTHON_USEDEP}]
	>=dev-python/inquirer-3.4.0[${PYTHON_USEDEP}]
	>=dev-python/mcp-2.3.0[${PYTHON_USEDEP}]
	<dev-python/mcp-2.4[${PYTHON_USEDEP}]
	>=dev-python/opentelemetry-api-1.45.1[${PYTHON_USEDEP}]
	>=dev-python/packaging-26.2[${PYTHON_USEDEP}]
	>=dev-python/patchright-1.55.0[${PYTHON_USEDEP}]
	>=dev-python/pydantic-settings-2.14.2[${PYTHON_USEDEP}]
	>=dev-python/python-dotenv-1.1.1[${PYTHON_USEDEP}]
	>=dev-python/rich-15.0.0[${PYTHON_USEDEP}]
	>=dev-python/starlette-1.3.1[${PYTHON_USEDEP}]
"

src_install() {
	distutils-r1_src_install
	# Upstream ships the console script via [project.scripts] as
	# mcp-server-linkedin; the historical names below are kept as
	# symlinks because client configs and pkg_postinst reference them.
	dosym mcp-server-linkedin /usr/bin/linkedin-mcp-server
	dosym mcp-server-linkedin /usr/bin/linkedin-scraper-mcp
}

pkg_postinst() {
	elog "LinkedIn MCP server provides two entry points:"
	elog "  linkedin-mcp-server  — primary server"
	elog "  linkedin-scraper-mcp — alias for same server"
	elog ""
	elog "Environment variables (optional):"
	elog "  TIMEOUT          — browser page timeout (default: 5000 ms)"
	elog "  TOOL_TIMEOUT     — per-tool timeout (default: 180 s)"
	elog "  CHROME_PATH      — path to Chrome/Chromium executable"
	elog "  USER_DATA_DIR    — browser profile (default: ~/.linkedin-mcp/profile)"
	elog ""
	elog "First run: login with your LinkedIn credentials:"
	elog "  linkedin-mcp-server --login"
	elog ""
	elog "To add this MCP server to your AI clients:"
	elog ""
	elog "  Gemini CLI (~/.gemini/settings.json):"
	elog "    \"${PN}\": {"
	elog "      \"command\": \"/usr/bin/linkedin-mcp-server\","
	elog "      \"args\": []"
	elog "    }"
	elog ""
	elog "  Claude Desktop (~/.config/Claude/claude_desktop_config.json):"
	elog "    \"${PN}\": {"
	elog "      \"command\": \"/usr/bin/linkedin-mcp-server\","
	elog "      \"args\": []"
	elog "    }"
	elog ""
	elog "  OpenCode (~/.config/opencode/opencode.json):"
	elog "    \"${PN}\": {"
	elog "      \"type\": \"local\","
	elog "      \"command\": [\"/usr/bin/linkedin-mcp-server\"],"
	elog "      \"enabled\": true"
	elog "    }"
}
