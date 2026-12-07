# Copyright 2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

PYTHON_COMPAT=( python3_{12..14} )
DISTUTILS_USE_PEP517=hatchling

inherit distutils-r1 optfeature

DESCRIPTION="Layered book fingerprinting, validation and metadata repair for ebook libraries"
HOMEPAGE="https://gitlab-ee.thehavennet.org.uk/haven/book-doctor"
SRC_URI="https://gitlab-ee.thehavennet.org.uk/haven/${PN}/-/archive/v${PV}/${PN}-v${PV}.tar.gz"

S="${WORKDIR}/${PN}-v${PV}"

LICENSE="MIT"
SLOT="0"
KEYWORDS="~amd64"
IUSE="test"
RESTRICT="!test? ( test )"

# dev-python/httpx is deprecated in the master tree (profiles/package.deprecated,
# 2026-04-01) because upstream stopped accepting bug reports — a policy stance,
# not a rename or an API break. It stays: book-doctor imports the `httpx` module
# in 54 places and declares httpx>=0.27, and 69 ebuilds in the master tree still
# depend on it. dev-python/httpx2 is the Pydantic fork and installs only the
# `httpx2` module; its alias_httpx() is opt-in (no .pth shim), so swapping the
# atom would satisfy pkgcheck and break `import httpx` at runtime. The RDEPEND
# parity check in python_compile() would also reject an httpx2 atom, since it
# does not match the upstream Requires-Dist name. pkgcheck's DeprecatedDep
# warning is expected until upstream migrates.
RDEPEND="
	$(python_gen_cond_dep '
		>=dev-python/imagehash-4.3[${PYTHON_USEDEP}]
		>=dev-python/pillow-10.0[${PYTHON_USEDEP}]
		>=dev-python/rapidfuzz-3.0[${PYTHON_USEDEP}]
		>=dev-python/httpx-0.28[${PYTHON_USEDEP}]
		>=dev-python/pydantic-2.0[${PYTHON_USEDEP}]
		>=dev-python/httpx-retries-0.5.0[${PYTHON_USEDEP}]
		>=dev-python/pyjwt-2.8[${PYTHON_USEDEP}]
		>=dev-python/defusedxml-0.7.1[${PYTHON_USEDEP}]
		>=dev-python/mutagen-1.47.0[${PYTHON_USEDEP}]
		>=dev-python/jinja2-3.1[${PYTHON_USEDEP}]
		>=dev-python/cryptography-50.0.0[${PYTHON_USEDEP}]
	')
"
BDEPEND="
	sys-apps/texinfo
	test? (
		$(python_gen_cond_dep '
			>=dev-python/pytest-8.0[${PYTHON_USEDEP}]
			>=dev-python/pytest-cov-5.0[${PYTHON_USEDEP}]
		')
	)
"

distutils_enable_tests pytest

src_compile() {
	distutils-r1_src_compile
	# Build GNU info from texinfo source
	if [[ -f doc/bookdoctor.texi ]]; then
		makeinfo doc/bookdoctor.texi -o doc/bookdoctor.info || die
	fi
}

src_install() {
	distutils-r1_src_install
	# Man pages
	if [[ -f man/man1/bookdoctor.1 ]]; then
		doman man/man1/bookdoctor.1
	fi
	if [[ -f man/man5/bookdoctor-config.5 ]]; then
		doman man/man5/bookdoctor-config.5
	fi
	# GNU info
	if [[ -f doc/bookdoctor.info ]]; then
		doinfo doc/bookdoctor.info
	fi
	einstalldocs
	# Config example (never overwrite existing config.toml)
	if [[ -f etc/bookdoctor/config.toml.example ]]; then
		insinto /etc/bookdoctor
		newins etc/bookdoctor/config.toml.example config.toml.example
	fi
}

# Runs once per enabled implementation, on every install path.
python_compile() {
	# distutils-r1_python_compile must come first: the eclass phase hook
	# dies if the wheel was not built by distutils-r1_python_compile.
	distutils-r1_python_compile
	# CLIPKG-01: RDEPEND must match the Requires-Dist metadata. This runs in
	# the compile phase, not python_test(), because the package installs with
	# USE=-test and python_test() then never runs (that is how 0.3.0 shipped
	# with 6 of 11 runtime dependencies).
	printf '%s\n' "${RDEPEND}" > "${T}/rdepend.txt"
	"${PYTHON}" "${FILESDIR}/ebuild_deps.py" check \
		--pyproject "${S}/pyproject.toml" \
		--rdepend "${T}/rdepend.txt" \
		|| die "RDEPEND does not match Requires-Dist"
}

python_test() {
	# Run unit tests only; skip slow/integration/network/smoke markers.
	# Override pyproject addopts (coverage + fail_under) and filterwarnings=error
	# which are fragile in the ebuild sandbox.
	#
	# Deselect 3 slot-protection tests on py3.12 only: CPython 3.12 has a
	# bug in @dataclass(frozen=True, slots=True) where assigning a
	# non-existent field raises TypeError (from super().__setattr__) instead
	# of FrozenInstanceError (subclass of AttributeError). Fixed in 3.13+.
	#
	# The import smoke below deliberately runs BEFORE the epytest marker
	# filter: it is an inline interpreter invocation, not a pytest item, so
	# the marker expression cannot deselect it. The RDEPEND parity check lives
	# in python_compile() instead, because this phase does not run with
	# USE=-test.
	#
	# Import smoke. The 0.3.0 defect was an import-time
	# ModuleNotFoundError, so prove the CLI and audiobookshelf entry modules
	# import. Inline rather than a pytest module: it is a second, independent
	# gate that does not depend on pytest collection, so it still runs when the
	# marker filter would deselect it or a collection error would abort the
	# suite. v0.3.1 additionally ships an equivalent archived test
	# (tests/test_import_smoke.py). BOOKDOCTOR_STATE_ROOT keeps dedupe.py's
	# import-time state_dir() inside ${T} instead of the build tree.
	BOOKDOCTOR_STATE_ROOT="${T}/state" \
		"${EPYTHON}" -c 'import bookdoctor.cli, bookdoctor.audiobookshelf' \
		|| die "import smoke test failed"

	local deselect=()
	if [[ ${EPYTHON} == python3.12 ]]; then
		deselect+=(
			--deselect tests/sources/test_base.py::test_source_result_slots_prevent_arbitrary_attrs
			--deselect tests/retry/test_retry.py::test_retry_config_slots_prevent_arbitrary_attrs
			--deselect tests/delta/test_delta.py::TestScoreDeltaInvariants::test_score_delta_slots_protect_attributes
		)
	fi
	epytest \
		-m "not slow and not integration and not network and not smoke" \
		-p no:hydra_pytest \
		--override-ini="addopts=" \
		--override-ini="filterwarnings=" \
		"${deselect[@]}" \
		|| die "tests failed"
}

# Non-fatal per-target runtime-dependency probe, run once per enabled Python
# implementation through python_foreach_impl (which exports PYTHON, the
# interpreter path, for each target).
#
# The probe itself never dies: a failing import only warns. (The surrounding
# python_targets iteration is still subject to the usual eclass validation.)
# Aborting instead would only record a broken install as a failed merge, since
# a failing pkg_postinst cannot uninstall the package or roll back the merge.
# The normative gates are python_compile() (RDEPEND parity) and python_test()
# (import smoke).
#
# It deliberately does not run `bookdoctor --help`: the installed layout
# additionally requires $BOOKDOCTOR_STATE_ROOT because of a separate
# RepoRootNotFoundError (bookdoctor/paths.py), and this probe must test the
# dependency contract, not that unrelated defect.
_bookdoctor_postinst_probe() {
	local out
	if ! out=$( "${PYTHON}" -c 'import mutagen, jinja2, jwt, defusedxml, cryptography, bookdoctor.tag_editor' 2>&1 ); then
		ewarn "bookdoctor[${EPYTHON}]: runtime dependency import probe FAILED"
		ewarn "${out##*$'\n'}"
		ewarn "The merge is unaffected; the warning clears once the missing"
		ewarn "packages are installed and =app-misc/${PF} is re-emerged."
	fi
}

pkg_postinst() {
	elog "book-doctor ships a config example at /etc/bookdoctor/config.toml.example"
	elog "Copy it to /etc/bookdoctor/config.toml to customise behaviour."
	elog ""
	elog "Optional runtime features:"
	optfeature "Calibre backend (ebook library management)" app-text/calibre

	python_foreach_impl _bookdoctor_postinst_probe
}
