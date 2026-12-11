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

	# Remove every bundled ripgrep binary; RDEPEND sys-apps/ripgrep provides
	# the one we ship a symlink to. Upstream has moved the binary around
	# several times (and ships more than one copy in some releases), so glob
	# each layout ever seen on <os>-<arch> - never a literal linux-x64, since
	# KEYWORDS covers both ~amd64 and ~arm64 - and die loudly if none of them
	# matched, so the next rename cannot go unnoticed.
	#   1. ${VSCODE_MODULES}/@vscode/ripgrep/bin/rg                            (legacy)
	#   2. ${VSCODE_MODULES}/@vscode/ripgrep-universal/bin/<os>-<arch>/rg
	#   3. ${VSCODE_MODULES}/@microsoft/copilot-sdk-<os>-<arch>/ripgrep/bin/<os>-<arch>/rg
	#      (arm64 releases also carry a cross-built linux-x64 copy)
	#   4. lib/vscode/extensions/copilot/node_modules/@github/copilot/sdk/ripgrep/bin/<os>-<arch>/rg
	local rg_rel rg_removed=0
	for rg_rel in \
		"${VSCODE_MODULES}/@vscode/ripgrep/bin/rg" \
		"${VSCODE_MODULES}"/@vscode/ripgrep-universal/bin/*/rg \
		"${VSCODE_MODULES}"/@microsoft/copilot-sdk-*/ripgrep/bin/*/rg \
		lib/vscode/extensions/copilot/node_modules/@github/copilot/sdk/ripgrep/bin/*/rg
	do
		if [[ -e "${rg_rel}" ]]; then
			rm "${rg_rel}" || die "Failed to remove bundled ripgrep at ${rg_rel}"
			rg_removed=1
		fi
	done
	[[ ${rg_removed} == 1 ]] || die \
		"No bundled ripgrep at any known layout - upstream drifted again (expected @vscode/ripgrep/bin/rg, @vscode/ripgrep-universal/bin/<os>-<arch>/rg, @microsoft/copilot-sdk-<os>-<arch>/ripgrep/bin/<os>-<arch>/rg or extensions/copilot/node_modules/@github/copilot/sdk/ripgrep/bin/<os>-<arch>/rg)"

	# Only required at build time
	find "${S}" -type l -name python3 -delete || die

	# not needed
	rm ./postinstall.sh || die

	# Prebuilt binaries that upstream no longer ships in every release, so
	# remove-if-present rather than asserting the layout.
	# For windows
	rm -rf ./"${VSCODE_MODULES}"/@parcel/watcher/prebuilds/win32-x64 || die

	if [[ $ELIBC != "musl" ]]; then
		rm -f ./"${VSCODE_MODULES}"/@parcel/watcher/prebuilds/linux-x64/node.napi.musl.node || die
	elif [[ $ELIBC != "glibc" ]]; then
		rm -f ./"${VSCODE_MODULES}"/@parcel/watcher/prebuilds/linux-x64/node.napi.glibc.node || die
		rm -f ./"${VSCODE_MODULES}"/@parcel/watcher/prebuilds/darwin-x64/node.napi.glibc.node || die
		rm -f ./"${VSCODE_MODULES}"/@parcel/watcher/prebuilds/darwin-arm64/node.napi.glibc.node || die
	fi

	rm -rf ./lib/vscode/extensions/node_modules/.bin || die
}

src_install() {
	einstalldocs

	insinto "/opt/${PN}"
	doins -r .
	fperms +x "/opt/${PN}/bin/${MY_PN}"
	dosym -r "/opt/${PN}/bin/${MY_PN}" "/opt/${PN}/bin/${PN}"
	dosym -r "/opt/${PN}/bin/${PN}" "/usr/bin/${PN}"

	# Symlink system ripgrep into every layout directory that survived
	# src_prepare, so the packaged JS never looks for a missing binary. Keep
	# this list in step with the removal loop above.
	local rg_dir
	for rg_dir in \
		"${VSCODE_MODULES}/@vscode/ripgrep/bin" \
		"${VSCODE_MODULES}"/@vscode/ripgrep-universal/bin/* \
		"${VSCODE_MODULES}"/@microsoft/copilot-sdk-*/ripgrep/bin/* \
		lib/vscode/extensions/copilot/node_modules/@github/copilot/sdk/ripgrep/bin/*
	do
		if [[ -d "${ED}/opt/${PN}/${rg_dir}" ]]; then
			dosym -r "/usr/bin/rg" "/opt/${PN}/${rg_dir}/rg"
		fi
	done

	systemd_douserunit "${FILESDIR}/${PN}.service"
	newinitd "${FILESDIR}/${PN}.rc" "${PN}"
	newconfd "${FILESDIR}/${PN}.conf" "${PN}"
}

pkg_postinst() {
	elog "When using code-server systemd service run it as a user"
	elog "For example: 'systemctl --user enable --now ${PN}'"
	elog "When using the OpenRC service instead:"
	elog "'rc-update add ${PN} default' - see /etc/conf.d/${PN}"
}
