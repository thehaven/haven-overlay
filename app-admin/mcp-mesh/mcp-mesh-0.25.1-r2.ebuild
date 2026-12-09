# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

DISTUTILS_USE_PEP517=hatchling
PYTHON_COMPAT=( python3_{12..15} )
inherit distutils-r1 systemd

DESCRIPTION="Dynamic MCP gateway: just-in-time tool mounting and policy-aware proxy"
HOMEPAGE="https://github.com/haven/mcp-mesh"
SRC_URI="https://gitlab-ee.thehavennet.org.uk/ai-ml/mcp-mesh/-/archive/v${PV}/mcp-mesh-v${PV}.tar.gz"
S="${WORKDIR}/${PN}-v${PV}"

LICENSE="MIT"
SLOT="0"
KEYWORDS="~amd64"

# r2: dual-major mcp compatibility. Upstream v0.25.1 imports
# mcp.server.fastmcp.FastMCP, which mcp 2.x removed (it moved to
# mcp.server.mcpserver.MCPServer). The patch resolves the right module at
# import time, binds the streamable-HTTP transport settings where each major
# expects them, and adapts the lowlevel-server hooks mcp 2.x renamed.
# Behaviour under mcp 1.x is unchanged.
#
# This lets the package build and run against either major. The mcp atom
# below stays pinned to <dev-python/mcp-2 pending the fleet cutover, so the
# patch is a forward-compatibility enablement, not a dependency change.
PATCHES=( "${FILESDIR}/${P}-mcp2-compat.patch" )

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
	acct-user/mcp
	dev-python/fastapi[${PYTHON_USEDEP}]
	dev-python/uvicorn[${PYTHON_USEDEP}]
	dev-python/pydantic[${PYTHON_USEDEP}]
	dev-python/pydantic-settings[${PYTHON_USEDEP}]
	dev-python/idna[${PYTHON_USEDEP}]
	dev-python/mcp[${PYTHON_USEDEP}]
	<dev-python/mcp-2[${PYTHON_USEDEP}]
	dev-python/pyyaml[${PYTHON_USEDEP}]
	dev-python/click[${PYTHON_USEDEP}]
	dev-python/structlog[${PYTHON_USEDEP}]
	dev-python/bcrypt[${PYTHON_USEDEP}]
	dev-python/opentelemetry-sdk[${PYTHON_USEDEP}]
	dev-python/opentelemetry-exporter-otlp-proto-http[${PYTHON_USEDEP}]
	dev-python/opentelemetry-instrumentation[${PYTHON_USEDEP}]
	dev-python/urllib3[${PYTHON_USEDEP}]
	dev-python/python-socks[${PYTHON_USEDEP}]
	dev-python/cryptography[${PYTHON_USEDEP}]
	dev-python/pyjwt[${PYTHON_USEDEP}]
	dev-python/python-multipart[${PYTHON_USEDEP}]
	dev-python/starlette[${PYTHON_USEDEP}]
	dev-python/ruamel-yaml[${PYTHON_USEDEP}]
"

python_install_all() {
	distutils-r1_python_install_all

	# systemd unit + confd (from contrib/systemd/ in source repo)
	systemd_dounit "${S}"/contrib/systemd/mcp-mesh.service
	newconfd "${S}"/contrib/systemd/mcp-mesh.confd mcp-mesh

	# Fleet-shared registry template (from contrib/mcp-forge/)
	insinto /etc/mcp-forge
	newins "${S}"/contrib/mcp-forge/registry.yaml.example registry.yaml.example

	# Overlay-provided worked example for the managed, AWS-hosted AWS MCP
	# Server. Shipped from this overlay's own files/ directory rather than
	# forked from the upstream template, so it survives upstream bumps
	# unchanged. Installed alongside the fleet-shared registry template.
	newins "${FILESDIR}/registry.aws-mcp.example.yaml" registry.aws-mcp.example.yaml

	# Operator documentation
	docinto contrib
	dodoc "${S}"/contrib/README.md
}

distutils_enable_tests pytest

pkg_postinst() {
	elog "mcp-mesh ${PV} has been installed. Operator opt-in steps:"
	elog ""
	elog "  1. Enable and start the daemon (Gentoo):"
	elog "       systemctl daemon-reload"
	elog "       systemctl enable --now mcp-mesh"
	elog "       systemctl status mcp-mesh"
	elog ""
	elog "  2. Choose a registry strategy (three-tier precedence):"
	elog "       a. --registry CLI flag (highest)"
	elog "       b. ~/.config/mcp-forge/registry.yaml (per-user)"
	elog "       c. /etc/mcp-forge/registry.yaml    (system-wide)"
	elog ""
	elog "     To activate the fleet-shared template:"
	elog "       cp /etc/mcp-forge/registry.yaml.example \\"
	elog "          /etc/mcp-forge/registry.yaml"
	elog "       \${EDITOR:-vi} /etc/mcp-forge/registry.yaml"
	elog "       systemctl restart mcp-mesh"
	elog ""
	elog "  3. Verify:"
	elog "       mcp-mesh doctor"
	elog "       curl -sS http://127.0.0.1:7780/health"
	elog "       curl -sS http://127.0.0.1:7780/ready"
	elog ""
	elog "Full guide: /usr/share/doc/${PF}/contrib/README.md"
	elog ""
	elog "Hardening note: the systemd unit uses a deny-list seccomp filter"
	elog "(chronyd-style) because Python 3.14 + cryptography + uvicorn"
	elog "triggered SIGSYS under the previous ~@system-service allow-list."
	elog "See FINDINGS.md for details."
}

pkg_postrm() {
	if [[ -z ${REPLACED_BY_VERSION} ]]; then
		systemctl try-restart mcp-mesh.service 2>/dev/null || true
	fi
}
