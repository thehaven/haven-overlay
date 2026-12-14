# Copyright 2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

NPM_AUTO_BIN=1
inherit npm

DESCRIPTION="Thin npm installer and remote setup CLI for Pane"
HOMEPAGE="
	https://github.com/greenfield-inc/Pane
	https://www.npmjs.com/package/runpane
"

LICENSE="AGPL-3"
SLOT="0"
KEYWORDS="~amd64 ~arm64"

RDEPEND="
	|| (
		>=net-libs/nodejs-22.23.4 <net-libs/nodejs-23
		>=net-libs/nodejs-24.22.1 <net-libs/nodejs-25
		>=net-libs/nodejs-26.12.1 <net-libs/nodejs-27
	)
"

# The npm tarball contains no LICENSE file, so npm.eclass's docs glob finds
# nothing to install and the package installs no licence text at all. Override
# src_install only to add it: the eclass still installs the payload and the
# auto-bin symlink, then the full AGPL-3 text copied verbatim from the ::gentoo
# licence store (md5 eb1e647870add0502f8f010b19de32af) is installed as
# /usr/share/doc/${PF}/LICENSE.AGPL-3. The copy is kept bzip2-compressed in
# $FILESDIR because the raw 34 KiB file trips pkgcheck's 20 KiB per-file
# SizeViolation limit; decompressing into ${T} lets Portage's own docompress
# handle the installed copy as it does for every other doc.
src_install() {
	npm_src_install
	bzcat "${FILESDIR}/LICENSE.AGPL-3.bz2" > "${T}/LICENSE.AGPL-3" || die
	dodoc "${T}/LICENSE.AGPL-3"
}

pkg_postinst() {
	einfo "runpane ${PV}: Pane installer and remote setup CLI"
	einfo "Binary: /usr/bin/runpane"
	einfo
	einfo "The Pane desktop runtime is not bundled. 'runpane install' fetches"
	einfo "the matching release artefact from the network at run time."
}
