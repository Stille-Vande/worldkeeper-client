# Worldkeeper engineering review — 21 December 2026

This is a source and implementation review, with executed tests listed below. It
is not independent certification, an exhaustive penetration test, or a promise
that all vulnerabilities have been found. Community modules and player data were
not modified. Production and Mint installations were not used for destructive tests.

## Starting point

Reviewed all 100 tracked files at
`7aaf2d16ae5d1820a34b2b3d637c6624aef35cbb` (0.8.4), including installation,
removal, Docker definitions, worker/API authorization, browser code, persistence,
transfers, recovery, packaging, workflows and tests. The website's separate shell
and Python bootstraps were also inspected. The baseline passed **116 unit tests**
and **seven browser suites in Chromium and Firefox**.

The actual website and GitHub 0.8.4 release archives were byte-for-byte identical:
143,496 bytes, SHA-256
`f33dec756b8a966bfdef33c91eb876cad556a64e55d24b1525261be0b482a931`.
This establishes observed equality, not independent publisher authentication.
The installed source, including `install.py`, was already retained under
`PREFIX/releases/VERSION`; cleanup of the bootstrap's temporary directory did
not remove the installed source.

## Findings and changes

| Finding | Classification and disposition |
| --- | --- |
| Website bootstrap and updater authenticated neither the publisher nor build identity independently of release metadata | Confirmed supply-chain trust gap. Added GitHub artifact-attestation verification with the official pinned verifier, exact repository/owner/workflow/source identities, before execution. No compromise was observed. |
| Privileged installer used a predictable temporary filename for configuration writes | Confirmed unsafe file-write primitive where a local actor can write that directory. Replaced with exclusive temporary files, descriptor-based permissions, atomic replacement and flushing. A synthetic regression verifies an unrelated link target remains unchanged. No remote exploit or new unauthenticated privilege escalation was established. |
| Website maintained two independent bootstrap implementations | Consolidated into generated assets from the GitHub sources. Git checkout and website entry points select the same published release. Explicit development installation remains available, labeled UNVERIFIED. |
| Release builder included local untracked files and did not identify its source commit | Builds now use clean tracked Git blobs only, reject unsupported entries, check consistent versions, and include the exact source commit. Archive generation is deterministic. |
| Release workflow combined building and publishing credentials and lacked attestations/security checks | Separated checks, build, attestation and publishing jobs with least-privilege permissions. Exact official main-branch push required; pull requests cannot publish. Third-party actions are pinned. Publisher verifies the attested artifact inventory and refuses replacement of published bytes. |
| No durable installation authenticity record | Added nonsecret provenance and retained private evidence. VERIFIED requires successful protected cryptographic handoff; legacy absence is UNKNOWN and source installs are UNVERIFIED. Runtime integrity remains UNKNOWN. |
| Recovery copies were not independently content/ownership checked before success markers | Added SHA-256/mode/UID/GID inventories, before/after restoration verification and accurate created/verified/restored distinctions. Failed database data and previous sources are retained. |
| Manual recovery failures could leave completion ambiguous | Require restored management health and use the existing recovery-required mutation block when recovery cannot be verified. Persist maintenance/configuration changes before proceeding. |
| Background provisioning/import/export lost acting-account context | Preserve context in threads and record safe job identifiers/error classes. No request bodies or credentials are added to ordinary activity records. |
| Version/changelog and trust documentation were inconsistent | Align runtime version reporting and document installation, authentication, network destinations, privileged boundaries, update/recovery limits and legacy migration. |

Other improvements extend existing safeguards: bounded release downloads and
redirects, complete decompression limits, exact archive paths, duplicate/conflict
and link rejection, protected root handoff, version pinning and verification-only
mode. Archive files are not executed to discover their version. Installer/removal
entry points and the website mirror share the canonical implementations.

## Existing protections retained

- The console has no Docker socket. The worker exposes fixed operations over a
  Unix socket, checks current permissions and assigned worlds server-side, and
  checks Docker resource ownership. The updater is installation-scoped.
- Administration retains host/origin/CSRF checks, bounded bodies, secure local
  sessions, rate limits, scrypt password hashes and session revocation.
- Local MariaDB has no network/TCP listener. Per-world accounts and socket relays
  restrict schema access. Explicit external database connections retain verified TLS.
- Catalog/file fetching uses fixed HTTPS destinations, bounded manifests and
  hash/size checks. Community metadata does not authorize arbitrary worker URLs.
  Private LAN database configuration remains an explicit administrative operation.
- Imports copy accepted game data; they do not execute uploaded host installers or
  arbitrary plugins. Existing world ZIP formats, database formats and module bytes
  remain unchanged. Game resource interpretation still trusts the game engine.
- Updates retain active-world/job/free-space checks, maintenance locks, cold
  snapshots, old images/source, rollback and failed-recovery mutation blocking.
