# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

# bump engine: these packages are released in lockstep and must track PV.
BUMP_LOCKSTEP_PACKAGES="dev-python/mcp-types"

DISTUTILS_USE_PEP517=hatchling
PYTHON_COMPAT=( python3_{12..15} )
PYPI_PN="mcp"
inherit distutils-r1 pypi

DESCRIPTION="mcp Python package"
HOMEPAGE="https://modelcontextprotocol.io"

LICENSE="MIT"
SLOT="0"
KEYWORDS="~amd64"

python_test() {
	${EPYTHON} -c "import mcp; print('Import successful')" || die "Import test failed"
}

RDEPEND="
	dev-python/anyio[${PYTHON_USEDEP}]
	dev-python/httpx-sse[${PYTHON_USEDEP}]
	dev-python/httpx[${PYTHON_USEDEP}]
	dev-python/jsonschema[${PYTHON_USEDEP}]
	dev-python/pydantic-settings[${PYTHON_USEDEP}]
	dev-python/pydantic[${PYTHON_USEDEP}]
	dev-python/pyjwt[${PYTHON_USEDEP}]
	dev-python/python-multipart[${PYTHON_USEDEP}]
	dev-python/sse-starlette[${PYTHON_USEDEP}]
	dev-python/starlette[${PYTHON_USEDEP}]
	dev-python/typing-extensions[${PYTHON_USEDEP}]
	dev-python/typing-inspection[${PYTHON_USEDEP}]
	dev-python/uvicorn[${PYTHON_USEDEP}]
"
