# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

# bump engine: these packages are released in lockstep and must track PV.
BUMP_LOCKSTEP_PACKAGES="dev-python/lance-namespace-urllib3-client"

DISTUTILS_USE_PEP517=hatchling
PYTHON_COMPAT=( python3_{12..15} )
PYPI_PN="lance_namespace"

inherit distutils-r1 pypi

DESCRIPTION="Lance Namespace interface and plugin registry"
HOMEPAGE="https://github.com/lancedb/lance-namespace"

LICENSE="Apache-2.0"
SLOT="0"
KEYWORDS="~amd64"

# Pin the urllib3 client plugin to the exact 0.13.0 release to match
# the lance-namespace 0.13.0 interface version. Bump together.
RDEPEND="
	=dev-python/lance-namespace-urllib3-client-0.13.0*
"

# Upstream test suite requires a running lance-namespace server.
RESTRICT="test"
