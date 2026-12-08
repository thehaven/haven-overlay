# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

DISTUTILS_USE_PEP517=hatchling
PYTHON_COMPAT=( python3_{12..14} )

inherit distutils-r1

DESCRIPTION="MCP connector for administering a LiteLLM gateway"
HOMEPAGE="https://github.com/BerriAI/liteadmin-mcp"
# Upstream is not on PyPI (the litellm-admin-mcp distribution has no PyPI
# release), so fetch the GitHub tag archive. The repository is named
# liteadmin-mcp while the distribution name is litellm-admin-mcp, and the
# tarball extracts to liteadmin-mcp-${PV} rather than ${P}.
SRC_URI="https://github.com/BerriAI/liteadmin-mcp/archive/refs/tags/v${PV}.tar.gz -> ${P}.tar.gz"
S="${WORKDIR}/liteadmin-mcp-${PV}"

LICENSE="MIT"
SLOT="0"
KEYWORDS="~amd64"

# Upstream pins httpx2==2.13.0. That patch release is not packaged in ::gentoo
# (the lowest available version is 2.13.1), so the lower bound starts at
# 2.13.1. The upstream test suite passes unchanged against 2.13.1.
RDEPEND="
	>=dev-python/httpx2-2.13.1[${PYTHON_USEDEP}]
	<dev-python/httpx2-3[${PYTHON_USEDEP}]
	>=dev-python/jsonschema-4.26.0[${PYTHON_USEDEP}]
	<dev-python/jsonschema-5[${PYTHON_USEDEP}]
	>=dev-python/mcp-2.2.0[${PYTHON_USEDEP}]
	<dev-python/mcp-2.3[${PYTHON_USEDEP}]
	>=dev-python/uvicorn-0.30[${PYTHON_USEDEP}]
	<dev-python/uvicorn-1[${PYTHON_USEDEP}]
"

# Upstream's test extra pins pytest, pytest-asyncio and aiohttp; pytest itself
# comes from distutils_enable_tests. The suite also imports anyio and httpx2
# directly -- httpx2 arrives through RDEPEND, anyio is listed here rather than
# relying on mcp's transitive dependency.
BDEPEND="
	test? (
		dev-python/anyio[${PYTHON_USEDEP}]
		>=dev-python/aiohttp-3.14.3[${PYTHON_USEDEP}]
		>=dev-python/pytest-asyncio-1.4.0[${PYTHON_USEDEP}]
	)
"

# The suite drives async tests through pytest-asyncio's asyncio_mode=auto
# (set in pyproject.toml), so load that plugin explicitly rather than relying
# on ambient entry-point autoloading.
EPYTEST_PLUGINS=( pytest-asyncio )

distutils_enable_tests pytest

pkg_postinst() {
	elog "To add this MCP server to your AI clients:"
	elog ""
	elog "  Claude Desktop (~/.config/Claude/claude_desktop_config.json):"
	elog "    \"${PN}\": {"
	elog "      \"command\": \"/usr/bin/litellm-admin-mcp\","
	elog "      \"env\": {"
	elog "        \"LITELLM_BASE_URL\": \"https://litellm.example.lan\","
	elog "        \"LITELLM_API_KEY\": \"<your-admin-key>\""
	elog "      }"
	elog "    }"
	elog ""
	elog "  OpenCode (~/.config/opencode/opencode.jsonc):"
	elog "    \"${PN}\": {"
	elog "      \"type\": \"local\","
	elog "      \"command\": [\"/usr/bin/litellm-admin-mcp\"],"
	elog "      \"environment\": {"
	elog "        \"LITELLM_BASE_URL\": \"https://litellm.example.lan\","
	elog "        \"LITELLM_API_KEY\": \"<your-admin-key>\""
	elog "      },"
	elog "      \"enabled\": true"
	elog "    }"
	elog ""
	elog "  LITELLM_BASE_URL must be an https:// gateway origin (plain http is"
	elog "  accepted on loopback only) and LITELLM_API_KEY must be a proxy admin"
	elog "  key. LITELLM_ADMIN_READ_ONLY=true drops every mutating tool, and"
	elog "  LITELLM_ADMIN_TOOLS takes a comma-separated allow-list of tool names."
	elog ""
	elog "  The default transport is stdio. For a shared HTTP listener run"
	elog "  ${PN} --transport streamable-http --host <addr> --port <port> behind"
	elog "  a reverse proxy and set LITELLM_MCP_PUBLIC_URL to its https:// origin."
}
