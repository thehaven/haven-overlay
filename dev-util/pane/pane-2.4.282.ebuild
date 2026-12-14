# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

inherit desktop xdg-utils

DESCRIPTION="Terminal-first AI code assistant manager, built from upstream sources"
HOMEPAGE="https://github.com/greenfield-inc/Pane"
SRC_URI="https://github.com/greenfield-inc/Pane/archive/refs/tags/v${PV}.tar.gz -> ${P}.tar.gz"

# The GitHub archive is named after the repository, capitalisation included,
# so the default ${WORKDIR}/${P} would not resolve.
S="${WORKDIR}/Pane-${PV}"

LICENSE="AGPL-3"
SLOT="0"
KEYWORDS="~amd64 ~arm64"

# The build resolves the pnpm dependency tree from the public registry and
# downloads the Electron runtime that electron-builder packages, so it cannot
# run inside Portage's default network namespace. RESTRICT="network-sandbox"
# OPENS the network for this package (man 5 ebuild: "Disables the network
# namespace for specific packages"); precedents in this overlay are
# dev-util/rulesync, net-misc/ntfy and net-vpn/tailscale. Omitting the value
# would kill the build on its first registry fetch.
# "strip" is required because the payload ships Chromium's prebuilt shared
# objects and the setuid chrome-sandbox, neither of which may be rewritten.
RESTRICT="network-sandbox strip"

# Upstream pins its package manager in package.json's packageManager field.
# That exact version must be used: an unpinned fetch resolves to a newer pnpm
# which has dropped flags this monorepo still relies on.
MY_PNPM="10.19.0"

# net-libs/nodejs[npm] supplies node, npm and npx; pnpm itself is fetched at
# the pinned version. The rest is what the build proved it uses:
#   dev-build/make      — node-gyp drives the generated gyp Makefile to build
#                         better-sqlite3-multiple-ciphers against Electron
#   dev-lang/rust       — scripts/build-pane-direct.js dies without cargo on
#                         PATH; it builds direct/ for the packaged target
#   sys-devel/binutils  — scripts/after-pack.js disassembles every native
#                         module with objdump and dies if it is not on PATH
BDEPEND="
	net-libs/nodejs[npm]
	dev-build/make
	dev-lang/rust
	sys-devel/binutils
"

# The Electron/Chromium runtime set proven by app-editors/obsidian-bin in this
# overlay, which is also what the upstream deb's own Depends field resolves to.
# !dev-util/pane-bin is a mutual blocker: both packages install /opt/Pane and
# /usr/bin/pane, so they cannot coexist.
RDEPEND="
	!dev-util/pane-bin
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

# Electron bundles a prebuilt Chromium and ffmpeg even when the application
# sources are compiled here, so the usual strict-ELF QA checks do not apply.
QA_PREBUILT="*"

src_prepare() {
	default

	# electron-builder's deb target asks appInfo.computePackageUrl() for a
	# project URL and dies with "Please specify project homepage" when
	# package.json carries neither homepage nor repository. Upstream's tree
	# has neither, yet its released deb records the repository URL, so supply
	# the same value instead of changing the prescribed build command.
	sed -i '1s|^{$|{\n  "homepage": "https://github.com/greenfield-inc/Pane",|' \
		package.json || die
	grep -q '"homepage": "https://github.com/greenfield-inc/Pane"' package.json \
		|| die "failed to add homepage to package.json"
}

