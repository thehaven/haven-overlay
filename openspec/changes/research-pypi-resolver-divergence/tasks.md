# Tasks - research-pypi-resolver-divergence

Determine why CPython's resolver cannot resolve `pypi.org` on this host while curl
fetches the same URL with HTTP 200, then record the remediation options and the
route to whichever schema applies. Every claim in the findings carries the command
that produced it and its output.

## Hard constraints

- Do NOT fix anything. No `/etc/resolv.conf`, `/etc/nsswitch.conf` or `resolved.conf`
  edit; no `systemctl restart systemd-resolved`; no ebuild, test or
  `scripts/tests/upstream_probe.py` change.
- Do NOT run a state-changing diagnostic without operator approval:
  `resolvectl flush-caches`, `resolvectl reset-server-features`, a resolver restart
  and any `DNSSEC=` change all qualify. Note the approval in the findings next to
  the command, with its date.
- Do NOT edit `/etc/nsswitch.conf` to test H3. Use a throwaway mount or network
  namespace so the host's configuration is untouched.
- Do NOT record a claim without the command and output beside it. A recall, a
  recollection of a prior incident, or "this is probably Tailscale" is tagged
  `[unverified]` and never promoted to a finding on its own.
- Do NOT make any guard pass by widening its skip, and do NOT remove
  `HAVEN_OVERLAY_NET_STRICT=1`. The 8 skips are correct today; they are reporting
  a real egress defect.
- Do NOT write outside the working directory. Scratch goes in `.scratch-*`
  (gitignored); the findings land in this change's own directory.
- Every pytest invocation needs `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` on this host: the
  installed hydra-core registers a pytest11 plugin that aborts collection because of
  the hydra-core/omegaconf mismatch.

## 1. Capture the evidence — reproducible baseline

- [ ] 1.1 Record the CPython failure and the curl success against the same URL, in one file, with the commands visible. [unit]

  **Verification:** `findings.md` contains a block whose `pytest … -q -rs` output shows `8 skipped` and every skip line carries `gaierror(-2, 'Name or service not known')` and the `https://pypi.org/…` URL, immediately followed by a `curl -o /dev/null -w '%{http_code}'` block showing `200`. **Negative control:** re-running both commands an hour later reproduces the same pair of outcomes; if it does not, the finding is "intermittent" and that is recorded instead.

- [ ] 1.2 Record the resolution stack: `nsswitch.conf` `hosts:` line, `resolv.conf` nameservers and search domains, `curl --version` resolver feature, and `getent ahostsv4` for `pypi.org`, `files.pythonhosted.org`, `example.com` and `gentoo.org`. [unit]

  **Verification:** `findings.md` reproduces the zone-specific asymmetry — `pypi.org` has no answer while the other three each have an address — and quotes the `hosts: … resolve [!UNAVAIL=return] … dns` line verbatim. **Negative control:** the asymmetry must hold for a second URL on the failing zone (`https://pypi.org/simple/`) and a second on a working one; a single-URL result is not a finding.

- [ ] 1.3 Record what the validator says, and what a non-validating client gets for the same name. [unit]

  **Verification:** `resolvectl query pypi.org` prints `resolve call failed: DNSSEC validation failed: signature-expired`, while `dig +short pypi.org` prints four addresses and `dig +dnssec +noall +answer pypi.org` prints an `RRSIG A` line whose validity window brackets `date -u` with hours to spare. **Negative control:** if the RRSIG window does **not** bracket the current time, hypothesis H2 is back in play and task 2.1 must run before any other; record which way it went.

## 2. Discriminate the hypotheses

- [ ] 2.1 Test H2 (clock): confirm the clock is synchronised and the offset is under a second. [unit]

  **Verification:** `timedatectl` reports `System clock synchronized: yes` and `NTP service: active`; `date -u` agrees with the RRSIG window to within minutes. Recorded as **eliminated** only when both hold. **Negative control:** a deliberately shifted `TZ` does not change the reading — if it does, the observation is about the wrong clock and the task is void.

- [ ] 2.2 Test H1 (local validation rejects the chain) with a validating and a non-validating query against the same server. [integration]

  **Verification:** `delv @100.100.100.100 pypi.org` either reproduces `signature-expired` (H1 confirmed at the server-plus-validator boundary) or returns the addresses (H1 is a local-resolver defect), and `dig +cd pypi.org @100.100.100.100` returns the addresses in both cases. Both outputs pasted. **Negative control:** the pair must disagree with `resolvectl query` in exactly one direction; if all three agree, the resolver under test is not the one systemd-resolved uses and the test proves nothing.

