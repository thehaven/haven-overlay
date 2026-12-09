# Copyright 2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

PYTHON_COMPAT=( python3_{12..15} )
DISTUTILS_USE_PEP517=hatchling

inherit distutils-r1 optfeature

DESCRIPTION="Layered book fingerprinting, validation and metadata repair for ebook libraries"
HOMEPAGE="https://gitlab-ee.thehavennet.org.uk/haven/book-doctor"
# GitLab generates tag archives on demand, so the URI extension selects the
# compression. .tar.bz2 is honoured (verified: `file` reports "bzip2 compressed
# data, block size = 900k" and `bzip2 -tv` says ok) and is 2316987 B against
# 3081980 B for the .tar.gz — 24.8% smaller for the identical 2516-entry tree.
# PKG-1 in files/PKGCHECK-TRIAGE.md; pkgcheck's BetterCompressionUri asked for it.
SRC_URI="https://gitlab-ee.thehavennet.org.uk/haven/${PN}/-/archive/v${PV}/${PN}-v${PV}.tar.bz2"

S="${WORKDIR}/${PN}-v${PV}"

LICENSE="MIT"
SLOT="0"
KEYWORDS="~amd64"
IUSE="test"
RESTRICT="!test? ( test )"

# dev-python/httpx is deprecated in the master tree (profiles/package.deprecated,
# line 78, entry dated 2026-04-01, rationale
# https://github.com/encode/httpx/discussions/3784) because upstream stopped
# accepting bug reports — a policy stance, not a rename or an API break. That file
# is the whole origin of pkgcheck's DeprecatedDep warning (MetadataCheck reads
# target_repo.deprecated), and the entry is package-level, so it survives version
# bumps: dev-python/httpx-0.29.0 is in the tree and still flagged. It stays:
# book-doctor imports the `httpx` module in 27 modules (29 import lines) and
# declares httpx>=0.27, and 81 ebuilds in the master tree still depend on it.
# dev-python/httpx2 is the Pydantic fork and installs only the `httpx2`/`httpcore2`
# modules; its alias_httpx() is opt-in (no .pth shim) and its own docstring says
# "Libraries should never call this", so swapping the atom would satisfy pkgcheck
# and break `import httpx` at runtime. The RDEPEND parity check in python_compile()
# would also reject an httpx2 atom, since it does not match the upstream
# Requires-Dist name. pkgcheck's DeprecatedDep warning is expected until
# book-doctor migrates. PKG-3 in files/PKGCHECK-TRIAGE.md.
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

# PKG-2 in files/PKGCHECK-TRIAGE.md. distutils_enable_tests must stay below this
# assignment: it reads EPYTEST_PLUGINS to build the test BDEPEND.
#
# EAPI 8 leaves EPYTEST_PLUGIN_AUTOLOAD=1 when EPYTEST_PLUGINS is unset
# (python-utils-r1.eclass:_set_epytest_plugins), so pytest autoloads every
# pytest11 entry point present in the build environment. On the dev host that set
# is pkgcore, langsmith_plugin, hydra_pytest, asyncio, anyio and respx — none of
# which this suite uses; hydra_pytest is exactly what the "-p no:hydra_pytest"
# argument below exists to suppress. Declaring the array pins autoloading off
# (EPYTEST_PLUGIN_AUTOLOAD defaults to empty) and loads the one plugin the suite
# does need: pyproject sets asyncio_mode = "auto" and 111 test functions are
# `async def`, with no async hook in tests/conftest.py. Setting this array also
# makes distutils-r1 add dev-python/pytest-asyncio[${PYTHON_USEDEP}] to the test
# BDEPEND, so do not list it manually above.
EPYTEST_PLUGINS=( pytest-asyncio )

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
	# USE=-test and python_test() then never runs (an early release shipped
	# with 6 of 11 runtime dependencies).
	printf '%s\n' "${RDEPEND}" > "${T}/rdepend.txt"
	"${PYTHON}" "${FILESDIR}/ebuild_deps.py" check \
		--pyproject "${S}/pyproject.toml" \
		--rdepend "${T}/rdepend.txt" \
		|| die "RDEPEND does not match Requires-Dist"
}

python_test() {
	# Run unit tests only; skip slow/integration/network/smoke markers.
	# `not allow_network` is required, not decorative: three tests in
	# tests/audiobookshelf/test_normalize.py::TestProbeFeed opt out of the
	# autouse no-network guard with the `allow_network` marker, so without this
	# clause they hit live RSS (NPR's Planet Money feed) under portage's
	# network-sandbox and fail. The repo's own `make test-unit` excludes the
	# same set; the override-ini below clears pyproject's addopts, so this
	# expression is the only filter that applies here.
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
	# Import smoke. An early release shipped an import-time
	# ModuleNotFoundError that every other gate passed, so prove the CLI and
	# audiobookshelf entry modules import. Inline rather than a pytest module:
	# it is a second, independent gate that does not depend on pytest
	# collection, so it still runs when the marker filter would deselect it or
	# a collection error would abort the suite. The archive also ships an
	# equivalent pytest gate (tests/test_import_smoke.py).
	#
	# BOOKDOCTOR_STATE_ROOT is belt-and-braces, not a current requirement:
	# nothing resolves state_root() at import time any more, and
	# bookdoctor.paths.state_root() degrades to a per-user directory when there
	# is no pyproject.toml ancestor rather than resolving into site-packages.
	# Pinning ${T}/state keeps any such resolution inside the sandbox's
	# writable temp tree instead of the build tree or the build user's $HOME.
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
		-m "not slow and not integration and not network and not allow_network and not smoke" \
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
# It deliberately does not run `bookdoctor --help`: this probe is scoped to the
# dependency contract, and `--help` additionally walks for a repository root
# (bookdoctor.paths.repo_root_or_none). That walk no longer raises in an
# installed layout — state_root() degrades to a per-user directory and the
# parser reports the root as unknown — so keeping --help out of this probe is
# scope, not a workaround for a defect.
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
