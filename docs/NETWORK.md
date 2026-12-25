# External network inventory

Only administration/NWSync TCP 5121 and one active game's UDP 5121 are published.
That is an inbound-port model, not an outbound firewall or an offline guarantee.
The installer does not configure a router or the host firewall.

| Destination | Operation / data exchanged | Authentication and integrity / redirects |
| --- | --- | --- |
| `github.com/Stille-Vande/worldkeeper-client` | Git checkout, published release metadata, archive and attestations during install, an explicitly requested update check or an approved update | HTTPS; public reads need no account. Archive checksum and independent GitHub build identity verification. Redirects only to the fixed repository release paths and approved GitHub asset hosts. |
| `release-assets.githubusercontent.com`, `objects.githubusercontent.com` | GitHub release asset delivery | HTTPS; bounded download size and explicit redirect checks on each hop; no ambient proxy credentials or cookies. |
| `github.com/cli/cli` and its approved GitHub asset hosts | Fetch the pinned verification utility during authenticated installation/update | Fixed version, archive length and SHA-256, then a separate executable digest. No login token. |
| `tuf-repo.github.com`, `tuf-repo-cdn.sigstore.dev` | The GitHub CLI obtains authenticated TUF trust metadata during verification | The established verifier validates the TUF/Sigstore trust chain. No application account/password is sent. This is an additional network requirement, not an offline check. |
| `api.dungeon-master.ai` | Public catalog, module manifests and resource downloads when an enabled directory is browsed/provisioned | HTTPS, fixed API root, no redirects, bounded responses and SHA-256/size checks for files. No Discord/local management credentials. Catalog checksums establish agreement with that catalog, not authorship or safety. |
| `worlds.dungeon-master.ai`, `adventures.dungeon-master.ai` | Public catalog frames in the user's browser | HTTPS, fixed allowed frame origins and message origins. The public site sees normal browser requests; it does not receive local session credentials. |
| `nwn.dungeon-master.ai` | Player-file links opened by the user | Normal browser navigation to the public download page; not an arbitrary worker fetch. |
| `client.dungeon-master.ai` | Optional initial bootstrap download and informational links | HTTPS. Published bootstrap bytes are mirrored from GitHub. The initial script still needs a trusted source/review; see RELEASES.md. |
| Docker Hub / `registry-1.docker.io`, `auth.docker.io` and registry CDN hosts; `ghcr.io/nwnxee/unified` | Docker image pulls during install/update | Docker registry HTTPS and content-addressed image digests. Registry authentication tokens are handled by Docker; no Worldkeeper password is used. CDN delivery is managed by Docker. |
| `mcr.microsoft.com` and its Microsoft CDN delivery hosts | Pinned .NET runtime image during game image builds; SDK image only for the optional developer smoke test | Docker registry HTTPS and immutable image digest. No account credentials or telemetry from the installed runtime. |
| `codeload.github.com/nwnxee/unified` | Pinned NWNX source to rebuild the Ruby plugin during game image builds | HTTPS, exact commit and SHA-256 checked before extraction/build. No user-supplied source URL. |
| Alpine package mirrors; Debian package/security mirrors and configured MariaDB upstream package repositories | OS package installation/security updates inside image builds | Distribution package-signing and package-manager verification. Exact mirror/CDN hosts are determined by the pinned base image's repository configuration. |
| `pypi.org`, `files.pythonhosted.org` | Python packages during image builds | HTTPS via pip; direct application versions are pinned in requirements. Dependency resolution and OS security upgrades mean image builds are not promised to be bit-for-bit reproducible. |
| `github.com/niv/neverwinter.nim` and its release asset delivery | Download NWSync tooling while building its image | Fixed version and SHA-256 checked before extracting/executing the expected upstream tooling. |
| Explicit administrator-configured external MariaDB host | Optional legacy/external world database connection | Requires database-configuration permission and credentials; TLS verifies the configured hostname and CA. Private LAN databases are supported intentionally. |
| Game master/discovery services, game clients and services used by chosen NWN modules/plugins | Gameplay, public listing and optional module-specific services | Determined by the NWN engine/module/plugins. These destinations cannot be exhaustively enumerated by the provisioning client, and are not covered by a worker URL allowlist. |
| Local host address configured for NWSync | Game clients download declared player resources only after NWSync is enabled | HTTP or HTTPS according to the explicit NWSync setting; HTTPS requires an appropriate trusted certificate. This is an advertised download address, not a worker-side arbitrary URL request. |

Informational upstream documentation links do not cause the worker to fetch those
sites. CI additionally downloads pinned Gitleaks and Python audit/browser tools;
those are development operations, not installed background services.

## Input boundaries

Community filenames and module metadata do not grant permission to fetch
arbitrary URLs. Resource fetching uses the fixed catalog API and validated file
records. Local module imports only classify/copy permitted game data; they do not
run archive installers, shell scripts, arbitrary host plugins or commands.
Game resource interpretation still depends on the security of the engine and its
container boundary.

Release redirects are HTTPS-only and explicitly limited to approved GitHub hosts;
credentials, custom ports and unexpected repositories are rejected. Fixed HTTPS
hostnames remain subject to normal DNS and certificate validation. No URL filter
can replace trust in the configured CA store, DNS infrastructure and destination
operator. Explicit external database configuration remains available to authorized
administrators, including legitimate private-network destinations.

Host root, Docker administrators, and the local UID/GID used for the installation
are trusted. Restrict administration to trusted networks and grant permissions
carefully. There is no unrestricted Docker-command or host-shell API exposed to
browsers. Host-wide user/transfer/update permissions are deliberately broader
than access to one world; a backup may contain database credentials and player data.

## Optional catalog connections

Both public directories default to enabled. Administrators can switch them off
at the top of **Browse adventures** and **Browse worlds**, respectively. With both off,
the browser unloads the catalog frame and the worker rejects catalog API requests
and new remote resource fetches. Personal imports and existing local servers do
not depend on those services. Each directory can also be disabled individually.

Opening Client & updates only reads the local cached result. A new GitHub check
requires **Check for updates**; installation still requires explicit approval and
artifact verification. These controls are not enforced outbound network isolation.
The game, plugins, Docker daemon and image builds keep the network requirements
listed above. Host firewall policy remains the administrator's responsibility.
