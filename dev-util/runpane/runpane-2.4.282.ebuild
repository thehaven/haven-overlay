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

pkg_postinst() {
	einfo "runpane ${PV}: Pane installer and remote setup CLI"
	einfo "Binary: /usr/bin/runpane"
	einfo
	einfo "The Pane desktop runtime is not bundled. 'runpane install' fetches"
	einfo "the matching release artefact from the network at run time."
}