- Containers retain restricted capabilities, no-new-privileges, bounded resources,
  logging limits and scoped mounts. The worker and updater still have effective
  host-administrator authority through Docker; this is not hidden by the UI.

No unauthenticated Docker operation or cross-world authorization bypass was
confirmed. Adequate existing safeguards were not replaced merely to change design.

## Requirement coverage

| Requested phase | Review and implementation evidence |
| --- | --- |
| 1. Repository/architecture | Complete baseline file inventory, test baseline and findings above. |
| 2. GitHub installation source | Root entry points, `client/bootstrap.py`, generated standalone `install.py`, canonical installer/uninstaller; website mirrors release assets. |
| 3. Unified release pipeline | `build_release.py`, `publish_release.py`, `mirror_release.py`, CI/release workflows; one builder and exact source/artifact identity. |
| 4. Bootstrap | `release_io.py`, `release_verify.py`, `bootstrap.py`; synthetic malformed archives, metadata, interruption, identity, privilege-handoff and cleanup tests. |
| 5. Provenance | `provenance.py`, protected evidence, local inspection command and collapsed update-view details. |
| 6. Docker boundary | Worker/updater/installer resource, label, image, mount and command review; existing isolation/ownership tests retained. |
| 7. Authentication/authorization | Current permissions checked for API and streams; account, cross-world, CSRF, session, transfer and update tests. |
| 8. External traffic/files | [Network inventory](NETWORK.md), fixed fetch destinations, redirect policy and archive/import boundary tests. |
| 9. Updates/recovery | Synthetic failure matrix and real disposable upgrade/cold-database rollback with unhealthy JavaScript injection. |
| 10. Backups/data | Verified cold snapshots, migration archive re-read, ZIP inventory/size/hash checks, portable round trip and uninstall backup tests. |
| 11. Logging | Existing bounded audit history extended with background actor attribution and safe failure correlation. |
| 12. Integrity visibility | Small existing update-page disclosure; release trust explicitly separated from runtime/host integrity. |
| 13. Tests | Existing suite extended, isolated browser tests, dependency/history/source scans and disposable Docker installation tests. |
| 14. Documentation | README/manual, ARCHITECTURE, NETWORK, RELEASES, RECOVERY, SECURITY, changelog and this report. |
| 15. Compatibility | Real 0.8.4 upgrade/reinstall plus preservation of accounts, permissions, settings, TLS, local modules, native persistence and synthetic characters/saves. |

## Executed validation

- **154 unit tests passed on Python 3.12 and Python 3.13.18.** These use synthetic files and mocked
  Docker/network services. Failure injection covers download interruption,
  checksum/provenance/metadata rejection, malformed or missing files, build failure,
  migration/worker/console/JavaScript failure, failed snapshot restoration,
  concurrent maintenance, low space, interrupted update state and ownership errors.
- **Seven browser suites passed in Chromium and Firefox**, including local setup,
  restricted access, settings, local imports, NWSync, transfers and updates.
- Source syntax, Python 3.9 bootstrap syntax/help, generated shell equality, shell
  syntax, license consistency and immutable action-pin checks passed.
- Git history scanning covered all 18 pre-review commits with no detected secrets;
  the candidate working tree also had no detected secrets. Python dependency audit
  found no known advisories in the resolved application dependencies. These are
  scanner results with a date/scope, not proofs that secrets or vulnerabilities
  cannot exist.
- Bandit reported no high-severity findings. Reviewed remaining heuristics cover
  fixed subprocess argument lists, private temporary directories/container tmpfs,
  intentional internal/game listeners, validated SQL identifiers and intentionally
  empty game passwords. They are not suppressed or represented as confirmed bugs.
- Fresh candidate client, updater and gateway image scans had no advisory or secret
  matches. Database/game-support images still have upstream advisory matches; see
  the disposition policy below. Images were scanned offline from exported images
  using an updated vulnerability database, without the production Docker socket.
- Real official GitHub CLI build provenance was cryptographically verified without
  account credentials; that valid foreign-publisher bundle was then rejected by
  Worldkeeper's repository/workflow policy. Acceptance of Worldkeeper's first new
  signed artifact is additionally required by its trusted publishing workflow.
- A disposable nested Docker host completed fresh **0.8.4 installation**, local
  administrator setup, restricted account creation, private synthetic module import,
  stopped provisioning, **0.8.4 → 0.9.0 upgrade**, and repeated installation.
  Accounts, permissions, module bytes, character/save/native-persistence fixtures,
  settings, certificate/private-key bytes and setup key survived.
- The same environment created and verified a real cold MariaDB snapshot, rejected
  a running console whose JavaScript asset was deliberately missing, restored the
  database/configuration, passed application health checks, and retained all checked
  account/world data. Portable world export/import preserved resources and progress;
  imported worlds remained archived. The uninstaller's preview, verified per-world
  exports, cold recovery ZIP and complete removal also succeeded.
