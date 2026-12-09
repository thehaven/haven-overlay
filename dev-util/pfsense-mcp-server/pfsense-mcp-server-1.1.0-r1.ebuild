# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

DISTUTILS_USE_PEP517=setuptools
PYTHON_COMPAT=( python3_{12..15} )

inherit distutils-r1

# Upstream installs a top-level package named "src", which collides with any
# other distribution shipping the same generic name. This patch moves the code
# to canonical src-layout (src/pfsense_mcp_server/).
# Submitted upstream: https://github.com/gensecaihq/pfsense-mcp-server/pull/100
PATCHES=( "${FILESDIR}/${P}-src-layout.patch" )

DESCRIPTION="MCP server for pfSense firewall management via the REST API v2"
HOMEPAGE="https://github.com/gensecaihq/pfsense-mcp-server"
# Upstream is not on PyPI: the PyPI name "pfsense-mcp-server" belongs to an
# unrelated project (upstream pyproject.toml states this explicitly). Fetch the
# GitHub tag archive instead.
SRC_URI="https://github.com/gensecaihq/pfsense-mcp-server/archive/refs/tags/v${PV}.tar.gz -> ${P}.tar.gz"

LICENSE="MIT"
SLOT="0"
KEYWORDS="~amd64"

# Upstream's suite imports the optional `gcf` extra (gcf-python[fastmcp]),
# which is not packaged in this overlay or in ::gentoo, and needs
# pytest-asyncio with asyncio_mode=auto. Not wired up as test? BDEPEND.
RESTRICT="test"

# httpx is deprecated in the master tree (profiles/package.deprecated) but is
# upstream-mandated and the only module-compatible provider here: httpx2
# installs the `httpx2` module, not `httpx`.
RDEPEND="
	>=dev-python/fastmcp-3.4.7[${PYTHON_USEDEP}]
	<dev-python/fastmcp-4[${PYTHON_USEDEP}]
	>=dev-python/httpx-0.27[${PYTHON_USEDEP}]
	<dev-python/httpx-1[${PYTHON_USEDEP}]
	>=dev-python/mcp-1.24.0[${PYTHON_USEDEP}]
	<dev-python/mcp-2[${PYTHON_USEDEP}]
	>=dev-python/python-dotenv-1.0[${PYTHON_USEDEP}]
"
BDEPEND=">=dev-python/setuptools-68[${PYTHON_USEDEP}]"

pkg_postinst() {
	elog "To add this MCP server to your AI clients:"
	elog ""
	elog "  Claude Desktop (~/.config/Claude/claude_desktop_config.json):"
	elog "    \"${PN}\": {"
	elog "      \"command\": \"/usr/bin/pfsense-mcp-server\","
	elog "      \"env\": {"
	elog "        \"PFSENSE_URL\": \"https://pfsense.example.lan\","
	elog "        \"PFSENSE_API_KEY\": \"<your-api-key>\""
	elog "      }"
	elog "    }"
	elog ""
	elog "  OpenCode (~/.config/opencode/opencode.jsonc):"
	elog "    \"${PN}\": {"
	elog "      \"type\": \"local\","
	elog "      \"command\": [\"/usr/bin/pfsense-mcp-server\"],"
	elog "      \"environment\": {"
	elog "        \"PFSENSE_URL\": \"https://pfsense.example.lan\","
	elog "        \"PFSENSE_API_KEY\": \"<your-api-key>\""
	elog "      },"
	elog "      \"enabled\": true"
	elog "    }"
	elog ""
	elog "  Authentication: set PFSENSE_API_KEY, or PFSENSE_USERNAME plus"
	elog "  PFSENSE_PASSWORD for basic auth. PFSENSE_CA_FILE points at a custom"
	elog "  CA bundle; PFSENSE_VERSION overrides API-version detection."
	elog ""
	elog "  The optional RESPONSE_FORMAT=gcf mode is unavailable because its"
	elog "  dependency (gcf-python[fastmcp]) is not packaged in this overlay."
}