- [ ] 2.3 Localise which signature is judged expired: the `A` RRset, the `pypi.org` DNSKEY set, or the `org` DS delegation. [integration]

  **Verification:** `dig +dnssec pypi.org DNSKEY` and `dig +dnssec pypi.org DS` each show their `RRSIG` window, and exactly one of the three windows fails to bracket `date -u` — or none does, which points at a cached copy rather than a live signature and hands the question to task 2.4. All windows pasted with the comparison spelled out.

- [ ] 2.4 Test H6 (stale cached RRset) — **requires operator approval** because it changes resolver state. [integration]

  **Verification:** with approval recorded, `resolvectl flush-caches` followed by `resolvectl query pypi.org` either returns the addresses (H6 confirmed: the failure was cache state, and it will recur until the cause of the bogus cache entry is known) or reproduces `signature-expired` (H6 eliminated for this instant). Both outputs pasted, with the timestamp between them.

- [ ] 2.5 Test H3 (nss-resolve terminates the chain) in a throwaway namespace. [integration]

  **Verification:** inside `unshare -m` (or an equivalent), bind-mount an `nsswitch.conf` whose `hosts:` line omits `resolve`, then `getent ahostsv4 pypi.org` returns the addresses while the unmodified host does not. The host's own `getent` result is re-checked afterwards and is unchanged. **Negative control:** `diff` of the real `/etc/nsswitch.conf` against its pre-test copy is empty — the test did not touch the host.

- [ ] 2.6 Test H4 (curl bypasses NSS) with a client that does not. [unit]

  **Verification:** `openssl s_client -connect pypi.org:443 -servername pypi.org </dev/null` fails with a resolution error in the same environment where `curl -o /dev/null -w '%{http_code}' https://pypi.org/` prints `200`; `curl --version` shows `c-ares`. That triple is the evidence that the difference is the resolver library, not the network path.

- [ ] 2.7 Test H5 (the tailnet forwarder) from a second host, if one is available. [integration]

  **Verification:** the same `resolvectl query pypi.org` on a second tailnet host either fails identically (the forwarder is common cause) or succeeds (this host's validator is the defect). If no second host is available, the task is recorded as **not run**, not as passed.

## 3. Evaluate the remediation options

- [ ] 3.1 For each option in `README.md`'s remediation table, record what it would change, whether it survives a reboot, and what it costs in security or maintenance. [docs]

  **Verification:** the table gains a "verdict" column with one row per option, each naming the hypothesis it addresses; no row is marked "recommended" without a matching confirmed hypothesis. **Negative control:** an option that only makes the test suite green (for example `HAVEN_OVERLAY_PYPI_BASE_URL`) is explicitly recorded as a workaround that hides the defect, not as a remediation.

- [ ] 3.2 Confirm the guards' behaviour is the intended one under each option, with the probe's own switches. [unit]

  **Verification:** with the resolver repaired in a namespace (not on the host), `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest scripts/tests/test_mcp_proxy_for_aws_ebuild.py -q` reports `0 skipped` and the PyPI assertions actually run; with `HAVEN_OVERLAY_NET_STRICT=1` and the failure reintroduced, the same command exits 1 rather than skipping. **Negative control:** no count of passing tests changes because a test was deleted — `git diff --stat master..HEAD -- scripts/` is empty for this change.

## 4. Synthesis, routing, record

- [ ] 4.1 Write `findings.md`: one section per hypothesis with status (confirmed / eliminated / not run), the command and output that decided it, and the residual uncertainty. [docs]

  **Verification:** every hypothesis ID in `README.md` appears exactly once in `findings.md`; `grep -c '^### H' findings.md` equals 6; no section contains a claim without an adjacent command block. **Negative control:** a section whose status is "confirmed" but whose evidence block is absent fails a reviewer read — that is the failure mode this task exists to prevent.

- [ ] 4.2 Write `synthesis.md` with the root cause (or the narrowed set), the recommended option, and the route: a `fix` change if a configuration change is warranted, `tech-eval` if a replacement resolver must be chosen, or nothing if the guard's skip is the correct end state. [docs]

  **Verification:** `synthesis.md` names exactly one route, and that route's schema is one of `fix`, `tech-eval`, or none; the recommendation cites the confirmed hypothesis by ID. **Negative control:** a synthesis that names no route, or names two, is incomplete — the research schema archives a record, it does not leave the operator without a next step.

- [ ] 4.3 Record the snapshot so a later reader can tell whether the world moved: kernel, `systemd --version`, Tailscale version, and the date of every measurement. [docs]

  **Verification:** the snapshot block in `findings.md` lists the four values and the measurement date (`2026-12-11` for the baseline in `README.md`).

- [ ] 4.4 `openspec validate --strict` passes for this change. [docs]

  **Verification:** `openspec validate research-pypi-resolver-divergence --type change --strict` prints `is valid` and the `skip_specs` INFO line.
