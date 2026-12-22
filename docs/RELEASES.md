# Releases, installation and verification

GitHub is the authoritative source for Worldkeeper software. The repository
contains the bootstrap, installer, standalone uninstaller, application, Docker
build definitions, update/recovery code, verification code and release tooling.
The hosted module library is a separate service; its community content and
production credentials are not part of this software release.

## Installation paths

The recommended path is a Git checkout:

```sh
git clone https://github.com/Stille-Vande/worldkeeper-client.git
cd worldkeeper-client
python3 install.py
```

Review the bootstrap source before running it. Both this entry point and the
website's generated `install.sh`/`install.py` download the same published GitHub
release. They do not maintain independent installation implementations. Run the
bootstrap without sudo where possible: it downloads, verifies and checks the
archive first, then requests administrative access. Running it under sudo remains
supported, although downloads then occur as root.

Supported options include:

```sh
python3 install.py --help
python3 install.py --version 0.9.0 --verify-only
python3 install.py --version 0.9.0 --prefix /opt/worldkeeper --listen 192.168.1.20
```

Use an actually published version. Verification-only creates and removes temporary
files, contacts verification/download services, and never installs software,
changes an existing installation, starts containers or requests sudo. Explicit
version selection must match the release metadata exactly.

For development, `sudo python3 install.py --from-source` explicitly installs the
checked-out source using the existing installer. It is recorded as UNVERIFIED.
It is not a way to claim authenticity for an unpublished build.

The standalone `uninstall.py` release asset is generated from
`client/uninstall.py`. The checkout's root uninstaller is a thin entry point to
that same implementation. Existing installed uninstallers remain usable.

## What verification means

SHA-256 checks detect differing or damaged bytes. A checksum supplied beside an
archive does not independently authenticate its publisher, establish that it is
harmless, or show that it is the newest available version.

Authenticated releases also carry a GitHub artifact-attestation bundle. The
bootstrap and updater use a digest-pinned official GitHub CLI, downloaded into
private temporary storage. Its established Sigstore verifier checks the artifact,
certificate identity, GitHub OIDC issuer, exact main-branch workflow, source and
signer commit, hosted-runner origin, and the fixed repository and owner IDs.
No custom cryptographic algorithm or end-user GitHub login is involved.

The accepted signing identity is:

`https://github.com/Stille-Vande/worldkeeper-client/.github/workflows/release.yml@refs/heads/main`

GitHub, the Worldkeeper maintainers authorized to change main, the reviewed
bootstrap/verifier pins, Sigstore trust infrastructure, your system trust store,
OS and Docker are trust dependencies. Someone who replaces the initial bootstrap
itself can replace its checks. Obtain and inspect it through the repository you
intend to trust; a website's claim about its own script is not independent proof.

Administrative handoff copies artifacts into fresh root-controlled staging and
repeats cryptographic verification. It does not execute an extracted file from a
user-writable temporary directory. The updater similarly stages executable source
privately. Its small executable tmpfs is reserved for the pinned verification
utility; general temporary storage remains non-executable.

## Installation records

After successful application health checks, the installer writes
`PREFIX/provenance/installation.json`. It records version, source repository and
commit, archive checksum, release, verification method/status, timestamp and
installation path, without credentials. A verified installation also retains the
exact archive, metadata and attestation in a root-private evidence directory.
Source remains in `PREFIX/releases/VERSION/`; temporary extraction cleanup does
not erase the installed source. Repeated installation retains previous source
instead of deleting it before a replacement copy succeeds.

View the record in **Client & updates → Installation details**, or locally:

```sh
sudo cat /opt/worldkeeper/provenance/installation.json
```

The versioned source also provides `python3 -m worldkeeper.provenance --prefix
/opt/worldkeeper` when run from its installed source directory.

| Status | Meaning |
| --- | --- |
| VERIFIED | The accepted cryptographic verification succeeded for the installed archive and its protected receipt was retained. |
| UNVERIFIED | A local/source or legacy installation completed without that authenticated handoff. |
| FAILED | A verification result explicitly records failure; it does not authorize installation. Failed update attempts also remain failed jobs. |
| UNKNOWN | No readable, valid provenance record is available. |

Legacy installations are never automatically labeled verified. Updating from a
pre-attestation updater retains compatibility, but that old updater can only
perform its original checksum checks. Run the new verified bootstrap once to
establish an authenticated installation record. A failed attempted update does
not overwrite a previously valid installation's provenance with a success claim.
Release verification is separate from runtime file integrity, host integrity,
container vulnerability scans and community-module safety.

## One build and publication process

`scripts/build_release.py` builds deterministic archives from a clean tracked Git
commit. Untracked files, secrets in local ignored files and build caches are not
included. Symlinks and nonregular tracked payloads are rejected. Version constants
must agree. `release-source.json` inside the archive and the release manifest name
the exact source commit. The same builder generates the two website bootstraps,
standalone uninstaller and `SHA256SUMS`.

A maintainer approves a release by committing `.github/release.json` with its
version and prerelease flag on main. The source is **that exact commit**, not a
separate checkout selected later. Never set approval until the audit/release
checklist and installation tests are complete.

The workflow runs read-only unit, browser, source and security checks, then a
read-only build. A separate job has only the additional OIDC/attestation rights
needed to attest those artifacts. The final publishing job has contents-write
permission, re-verifies artifact hashes and trusted identity, and publishes a
draft only after all assets are present. Pull requests cannot publish or obtain
release credentials. Actions use immutable reviewed revisions. Previously
published version bytes must never be replaced. Repository administrators and
branch/workflow protections remain part of the trust boundary; workflow code
cannot protect against an authorized owner deliberately replacing it.

## Website mirroring

Run the public `scripts/mirror_release.py` on the website deployment host with
explicit release and static-asset directories. It fetches GitHub artifacts,
verifies archive provenance and the attested checksum inventory, compares copied
bytes, retains an immutable version directory and changes `latest.json` last.
It never rebuilds or repackages software. The website routes must permit the
archive and its `.sigstore.json` bundle. The website's three installer/removal
assets come directly from that release.

Offline installations/updates are not supported by the automatic bootstrap:
verification trust metadata, release downloads and image/package builds need
network access. An existing installation can manage already-installed worlds
without catalog/update services, subject to each game's own network needs.