src_compile() {
	# Portage's HOME is not writable for the caches pnpm wants to create, and
	# PORTAGE_TMPDIR is a tmpfs with room for the several GB involved.
	export HOME="${T}"
	export PNPM_HOME="${T}/pnpm-home"
	local store="${T}/pnpm-store"
	mkdir -p "${PNPM_HOME}" "${store}" || die

	# Install the pinned pnpm into a throwaway prefix as well as invoking it
	# through npx. Upstream's build:linux:x64 script shells out to bare `pnpm`
	# for its own sub-steps, and that has to resolve to the same version.
	export NPM_CONFIG_PREFIX="${T}/npm-global"
	npm install --global --no-audit --no-fund "pnpm@${MY_PNPM}" || die
	export PATH="${NPM_CONFIG_PREFIX}/bin:${PATH}"

	# Portage's LDFLAGS carries a trailing -s (see make.conf), which strips the
	# symbol table out of every linked object. Upstream's after-pack gate
	# disassembles the native module and relies on those symbols to tell
	# runtime-dispatched AEGIS code from instructions that really are newer
	# than the x86-64 baseline; with the table stripped it attributes every
	# AVX/AES instruction to the preceding dynamic symbol and fails. Drop the
	# -s word for this package. RESTRICT="strip" stops Portage adding its own
	# strip step back later.
	local ldflag
	local -a myldflags=()
	for ldflag in ${LDFLAGS}; do
		[[ ${ldflag} == "-s" ]] || myldflags+=("${ldflag}")
	done
	export LDFLAGS="${myldflags[*]}"

	# The packaged Electron app has to run on any x86-64 host, not just this
	# build machine, so the native module must not be tuned for the local CPU.
	# scripts/after-pack.js enforces that with a disassembly scan and tells the
	# builder to export exactly these flags and rebuild; do the same before the
	# install step that rebuilds better-sqlite3-multiple-ciphers. Appending puts
	# them last, so they win over anything inherited from make.conf.
	if use amd64; then
		export CFLAGS="${CFLAGS} -march=x86-64 -mtune=generic"
		export CXXFLAGS="${CXXFLAGS} -march=x86-64 -mtune=generic"
	fi

	# Lifecycle scripts must run: electron's postinstall fetches the Electron
	# runtime, and the root postinstall (electron-builder install-app-deps)
	# rebuilds better-sqlite3-multiple-ciphers against Electron's ABI.
	npx --yes "pnpm@${MY_PNPM}" install --frozen-lockfile --store-dir "${store}" \
		|| die "pnpm install failed"

	# better-sqlite3-multiple-ciphers installs with
	# "prebuild-install || node-gyp rebuild", so pnpm install can settle for a
	# downloaded prebuilt. That prebuilt is symbol-less, and upstream's
	# after-pack gate attributes every runtime-dispatched AEGIS instruction to
	# whichever dynamic symbol preceded it, which fails the build. Upstream
	# ships electron:rebuild (electron-rebuild --force) for exactly this, so
	# force the from-source rebuild before packaging.
	npx --yes "pnpm@${MY_PNPM}" run electron:rebuild || die "native rebuild failed"

	# amd64 and arm64 are implicit USE flags from KEYWORDS. ${ARCH} is not
	# reliable in this host's ebuild environment (portage 3.0.84 ebd), where an
	# empty value would fall through and report a bogus unsupported-arch
	# failure, so branch on USE instead. Same idiom as dev-util/pane-bin.
	local tgt
	if use amd64; then
		tgt="build:linux:x64"
	elif use arm64; then
		tgt="build:linux:arm64"
	else
		die "unsupported architecture for the electron-builder linux target"
	fi

	npx --yes "pnpm@${MY_PNPM}" run "${tgt}" || die "pnpm run ${tgt} failed"
}

src_install() {
	# electron-builder writes the deb into directories.output with dpkg's own
	# naming (underscore, arch suffix), so glob instead of hard-coding it.
	local mydeb
	mydeb="$(find dist-electron -maxdepth 1 -name '*.deb' -print -quit)"
	[[ -n ${mydeb} ]] || die "no .deb artefact found in dist-electron/"

	# Debian archives are ar containers of debian-binary, control.tar.* and
	# data.tar.*; only the last one holds the payload.
	local unpack="${T}/deb"
	mkdir -p "${unpack}" || die
	cd "${unpack}" || die
	ar x "${S}/${mydeb}" || die
	tar xf data.tar.* || die

	# cp -a, not doins -r: opt/Pane/Pane is a symlink to the ~225 MB Electron
	# binary and would otherwise be dereferenced into a second copy.
	dodir /opt
	cp -a opt/Pane "${ED}/opt/" || die

	# The deb ships chrome-sandbox as a plain root-owned 0755 file; Chromium's
	# sandbox requires it setuid root.
	fowners root:root /opt/Pane/chrome-sandbox
	fperms 4711 /opt/Pane/chrome-sandbox

	# The desktop entry uses the absolute path, so provide a CLI name for
	# shells and for the runpane remote/workspace integration. dosym -r keeps
	# the link relative, which is what QA expects for /usr/bin entries.
	dosym -r /opt/Pane/pane /usr/bin/pane

	domenu usr/share/applications/pane.desktop
	doicon -s 1024 usr/share/icons/hicolor/1024x1024/apps/pane.png

	local docs
	for docs in LICENSE.electron.txt LICENSES.chromium.html; do
		if [[ -e opt/Pane/${docs} ]]; then
			dodoc "opt/Pane/${docs}"
		fi
	done

	# The deb payload carries only Electron's and Chromium's licences, and
	# upstream's LICENSE is a 1.3 KB AGPL-3 notice that points at the FSF URL
	# rather than reproducing the licence text. Install both: the notice for
	# upstream's copyright statement, and the full AGPL-3 text copied verbatim
	# from the ::gentoo licence store (md5 eb1e647870add0502f8f010b19de32af),
	# kept bzip2-compressed in $FILESDIR because the raw 34 KiB copy trips
	# pkgcheck's 20 KiB per-file SizeViolation limit. The installed names
	# differ from LICENSE.electron.txt so the three files do not collide.
	# cwd is ${T}/deb here, so the notice is addressed through ${S}.
	dodoc "${S}/LICENSE"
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
	elog
	elog "dev-util/pane-bin is the prebuilt alternative to this source build;"
	elog "the two conflict and only one can be installed."
}

pkg_postrm() {
	xdg_icon_cache_update
	xdg_desktop_database_update
	xdg_mimeinfo_database_update
}
