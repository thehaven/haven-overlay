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

# Mirrors https://pypi.org/pypi/mcp/2.3.0/json.
# 2.x replaces httpx/httpx-sse with the httpx2 fork and drops pydantic-settings;
# none of the three are imported by the 2.3.0 sources.
# Upstream pins mcp-types to its own release (mcp-types==2.3.0), hence the exact
# version atom rather than a range.
# dev-python/pyjwt[crypto] is spelled out as a separate atom: pyjwt carries no
# crypto useflag in this tree.
RDEPEND="
	>=dev-python/anyio-4.9[${PYTHON_USEDEP}]
	>=dev-python/cryptography-3.4.0[${PYTHON_USEDEP}]
	>=dev-python/httpx2-2.10.0[${PYTHON_USEDEP}]
	>=dev-python/jsonschema-4.20.0[${PYTHON_USEDEP}]
	~dev-python/mcp-types-2.3.0[${PYTHON_USEDEP}]
	>=dev-python/opentelemetry-api-1.28.0[${PYTHON_USEDEP}]
	>=dev-python/pydantic-2.12.0[${PYTHON_USEDEP}]
	>=dev-python/pyjwt-2.10.1[${PYTHON_USEDEP}]
	>=dev-python/python-multipart-0.0.9[${PYTHON_USEDEP}]
	>=dev-python/sse-starlette-3.0.0[${PYTHON_USEDEP}]
	>=dev-python/starlette-0.48.0[${PYTHON_USEDEP}]
	>=dev-python/typing-extensions-4.13.0[${PYTHON_USEDEP}]
	>=dev-python/typing-inspection-0.4.1[${PYTHON_USEDEP}]
	>=dev-python/uvicorn-0.31.1[${PYTHON_USEDEP}]
"
