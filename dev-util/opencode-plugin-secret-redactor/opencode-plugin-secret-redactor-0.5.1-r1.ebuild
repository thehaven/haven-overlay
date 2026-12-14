# Copyright 2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

# Revision bump, no upstream change. The installed 0.5.1 image on this host was
# built 2026-05-27 23:16:27 (BUILD_TIME 1779920187), before this ebuild gained
# the dual-entrypoint PATCHES and the root `server.js` shim on 2026-10-12. Its
# CONTENTS carried no `server.js` and its `dist/plugin.js` was still the
# 166-byte unpatched upstream file, so OpenCode V2 rejected the plugin with
#   `PluginModule.LoadError: Plugin must export a default definition with an
#    id and an effect or setup function. (cause: SchemaError(Expected object
#    at ["default"]))`
# The bump forces a source rebuild so the patched entrypoint lands.

DESCRIPTION="OpenCode plugin that redacts secrets from tool outputs before agent context"
HOMEPAGE="https://github.com/casonadams/opencode-secret-redactor"
SRC_URI="https://registry.npmjs.org/opencode-secret-redactor/-/opencode-secret-redactor-0.5.1.tgz -> ${P}.tgz"
S="${WORKDIR}/package"

LICENSE="MIT"
SLOT="0"
KEYWORDS="~amd64 ~arm64"

# Local patch: credit_card detection false-positives on long digit runs
# (e.g. SolarEdge Modbus float32-max sentinel). Adds Luhn validation and
# requires complete digit runs ((?<!\d)...(?!\d)). Upstream PR:
# https://github.com/casonadams/opencode-secret-redactor/pull/2
PATCHES=(
	"${FILESDIR}/opencode-plugin-secret-redactor-0.5.1-luhn-credit-card.patch"
	# Dual V1/V2 entrypoint: upstream dist/plugin.js default-exports the
	# SecretRedactor function (V1-only). OpenCode V2 requires the default
	# export to be an object with { id, setup|effect }, so this patch adds a
	# `setup(ctx)` that ports the V1 hooks onto the V2 hook API while keeping
	# the V1 function reachable via the `server` export.
	"${FILESDIR}/opencode-plugin-secret-redactor-0.5.1-dual-entrypoint.patch"
)

src_install() {
	insinto "/usr/$(get_libdir)/node_modules/${PN}"
	doins -r dist package.json
	fperms 0755 "/usr/$(get_libdir)/node_modules/${PN}/dist/plugin.cjs"

	# Root entrypoint shim, for OpenCode resolvers that probe a plugin
	# *directory* via "<dir>/server" then "<dir>/index".
	#
	# Measured on this host (opencode 2.5.1): because package.json declares
	# `exports["."].import`, the loader never takes that path. Every one of
	# the 1211 `loading plugin` records for this id names
	# `entrypoint=.../dist/plugin.js`, both before and after this shim
	# existed. The effective fix is therefore the dual-entrypoint PATCH
	# above, which gives dist/plugin.js a `default` of
	# `{ id: "secret-redactor", setup, server }`. The shim is retained
	# because it is harmless and covers resolvers that ignore `exports`.
	#
	# Reference by PN-PV, not ${P}: on this -r1 ebuild ${P} carries the
	# revision suffix and would name a file that does not exist.
	newins "${FILESDIR}/${PN}-${PV}-server-shim.js" server.js
}