- Website changes have **32 catalog/web tests passing** plus Chromium/Firefox
  desktop/mobile checks for description previews and the shared client-page design.
  These do not imply that website deployment has occurred.

Some initial test containers lacked enough advertised scratch space or audit-tool
prerequisites, and the first hosted-CI run exposed a test-only UID assumption;
those runs failed. They were corrected as fixture/environment issues
and rerun. No failed run is counted as a pass. Live tests used a private disposable
Docker daemon, no host Docker socket, no production mounts, no public listener and
no community game assets. No game server was started or gameplay claim added.

## Remaining risks, exceptions and intentional nonchanges

| Item | Disposition and reason |
| --- | --- |
| Docker worker/updater authority | Retained because provisioning and recovery require it. Scoped operations, server authorization and ownership checks reduce risk; compromise remains host-administrator impact. No heavyweight replacement service added. |
| Upstream image findings | Some matches refer to absent server components or operations not invoked by the client; others remain unresolved in supported distribution packages. Restrictive containers limit exposure, not eliminate it. No blanket suppression or claim of zero vulnerabilities. Package/CVE evidence and individual reasons are retained privately to avoid advertising operational details. Recheck every release and when upstream updates appear. |
| Runtime ABI and database compatibility | Do not replace the engine, database or base OS with an untested series just to reduce scanner counts. Compatible available security updates were included in fresh builds. Major database migrations remain separately gated. |
| Manual installation coordination | Host-root operators must stop worlds and finish jobs first. The existing legacy worker does not participate in a new install protocol. Use console-managed updates normally; root/Docker administrators and the installation's OS UID remain trusted. |
| Initial bootstrap trust | An attacker replacing the initial script can replace its verifier. Obtain/review it from the intended GitHub repository. Attestations authenticate released artifacts, not arbitrary modified bootstrap code. |
| Legacy release trust | Existing installations remain supported but cannot be retroactively certified. Run the new verified bootstrap once to establish authenticated provenance. |
| Outbound traffic/offline operation | No global egress firewall; downloads/builds/game services need network access. Explicit private-network database workflows remain supported. |
| Backups | Private, checksum-verified, not application-encrypted. Keep encrypted/off-host copies. A verified ZIP is not automatically restore-tested; whole-installation ZIP restoration still requires an administrator. |
| Hardware failures and gameplay | Synthetic interruptions and a real cold rollback do not reproduce every power/storage failure. No module/gameplay or proprietary engine security certification is made. |
| Repository administration | Main had no branch protection at review time. Configure required checks/review and protect workflow changes through GitHub repository settings. The available connector cannot change those settings; workflow guards do not replace administrator account security. |

## Release/deployment gate

Repository changes and website changes were held during this review. Before
public distribution, run final regression/source/security checks, approve the exact
release commit, and let the trusted workflow build, attest and verify it. Mirror
only those verified GitHub bytes to the website; compare the served archive and
scripts. The website must never rebuild an alternative archive for that version.

Repository settings requiring administrator access, the first official attested
release, website mirroring and external deployment verification are separate from
local test results. Do not claim those external operations succeeded until their
actual workflow/deployment results have been checked.

### Completed release and website verification

The release gate subsequently passed for **0.9.0**, source commit
`844d15eea9f3378b1d784ec1dd944f4f2c580083`. GitHub's unit, browser, security,
build, attestation and publishing jobs all succeeded. The published archive and
attested inventory passed the local verifier without GitHub account credentials;
the archive matched the reproducible local build byte-for-byte. The verified
assets were mirrored and the actual website downloads compared byte-for-byte.
Live client, adventure and persistent-world pages passed Chromium/Firefox checks.
See the [delivery record](REVIEW-DELIVERY-0.9.0.md) for exact identities, results,
remaining administrator work and the changed-file inventory. Mint was not updated.

### 0.9.1 follow-up: update-page permission failure

After the owner's console-managed update on Mint completed, its update-check page
failed. The updater's umask 077 reduced a requested 0755 provenance directory to
0700; the unprivileged worker could not read its nonsecret installation summary.
The initial existence check was outside the provenance reader's error handler.
This was a confirmed regression missed by the initial installation/rollback tests.

The fix explicitly sets the summary directory to 0755, leaves retained evidence
private, and returns UNKNOWN for inaccessible or malformed provenance records.
Three new regressions reproduced failures before the fix. Correcting only that
directory's mode on Mint restored the actual update-check operation: installed
0.9.0, latest 0.9.0, no error, completed job and no update blockers. No reinstall,
world changes or permission changes to player data were needed. Mint's legacy
update provenance remains UNVERIFIED; fixing readability does not authenticate
the installation retroactively.

The corrected source passed all 157 unit tests, including the three new cases,
as an unprivileged non-default UID. Source and generated-installer checks passed;
official release publication still requires its independent CI and attestation gates.
