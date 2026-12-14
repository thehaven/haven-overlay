# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

DISTUTILS_USE_PEP517=uv-build
PYTHON_COMPAT=( python3_{12..15} )
inherit distutils-r1 pypi

DESCRIPTION="Heuristic-based boilerplate removal tool"
HOMEPAGE="https://github.com/miso-belica/jusText"

LICENSE="Apache-2.0"
SLOT="0"
KEYWORDS="~amd64"

RDEPEND="
	dev-python/lxml[${PYTHON_USEDEP}]
	dev-python/lxml-html-clean[${PYTHON_USEDEP}]
"

# pyproject.toml declares build-backend = "uv_build" and requires
# uv_build>=0.13.10,<0.14, so the backend package needs the same >=0.13 floor
# that ::gentoo's uv_build consumers (e.g. dev-python/gherkin-official) use.
BDEPEND="
	>=dev-python/uv-build-0.13[${PYTHON_USEDEP}]
"

distutils_enable_tests pytest
