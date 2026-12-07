# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

DISTUTILS_USE_PEP517=hatchling
PYTHON_COMPAT=( python3_{12..14} )
inherit distutils-r1

DESCRIPTION="Universal MCP package manager and profile orchestrator"
HOMEPAGE="https://github.com/haven/mcp-forge"
SRC_URI="https://gitlab-ee.thehavennet.org.uk/ai-ml/mcp-forge/-/archive/v${PV}/mcp-forge-v${PV}.tar.gz"
S="${WORKDIR}/${PN}-v${PV}"

LICENSE="MIT"
SLOT="0"
KEYWORDS="~amd64"

# r1 replaces the git-r3 checkout with the pinned release tarball so the
# build has a checksummed distfile (Manifest) and needs no network access
# during src_unpack. The -9999 ebuild remains the git-r3 live build, so
# RESTRICT="network-sandbox" is deliberately absent here: nothing is
# fetched at build time any more.

python_test() {
	# Auto-generated import check
	local mod candidates
	# Normalize PN by replacing - with _
	local norm_pn="${PN//-/_}"
	# Strip mcp-server- and mcp- prefixes
	local suffix="${PN#mcp-server-}"
	suffix="${suffix#mcp-}"
	local norm_suffix="${suffix//-/_}"

	candidates=(
		"${norm_pn}"
		"mcp_server_${norm_suffix}"
		"${norm_suffix}"
	)

	for mod in "${candidates[@]}"; do
		einfo "Checking import of ${mod}..."
		if ${EPYTHON} -c "import ${mod}" 2>/dev/null; then
			einfo "Import successful: ${mod}"
			return 0
		fi
	done
	die "Import test failed: none of (${candidates[*]}) could be imported"
}

RDEPEND="
	dev-python/click[${PYTHON_USEDEP}]
	dev-python/pydantic[${PYTHON_USEDEP}]
	dev-python/pyyaml[${PYTHON_USEDEP}]
	dev-python/rich[${PYTHON_USEDEP}]
	dev-python/tomli-w[${PYTHON_USEDEP}]
"

distutils_enable_tests pytest
