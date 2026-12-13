# Copyright 2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

DISTUTILS_USE_PEP517=hatchling
PYTHON_COMPAT=( python3_{12..15} )
PYPI_PN="pydantic"
inherit distutils-r1 pypi

DESCRIPTION="Data validation using Python type hints"
HOMEPAGE="https://github.com/pydantic/pydantic"

LICENSE="MIT"
SLOT="0"
KEYWORDS="~amd64"

# sdist [build-system].requires: hatchling + hatch-fancy-pypi-readme>=22.5.0.
# distutils-r1 already derives gpep517/hatchling from DISTUTILS_USE_PEP517; the
# metadata-hook plugin it cannot know, and without it the wheel build dies with
# `UnknownPluginError: Unknown metadata hook: fancy-pypi-readme`.
BDEPEND="
	${PYTHON_DEPS}
	${DISTUTILS_DEPS}
	>=dev-python/hatch-fancy-pypi-readme-22.5.0[${PYTHON_USEDEP}]
"

RDEPEND="
	~dev-python/pydantic-core-2.50.2[${PYTHON_USEDEP}]
	>=dev-python/typing-extensions-4.14.1[${PYTHON_USEDEP}]
	>=dev-python/annotated-types-0.6.0[${PYTHON_USEDEP}]
	>=dev-python/typing-inspection-0.4.2[${PYTHON_USEDEP}]
"
