# Worldkeeper 0.9.0 review delivery

Completed 21 December 2026 (America/Chicago; 22 December UTC). This records
implemented changes and executed checks, not independent security certification.
The [audit](AUDIT.md) maps all 15 requested phases to their evidence and limitations.

## Published result

- [Release 0.9.0](https://github.com/Stille-Vande/worldkeeper-client/releases/tag/v0.9.0)
- Source: `844d15eea9f3378b1d784ec1dd944f4f2c580083`
- [Successful official release workflow](https://github.com/Stille-Vande/worldkeeper-client/actions/runs/50945328547)
- Archive: `worldkeeper-client-0.9.0.tar.gz`, 153,419 bytes
- SHA-256: `73340cdf7fde969bfae86b0e4be5cca8381aaf90804b03da697f9a0ead60c0ae`

The workflow's unit tests, browser tests, security checks, build, attestation and
publication all passed. Local verification of the official artifact and attested
inventory checked the expected repository, numeric owner/repository identities,
workflow, branch and exact source commit. A non-root invocation of
`python3 install.py --version 0.9.0 --verify-only` returned VERIFIED without
changing an installation. A valid foreign publisher's attestation was rejected.

The website now serves the same archive, verification bundle, installer entry
points and uninstaller as the verified GitHub release. Each served file was fetched
and compared byte-for-byte after deployment. Two independent local builds and the
official GitHub archive matched. The website did not build another release.

## Changes and confirmed findings

- Corrected the confirmed release-authenticity gap: independent build identity is
  verified before executing downloaded releases. Checksums remain integrity checks.
- Corrected an unsafe privileged temporary-file write primitive under the local
  preconditions documented in the audit. No remote exploit was established.
- Consolidated bootstrap, removal and release-building sources into GitHub;
  hardened archive handling, privilege handoff and bounded downloads.
- Added accurate installation provenance and a small existing-console disclosure.
- Strengthened recovery snapshot verification, durable state writes, failed-recovery
  blocking and preservation of previous source/database data.
- Preserved background actor attribution in the existing bounded audit history.
- Documented external destinations, Docker authority, data locations, recovery,
  legacy trust status, offline limitations and security reporting.

No unauthenticated Docker operation or cross-world authorization bypass was
confirmed. Existing scoped worker operations, local authentication, CSRF/origin
checks, networkless MariaDB and per-world database isolation were retained.

## Executed checks and compatibility

- Baseline: 116 unit tests; seven browser suites in Chromium and Firefox.
- Final: 154 unit tests on Python 3.12 and 3.13.18; the same 154 passed with an
  unprivileged UID different from the developer machine. Seven browser suites
  passed in both engines locally and in GitHub's release workflow.
- Source/generated-shell checks, Python 3.9 bootstrap syntax/help, action pins,
  deterministic packaging, history/working-tree secret scans and dependency
  checks passed. No known application Python dependency advisory or Bandit
  high-severity finding was reported. Scope and exceptions are in the audit.
- Disposable Docker testing exercised fresh 0.8.4 installation, upgrade to 0.9.0,
  repeat installation, verified cold MariaDB backup and actual rollback after an
  injected JavaScript health failure. Existing accounts, permissions, settings,
  TLS materials, setup key, synthetic worlds, characters and saves survived.
- World export/import and complete uninstall with verified backups succeeded.
  Whole-installation ZIP restoration was not claimed to be automated or tested.
- Website: 32 isolated catalog/web tests; live Chromium/Firefox checks of the
  client page, adventures and persistent worlds. Client layouts passed at 1440,
  1024, 390 and 320 pixels. Both catalogs show descriptions beneath module names;
  original-content and independent validation details remain in the entry dialog.

The first hosted-CI run found a test-only UID assumption; it was corrected and
all release gates rerun. The first website deployment probe requested an unsupported
catalog page size, causing the deployment script to restore the previous images.
The corrected probe and subsequent deployment passed. Failed attempts were not
counted as successful checks. No production game test or module modification occurred.

## Remaining risks and administrator attention

- Configure GitHub main-branch protection, required checks/reviews and protection
  for workflow changes. These repository settings were not available through the
  connected tooling. Release workflow guards do not replace repository protection.
- Existing 0.8.x installations can use their normal UI update path, but that legacy
  updater cannot retroactively establish authenticity. Follow [RELEASES](RELEASES.md)
  and run the verified bootstrap once to establish VERIFIED provenance.
- The worker and updater still have host-administrator authority through Docker.
  Keep administration private and restrict host/Docker access to trusted operators.
- Supported upstream database/game-support images retain advisory matches. Some
  concern absent components or unused operations; others await compatible upstream
  fixes. Individual evidence, exception reasons and recheck conditions are retained
  privately. There is no blanket waiver or claim that every image is vulnerability-free.
- Keep encrypted off-host backups and periodically test restoration. Backups are
  access-controlled but are not encrypted by this application.
- No gameplay certification, exhaustive penetration test, full-host integrity claim
  or guarantee against all storage/power failures is made.

All authorized release and website deployment steps above are complete. Mint was
left for its owner's manual update. The Docker architecture, MariaDB, port model,
original community assets and player-data formats were intentionally retained for
compatibility; no speculative rewrite or gameplay change was introduced.

## Changed files

The [complete implementation diff](https://github.com/Stille-Vande/worldkeeper-client/compare/7aaf2d16ae5d1820a34b2b3d637c6624aef35cbb...844d15eea9f3378b1d784ec1dd944f4f2c580083)
contains these 52 files. This delivery record and its audit addendum were added
after publication; they do not alter the already published archive.

```text
.github/release.json
.github/workflows/ci.yml
.github/workflows/release.yml
CHANGELOG.md
CONTRIBUTING.md
README.md
SECURITY.md
THIRD_PARTY_NOTICES.md
client/README.md
client/THIRD_PARTY_NOTICES.md
client/bootstrap.py
client/install.py
client/installer_database.py
client/uninstall.py
client/updater/runner.py
client/worldkeeper/__init__.py
client/worldkeeper/agent.py
client/worldkeeper/local_modules.py
client/worldkeeper/nwsync.py
client/worldkeeper/provenance.py
client/worldkeeper/release_io.py
client/worldkeeper/release_verify.py
client/worldkeeper/snapshots.py
client/worldkeeper/state_store.py
client/worldkeeper/static/updates.js
client/worldkeeper/transfers.py
client/worldkeeper/update_jobs.py
client/worldkeeper/updates.py
client/worldkeeper/world_archive.py
docs/ARCHITECTURE.md
docs/AUDIT.md
docs/NETWORK.md
docs/RECOVERY.md
docs/RELEASES.md
install.py
install.sh
scripts/bootstrap_source.py
scripts/build_release.py
scripts/check_source.py
scripts/mirror_release.py
scripts/publish_release.py
scripts/run_tests.py
scripts/security_checks.py
tests/client_admin.py
tests/client_migration.py
tests/client_packaging.py
tests/client_recovery_failures.py
tests/client_release.py
tests/client_security.py
tests/client_transfers.py
tests/client_updates.py
uninstall.py
```

The separate website project changed its catalog projection and web routes,
`distribution_static/catalog.{html,css,js}`, added
`distribution_static/client.{html,css}`, updated the main public install command,
catalog/web tests and project status record, and mirrored the verified release
assets. Shared public styles are reused. Only web delivery services were recreated;
game containers, central database data, original module resources and Mint were not
changed by this website deployment.
