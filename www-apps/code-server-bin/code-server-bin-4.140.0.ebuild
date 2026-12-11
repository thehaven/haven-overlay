# Copyright 1999-2023 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

MY_PN="${PN/-bin/}"
MY_P="${MY_PN}-${PV}"
BASE_URI="https://github.com/coder/${MY_PN}/releases/download/v${PV}/${MY_P}-linux"

inherit systemd

DESCRIPTION="VS Code in the browser (binary version with unbundled node and ripgrep)"
HOMEPAGE="https://coder.com/"
SRC_URI="
	amd64? ( ${BASE_URI}-amd64.tar.gz -> ${P}-amd64.tar.gz )
	arm64? ( ${BASE_URI}-arm64.tar.gz -> ${P}-arm64.tar.gz )
"
S="${WORKDIR}/${MY_P}-linux-${ARCH}"

LICENSE="MIT ISC BSD Apache-2.0 BSD-2 PYTHON 0BSD"
LICENSE+=" LGPL-2.1+"
SLOT="0"
KEYWORDS="~amd64 ~arm64"
RESTRICT="test"

RDEPEND="
	app-crypt/libsecret
	>=net-libs/nodejs-18.0.0[ssl]
	sys-apps/ripgrep
	virtual/krb5
"

DOCS=( README.md ThirdPartyNotices.txt )

QA_PREBUILT="*"

# Relative
VSCODE_MODULES="lib/vscode/node_modules"
QA_PRESTRIPPED="
	opt/${PN}/node_modules/@node-rs/argon2-linux-x64-musl/argon2.linux-x64-musl.node
	opt/${PN}/${VSCODE_MODULES}/@parcel/watcher/prebuilds/linux-x64/node.napi.musl.node
	opt/${PN}/${VSCODE_MODULES}/@parcel/watcher/prebuilds/linux-x64/node.napi.glibc.node
"

src_prepare() {
	default

	# We remove as much precompiled code as we can,
	# node modules not written in JS cannot be removed
	# thus "-bin".

	# use system node
	rm ./lib/node || die "Failed to remove bundled nodejs"

	# remove bundled ripgrep binary. upstream moved it from
	# @vscode/ripgrep/bin/rg to @vscode/ripgrep-universal/bin/<os>-<arch>/rg
	# (see that package's lib/index.js binPathFor), so accept either layout
	# and die loudly if upstream moves it again.
	local rg_rel rg_removed=0
	for rg_rel in \
		"${VSCODE_MODULES}/@vscode/ripgrep/bin/rg" \
		"${VSCODE_MODULES}"/@vscode/ripgrep-universal/bin/*/rg
	do
		if [[ -e ./"${rg_rel}" ]]; then
			rm ./"${rg_rel}" || die "Failed to remove bundled ripgrep at ${rg_rel}"
			rg_removed=1
		fi
	done
	[[ ${rg_removed} == 1 ]] || die \
		"No bundled ripgrep at any known layout - upstream drifted again (expected @vscode/ripgrep/bin/rg or @vscode/ripgrep-universal/bin/<os>-<arch>/rg)"

	# Only required at build time
	find "${S}" -type l -name python3 -delete || die

	# not needed
	rm ./postinstall.sh || die

	# For windows
	rm -r ./"${VSCODE_MODULES}"/@parcel/watcher/prebuilds/win32-x64 || die

	if [[ $ELIBC != "musl" ]]; then
		rm ./"${VSCODE_MODULES}"/@parcel/watcher/prebuilds/linux-x64/node.napi.musl.node || die
	elif [[ $ELIBC != "glibc" ]]; then
		rm ./"${VSCODE_MODULES}"/@parcel/watcher/prebuilds/linux-x64/node.napi.glibc.node || die
		rm ./"${VSCODE_MODULES}"/@parcel/watcher/prebuilds/darwin-x64/node.napi.glibc.node || die
		rm ./"${VSCODE_MODULES}"/@parcel/watcher/prebuilds/darwin-arm64/node.napi.glibc.node || die
	fi

	rm -r ./lib/vscode/extensions/node_modules/.bin || die
}

src_install() {
	einstalldocs

	insinto "/opt/${PN}"
	doins -r .
	fperms +x "/opt/${PN}/bin/${MY_PN}"
	dosym -r "/opt/${PN}/bin/${MY_PN}" "/opt/${PN}/bin/${PN}"
	dosym -r "/opt/${PN}/bin/${PN}" "/usr/bin/${PN}"

	# symlink system ripgrep over whichever bundled layout upstream ships
	local rg_dir
	for rg_dir in \
		"${VSCODE_MODULES}/@vscode/ripgrep/bin" \
		"${VSCODE_MODULES}"/@vscode/ripgrep-universal/bin/*
	do
		if [[ -d ${ED}/opt/${PN}/${rg_dir} ]]; then
			dosym -r "/usr/bin/rg" "/opt/${PN}/${rg_dir}/rg"
		fi
	done

	systemd_douserunit "${FILESDIR}/${PN}.service"
	newinitd "${FILESDIR}/${PN}.rc" "${PN}"
	newconfd "${FILESDIR}/${PN}.conf" "${PN}"
}

pkg_postinst() {
	elog "When using code-server systemd service run it as a user"
	elog "For example: 'systemctl --user enable --now code-server'"
}
