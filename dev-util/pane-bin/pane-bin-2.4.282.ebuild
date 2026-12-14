# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

inherit desktop xdg-utils

DESCRIPTION="Terminal-first AI code assistant manager with Windows support"
HOMEPAGE="https://github.com/greenfield-inc/Pane"
RELEASE_URI="https://github.com/greenfield-inc/Pane/releases/download/v${PV}"
SRC_URI="
	amd64? ( ${RELEASE_URI}/Pane-${PV}-linux-amd64.deb -> ${P}-amd64.deb )
	arm64? ( ${RELEASE_URI}/Pane-${PV}-linux-arm64.deb -> ${P}-arm64.deb )
"

S="${WORKDIR}"

LICENSE="AGPL-3"
SLOT="0"
# Binary-only: the release artefacts exist for amd64 and arm64 only, so the
# -* keeps other arches from resolving to an empty SRC_URI.
KEYWORDS="-* ~amd64 ~arm64"

# The distfiles are prebuilt Debian archives containing an Electron runtime;
# rewriting those ELF objects (stripping) buys nothing and risks breaking the
# bundled chrome-sandbox.
RESTRICT="strip"

# Derived from the deb's own Depends field, unioned with the Electron runtime
# set proven by app-editors/obsidian-bin. No nodejs: Electron bundles its own.
# virtual/zlib rather than sys-libs/zlib: the latter is listed in
# profiles/package.deprecated in favour of the virtual (zlib-ng compatible).
# dev-util/pane builds the same /opt/Pane payload from source, so the two
# cannot be installed side by side.
RDEPEND="
	!dev-util/pane
	app-accessibility/at-spi2-core:2
	dev-libs/expat
	dev-libs/glib:2
	dev-libs/libayatana-appindicator
	dev-libs/nspr
	dev-libs/nss
	media-libs/alsa-lib
	media-libs/fontconfig
	media-libs/freetype
	media-libs/mesa[gbm(+)]
	net-print/cups
	sys-apps/dbus
	sys-apps/util-linux
	virtual/zlib
	x11-libs/cairo
	x11-libs/gdk-pixbuf:2
	x11-libs/gtk+:3
	x11-libs/libnotify
	x11-libs/libX11
	x11-libs/libXcomposite
	x11-libs/libXcursor
	x11-libs/libXdamage
	x11-libs/libXext
	x11-libs/libXfixes
	x11-libs/libXi
	x11-libs/libXrandr
	x11-libs/libXrender
	x11-libs/libXScrnSaver
	x11-libs/libXtst
	x11-libs/libdrm
	x11-libs/libxcb
	x11-libs/libxkbcommon
	x11-libs/pango
	x11-misc/xdg-utils
"

QA_PREBUILT="*"

# The release artefacts are per-arch and the .deb member naming follows the
# upstream package layout (amd64 -> x64), so both src_unpack and the prebuilt
# prune resolve the target from USE through this helper.
pane_target_arch() {
	if use amd64 ; then
		echo amd64
	elif use arm64 ; then
		echo arm64
	else
		die "pane-bin supports only amd64 and arm64"
	fi
}

src_unpack() {
	local myarch
	myarch=$(pane_target_arch) || die

	# Debian archives are ar containers: debian-binary, control.tar.xz and
	# data.tar.xz. Only the data member holds the payload.
	ar x "${DISTDIR}/${P}-${myarch}.deb" || die
	tar xf data.tar.xz || die
}

src_install() {
	local myarch
	myarch=$(pane_target_arch) || die

	# cp -a, not doins -r: /opt/Pane/Pane is a symlink to the 225 MB Electron
	# binary and must not be dereferenced into a second copy.
	dodir /opt
	cp -a opt/Pane "${ED}/opt/" || die

	# The deb ships chrome-sandbox as a plain 0755 root file; Chromium's
	# sandbox needs it setuid root.
	fowners root:root /opt/Pane/chrome-sandbox
	fperms 4711 /opt/Pane/chrome-sandbox

	# @lydell/node-pty unpacks one native addon per OS/arch (six in total).
	# Keep only the Linux package for this target: the others are unusable
	# here, and their foreign-arch sonames trip the install QA scan.
	local pty_root="${ED}/opt/Pane/resources/app.asar.unpacked/node_modules/@lydell"
	if [[ -d ${pty_root} ]] ; then
		local pty_keep
		case ${myarch} in
			amd64) pty_keep="node-pty-linux-x64" ;;
			arm64) pty_keep="node-pty-linux-arm64" ;;
		esac
		local pty_dir
		for pty_dir in "${pty_root}"/node-pty-* ; do
			[[ -d ${pty_dir} ]] || continue
			[[ ${pty_dir##*/} == "${pty_keep}" ]] && continue
			rm -rf "${pty_dir}" || die
		done
	fi

	# Upstream installs no /usr/bin entry; the desktop file uses the absolute
	# path, so provide a CLI name for shells and terminal integrations. The
	# link is relative so QA does not flag an absolute dosym target:
	# /usr/bin/../../opt/Pane/pane resolves to /opt/Pane/pane.
	dosym ../../opt/Pane/pane /usr/bin/pane

	domenu usr/share/applications/pane.desktop
	doicon -s 1024 usr/share/icons/hicolor/1024x1024/apps/pane.png

	dodoc opt/Pane/LICENSE.electron.txt

	# The deb payload ships no AGPL-3 text — only Electron's and Chromium's
	# licence files — so nothing in the installed image states the licence the
	# package is distributed under. Install the full AGPL-3 text copied
	# verbatim from the ::gentoo licence store (md5
	# eb1e647870add0502f8f010b19de32af), kept bzip2-compressed in $FILESDIR
	# because the raw 34 KiB copy trips pkgcheck's 20 KiB per-file
	# SizeViolation limit. The installed name differs from
	# LICENSE.electron.txt so the two do not collide.
	bzcat "${FILESDIR}/LICENSE.AGPL-3.bz2" > "${T}/LICENSE.AGPL-3" || die
	dodoc "${T}/LICENSE.AGPL-3"
}

pkg_postinst() {
	xdg_icon_cache_update
	xdg_desktop_database_update
	xdg_mimeinfo_database_update

	elog "Pane needs Git on PATH and at least one coding-agent CLI (for"
	elog "example Claude Code, Codex or Gemini CLI) installed and signed in"
	elog "before the first run starts."
	elog
	elog "The runpane CLI for remote and workspace management is a separate"
	elog "tool, packaged as dev-util/runpane in this overlay."
}

pkg_postrm() {
	xdg_icon_cache_update
	xdg_desktop_database_update
	xdg_mimeinfo_database_update
}
