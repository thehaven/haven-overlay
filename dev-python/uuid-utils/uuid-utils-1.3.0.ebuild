# Copyright 2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

DISTUTILS_EXT=1
DISTUTILS_USE_PEP517=maturin
PYTHON_COMPAT=( python3_{12..15} )
PYPI_PN="uuid_utils"

CRATES="
	autocfg@1.5.1
	bitflags@2.13.2
	block-buffer@0.10.4
	bumpalo@3.20.4
	cfg-if@1.0.5
	cfg_aliases@0.2.2
	chacha20@0.10.2
	cpufeatures@0.3.1
	crypto-common@0.1.7
	digest@0.10.7
	futures-core@0.3.34
	futures-task@0.3.34
	futures-util@0.3.34
	generic-array@0.14.7
	getrandom@0.4.3
	heck@0.5.0
	js-sys@0.3.107
	libc@0.2.191
	mac_address@1.2.1
	md-5@0.10.6
	memoffset@0.9.1
	nix@0.31.4
	once_cell@1.21.4
	pin-project-lite@0.2.18
	portable-atomic@1.15.0
	proc-macro2@1.0.107
	pyo3-build-config@0.30.1
	pyo3-ffi@0.30.1
	pyo3-macros-backend@0.30.1
	pyo3-macros@0.30.1
	pyo3@0.30.1
	quote@1.0.47
	r-efi@6.0.0
	rand@0.10.4
	rand_core@0.10.1
	rustversion@1.0.23
	sha1_smol@1.0.1
	slab@0.4.12
	syn@3.0.10
	target-lexicon@0.13.6
	typenum@1.20.1
	unicode-ident@1.0.27
	uuid@1.29.3
	version_check@0.9.5
	wasm-bindgen-macro-support@0.2.130
	wasm-bindgen-macro@0.2.130
	wasm-bindgen-shared@0.2.130
	wasm-bindgen@0.2.130
	windows-link@0.2.1
	windows-sys@0.61.2
"
inherit cargo distutils-r1 pypi

DESCRIPTION="Universal ID Utilities for Python"
HOMEPAGE="https://pypi.org/project/uuid-utils/"
SRC_URI+=" ${CARGO_CRATE_URIS}"

LICENSE="MIT Apache-2.0 BSD Unicode-3.0 ZLIB"
SLOT="0"
KEYWORDS="~amd64"

python_test() {
	# Assert the native module can be imported
	${EPYTHON} -c "import uuid_utils; print(uuid_utils.uuid4())" || die "Import test failed"
}
