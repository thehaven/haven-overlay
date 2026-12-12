# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

DISTUTILS_USE_PEP517=hatchling
PYTHON_COMPAT=( python3_{12..15} )
inherit distutils-r1 pypi

DESCRIPTION="MCP server for Python code analysis (ruff, vulture, bandit)"
HOMEPAGE="https://github.com/anselmoo/mcp-server-analyzer"

LICENSE="MIT"
SLOT="0"
KEYWORDS="~amd64"

python_test() {
	${EPYTHON} -c "from mcp_server_analyzer.server import main; print('Import successful')" || die "Import test failed"
}

# Upstream pyproject.toml (mcp_server_analyzer-0.3.0.tar.gz): fastmcp>=2.0.0
RDEPEND="
	>=dev-python/fastmcp-2.0.0[${PYTHON_USEDEP}]
	>=dev-python/pydantic-2.0.0[${PYTHON_USEDEP}]
	dev-util/ruff
	dev-python/vulture[${PYTHON_USEDEP}]
	dev-python/bandit[${PYTHON_USEDEP}]
	dev-python/griffe[${PYTHON_USEDEP}]
"
BDEPEND="
	dev-python/uv-dynamic-versioning[${PYTHON_USEDEP}]
"


pkg_postinst() {
	elog "To add this MCP server to your AI clients:"
	elog ""
	elog "  Gemini CLI (~/.gemini/settings.json):"
	elog "    \"${PN}\": {"
	elog "      \"command\": \"/usr/bin/mcp-server-analyzer\","
	elog "      \"args\": []"
	elog "    }"
	elog ""
	elog "  Claude Desktop (~/.config/Claude/claude_desktop_config.json):"
	elog "    \"${PN}\": {"
	elog "      \"command\": \"/usr/bin/mcp-server-analyzer\","
	elog "      \"args\": []"
	elog "    }"
	elog ""
	elog "  OpenCode (~/.config/opencode/opencode.json):"
	elog "    \"${PN}\": {"
	elog "      \"type\": \"local\","
	elog "      \"command\": [\"/usr/bin/mcp-server-analyzer\"],"
	elog "      \"enabled\": true"
	elog "    }"
}

src_prepare() {
	distutils-r1_src_prepare
	if [ -f pyproject.toml ]; then
		sed -i 's/build-backend = "uv_build"/build-backend = "hatchling.build"/' pyproject.toml || die
	fi
}
