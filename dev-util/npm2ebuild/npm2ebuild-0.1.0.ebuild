# Copyright 2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

DISTUTILS_USE_PEP517=hatchling
PYTHON_COMPAT=( python3_{12..15} )
inherit distutils-r1
distutils_enable_tests pytest

DESCRIPTION="Professional Node.js to Gentoo Ebuild generator"
HOMEPAGE="https://gitlab-ee.thehavennet.org.uk/gentoo/npm2ebuild"
# Pinned to an immutable commit on purpose: the upstream main branch moves, so a
# branch archive changes content without a version bump and breaks Manifest
# checksum verification on every push. Advance the SHA deliberately when bumping.
NPM2EBUILD_COMMIT="75c55ab7781b95c57a38fd02a8c9c08a41e9a907"
SRC_URI="https://gitlab-ee.thehavennet.org.uk/gentoo/npm2ebuild/-/archive/${NPM2EBUILD_COMMIT}/npm2ebuild-${NPM2EBUILD_COMMIT}.tar.gz -> ${P}.tar.gz"

LICENSE="GPL-2"
SLOT="0"
KEYWORDS="~amd64"

RDEPEND="
	dev-python/requests[${PYTHON_USEDEP}]
"
BDEPEND="
	${RDEPEND}
"

S="${WORKDIR}/npm2ebuild-${NPM2EBUILD_COMMIT}"
