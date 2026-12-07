# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

DESCRIPTION="MCP server for IMAP/SMTP email (@codefuturist/email-mcp)"
HOMEPAGE="https://github.com/codefuturist/email-mcp"
SRC_URI="https://registry.npmjs.org/@codefuturist/email-mcp/-/email-mcp-${PV}.tgz -> ${P}.tgz"
S="${WORKDIR}/package"

LICENSE="LGPL-3+"
SLOT="0"
KEYWORDS="~amd64"

# Upstream requires node >= 24 (package.json "engines").
# The scoped npm package @codefuturist/email-mcp is NOT the unscoped
# email-mcp project: the registry URL above carries the scope explicitly.

# email-mcp ships a prebuilt dist/ but declares ten runtime dependencies
# (zod, libmime, imapflow, node-ical, smol-toml, nodemailer,
# @clack/prompts and three @modelcontextprotocol/* packages). npm resolves
# that tree from the registry during install, so the build needs network
# access: RESTRICT="network-sandbox" disables the network namespace for
# this package (it does not block the network).
#
# node_modules is NOT vendored: the overlay forbids pre-bundled
# node_modules tarballs. This follows the same pure-registry, prebuilt
# pattern as dev-util/bash-language-server.
RESTRICT="network-sandbox"

BDEPEND="net-libs/nodejs[npm]"
RDEPEND=">=net-libs/nodejs-24"

src_compile() {
	:
}

src_install() {
	# npm's global install resolves the runtime dependency tree and creates
	# the /usr/bin entry point from the package.json "bin" field. The
	# overlay's npm.eclass is deliberately not inherited: it installs the
	# tarball contents only, with no dependency resolution, so its
	# NPM_AUTO_BIN path would leave the ten runtime dependencies missing
	# and the server would fail at import time.
	npm install --audit false --global --omit dev --ignore-scripts \
		--prefix "${ED}/usr" "${DISTDIR}/${A}" || die

	# Smoke test: the CLI entry point must exist and be executable.
	local bindir="${ED}/usr/bin"
	[[ -L "${bindir}/email-mcp" ]] || \
		die "npm install did not create /usr/bin/email-mcp"
	local target
	target="$(readlink -f "${bindir}/email-mcp")"
	[[ -x "${target}" ]] || \
		die "/usr/bin/email-mcp target is not executable"
	head -n 1 "${target}" | grep -q '^#!.*node' || \
		die "/usr/bin/email-mcp is not a node shebang script"

	# Smoke test: the runtime dependency tree must be resolvable the way Node
	# resolves it. npm does not always hoist to the global root: a global
	# install of this package nests the whole tree under
	# <pkg>/node_modules, so checking only the hoisted root produces a false
	# negative. Accept either location.
	local pkgroot modroot
	modroot="$(dirname "$(dirname "$(dirname "$(dirname "${target}")")")")"
	pkgroot="$(dirname "$(dirname "${target}")")"
	local dep
	for dep in zod libmime imapflow node-ical smol-toml nodemailer \
		@clack/prompts @modelcontextprotocol/sdk @modelcontextprotocol/node \
		@modelcontextprotocol/server; do
		[[ -d "${pkgroot}/node_modules/${dep}" || -d "${modroot}/${dep}" ]] || \
			die "runtime dependency not installed: ${dep} (looked in ${pkgroot}/node_modules and ${modroot})"
	done
}

pkg_postinst() {
	elog "email-mcp ${PV} installed: /usr/bin/email-mcp"
	elog ""
	elog "Configure the credentials through the environment before starting"
	elog "the server. Upstream reads (see the design note for the contract):"
	elog "  MCP_EMAIL_USERNAME    system account name, NOT the address"
	elog "  MCP_EMAIL_ADDRESS     the From identity"
	elog "  MCP_EMAIL_IMAP_HOST   IMAP server"
	elog "  MCP_EMAIL_SMTP_HOST   SMTP server"
	elog "  MCP_EMAIL_READ_ONLY   true keeps send/move/delete/labels absent"
	elog "  MCP_EMAIL_HOOK_ON_NEW_EMAIL  enum: triage|notify|none"
}
