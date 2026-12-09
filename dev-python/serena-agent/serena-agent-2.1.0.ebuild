# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

DISTUTILS_USE_PEP517=hatchling
PYTHON_COMPAT=( python3_{12..15} )
inherit distutils-r1 pypi

DESCRIPTION="MCP toolkit for coding agents: semantic retrieval, editing, and refactoring"
HOMEPAGE="https://github.com/oraios/serena"

LICENSE="MIT"
SLOT="0"
KEYWORDS="~amd64"

IUSE="dashboard"

# Upstream 2.1.0 pins mcp==2.2.0, but the fleet is held on mcp 1.x by the
# >=dev-python/mcp-2.0.0 mask in /etc/portage/package.mask (mcp 2.x breaks
# mcp-mesh and the FastMCP-importing packages). The mcp-1.x-compat patch in
# PATCHES rewrites serena's mcp.server.mcpserver imports to the 1.x
# mcp.server.fastmcp paths, so the patch only works against the 1.x module
# layout. The <dev-python/mcp-2 cap below and the patch are a matched pair:
# drop both together when the mcp 2 cutover lands and upstream's 2.x imports
# can be restored untouched.
RDEPEND="
	dev-python/anthropic[${PYTHON_USEDEP}]
	dev-python/beautifulsoup4[${PYTHON_USEDEP}]
	dev-python/cryptography[${PYTHON_USEDEP}]
	dev-python/docstring-parser[${PYTHON_USEDEP}]
	dev-python/filelock[${PYTHON_USEDEP}]
	dev-python/flask[${PYTHON_USEDEP}]
	dev-python/jinja2[${PYTHON_USEDEP}]
	dev-python/joblib[${PYTHON_USEDEP}]
	dev-python/lsprotocol[${PYTHON_USEDEP}]
	<dev-python/mcp-2[${PYTHON_USEDEP}]
	dev-python/oslex[${PYTHON_USEDEP}]
	dev-python/overrides[${PYTHON_USEDEP}]
	dev-python/pathspec[${PYTHON_USEDEP}]
	dev-python/psutil[${PYTHON_USEDEP}]
	dev-python/pydantic[${PYTHON_USEDEP}]
	dev-python/pygls[${PYTHON_USEDEP}]
	dashboard? (
		dev-python/pystray[${PYTHON_USEDEP}]
		dev-python/pywebview[${PYTHON_USEDEP}]
	)
	dev-python/python-dotenv[${PYTHON_USEDEP}]
	dev-python/python-multipart[${PYTHON_USEDEP}]
	dev-python/pyyaml[${PYTHON_USEDEP}]
	dev-python/regex[${PYTHON_USEDEP}]
	dev-python/requests[${PYTHON_USEDEP}]
	dev-python/ruamel-yaml[${PYTHON_USEDEP}]
	dev-python/sensai-utils[${PYTHON_USEDEP}]
	dev-python/starlette[${PYTHON_USEDEP}]
	dev-python/tiktoken[${PYTHON_USEDEP}]
	dev-python/tqdm[${PYTHON_USEDEP}]
	dev-python/types-pyyaml[${PYTHON_USEDEP}]
	dev-python/urllib3[${PYTHON_USEDEP}]
	dev-python/werkzeug[${PYTHON_USEDEP}]
"

PATCHES=(
	"${FILESDIR}/${PN}-2.1.0-mcp-1.x-compat.patch"
)

src_prepare() {
	distutils-r1_src_prepare
	# Upstream has top-level imports of webview that crash when
	# pywebview is not installed (dashboard USE flag disabled).

	# agent.py: move top-level "import webview" into
	# _start_dashboard_viewer_process_function (the only user)
	sed -i '/^import webview$/d' src/serena/agent.py || die
	sed -i '/SerenaDashboardViewer(url, start_minimized/i\            import webview' src/serena/agent.py || die

	# pywebview.py: wrap imports so the module loads without webview
	sed -i 's/^import webview$/try:\n    import webview\n    from PIL import Image\nexcept ImportError:\n    webview = None  # type: ignore\n    Image = None   # type: ignore/' src/serena/util/pywebview.py || die
	sed -i '/^from PIL import Image$/d' src/serena/util/pywebview.py || die
}
