# Worldkeeper administration guide

This guide covers getting your first game running and looking after it afterward.
Use the built-in libraries to find something to play, or bring a world of your own.
Once a server is set up, you manage it from the same web console either way.

- [Install and start your first server](#getting-started)
- [Manage servers and saves](#local-administration)
- [Bring your own modules](#your-own-modules)
- [Update Worldkeeper](#updates-from-the-console-080)
- [Move worlds or uninstall](#export-import-and-complete-removal-070)
- [Set up NWSync and HTTPS](#nwsync-and-encryption)
- [Choose a theme](#appearance-and-account-controls)

Need a hand? Ask in [Discussions](https://github.com/Stille-Vande/worldkeeper-client/discussions).

## Getting started

Linux x86-64 and Docker Engine with the Compose plugin are required. The local
stack publishes only TCP 5121 and UDP 5121. Administration and NWSync share TCP;
one active game uses UDP. Multiple modules can remain installed, but stop the
active world before starting another. Stopped instances retain their files and
planned allocation; resources are rechecked at Start.

Install Git, Python 3.9 or newer, Docker Engine and the Compose plugin first, then
clone and inspect the client source:

```sh
git clone https://github.com/Stille-Vande/worldkeeper-client.git
cd worldkeeper-client
python3 install.py
```

The checkout's root installer downloads and authenticates the same published
GitHub release as the generated website bootstrap. It requests administrative
access after verification to create private installation directories and Docker resources.
It does not install Docker, change the firewall, or modify unrelated containers.
Worldkeeper code is GPL-3.0-only; community content and upstream dependencies retain
their own licenses. LICENSE and third-party notices are included in installed releases.

The default console bind is `127.0.0.1:5121`. For a headless machine use an SSH
forward (`ssh -L 5121:127.0.0.1:5121 user@host`) or explicitly set a trusted LAN
address with `sudo python3 install.py --listen 192.168.1.50`. The loopback address remains
available too. For Internet play, forward only TCP/UDP 5121. Set a reachable
NWSync host address and require HTTPS for administration before exposing TCP
outside your LAN. The console access key is in the installation's
`access.txt`. Enter it once to create the first local administrator username and
password. Thereafter, sign in with a local account; the setup key cannot sign in
or reset a password. No external identity or email is used by the client.
Public Adventure/Persistent World templates and player files require no account.

After signing into administration, select a prepared edition, review
CPU/RAM/port requirements and provision it. Downloads resume on retry and verify
SHA-256, MD5 and byte length. Provisioning leaves the game stopped. Use Start when
ready. Public listing is a separate setting. No database, worker or internal
gateway listener is published on another host port.

Each instance has its own writable files, characters and persistence. Chapters
within a campaign use the same instance directory and servervault. Choose a
chapter while stopped; changing chapters does not replace saves or databases.
Required player files have a separate public download link.

MariaDB editions automatically use one private MariaDB server shared by this
installation. It has no Docker network, TCP listener or published ports. Each
world receives a separate schema and restricted account, reached through its own
mounted Unix socket. The socket accepts only that world's database account and
blocks account switching. No TLS is needed for this local transport. Database
accounts cannot access another world's schema, read server files, grant rights,
or administer the database server. Each account is limited to eight connections
and 60 seconds per statement; the shared server has a 1 GiB memory limit.

Databases shows service health and per-world usage. My servers → Manage → Show
database connection reveals that world's script connection details only on
request. Use NWNX SQL's MySQL backend with host `localhost`, port `0` and the
provided credentials; the socket is `/run/mysqld/mysqld.sock`. Existing external
database assignments retain mandatory TLS and hostname verification. Clean
repository seeds initialize only a new empty schema or an interrupted
initialization owned by the same instance.

Use `docker compose -f INSTALL_ROOT/compose.json logs agent console` for service
status. Logs do not contain repository tokens or database passwords. The GUI
provides bounded game logs and saves characters before a normal stop. If player
count or saving cannot be confirmed, the GUI requires explicit interruption
confirmation.

Rerunning the installer preserves data, access credentials and game containers.
It stages a versioned release, builds console, game and database images, then updates
only its management services. It does not automatically upgrade running game
containers. Back up `INSTALL_ROOT/data` before a major upgrade. Cache objects are
reusable; instances contain the mutable data that must be backed up.

## Local administration

My servers → Manage opens a full administration workspace. World settings exposes
55 bounded server and gameplay options, with search, categories, per-setting
defaults and a review before saving. Stop the server before applying changes;
normal status refreshes retain unsaved drafts. Network internals, debugging,
vault layout, full-module autosaves and unbounded resource controls stay managed.
Restore template defaults keeps passwords, files and player progress.
Configuration history retains the previous 30 settings revisions.

Archive a stopped instance to retain its files and release CPU/RAM/port allocation.
Restore reviews fresh allocation and leaves the server stopped. Permanent deletion
requires its exact name and removes its local files, progress and local backups.
It removes the instance's managed MariaDB schema and account, if assigned. It
never deletes central repository content or an external MariaDB database.
Downloads → Remove unused downloads cleans only unreferenced local cache objects;
active, archived and pending instances retain their dependencies.

Favorites can be saved from embedded Worlds and Adventures catalogs. Activity
provides searchable local action history. Players provides character-save,
broadcast and confirmed disconnect controls when the edition includes its bridge.
Recovery snapshots local servervault, native database and saves directories while
stopped; each restore retains a pre-restore copy. MariaDB requires its own database
backup; it is not included in these progress snapshots. Built-in local snapshots are limited to 2 GiB/20,000 files
and 50 snapshots per instance.

## Updates from the console (0.8.0)

Use **Client & updates → Check for updates → Review update → Install update**.
Initial installation uses Git; subsequent updates use published GitHub release
packages, not a checkout of the development branch. Update installation has a
separate `host.update_install` permission, included for local administrators.
Read-only update access does not grant software-installation authority. Opening this page reads the last local check; it does not contact GitHub. Press Check for updates to request a new check. Checks within 30 seconds reuse the latest result.

Stop every world and finish provisioning, transfers and imports first. Updates
require at least 8 GiB free for builds, plus the size of the managed database and
2 GiB reserve for its recovery snapshot. Release metadata and archives use HTTPS;
redirects are restricted to GitHub's repository/asset hosts. The updater verifies
SHA-256, byte length, archive paths and the selected version before execution.
The release archive and asset inventory must also pass GitHub build-attestation
verification against the expected repository, workflow and source commit. A
checksum alone is not publisher authentication. See [release verification](../docs/RELEASES.md).

A temporary installation-scoped updater container builds the release images while
management remains available. It then pauses management and MariaDB, snapshots
configuration/authentication/TLS files and the complete local database, applies
the images, and checks worker and pinned local HTTPS health. Progress reconnects
when the console returns. Worlds, users, settings and saves are retained; games
remain stopped. Concurrent installations/removal and conflicting console actions
are blocked during the operation.

If application fails after the snapshot, the updater attempts to restore the
previous configuration, database and management images. If it cannot verify
recovery, the UI blocks mutations and requires a host administrator. Private logs
and snapshots remain under the installation's `data/client-updates/` and
`backups/client-update-*` directories. Do not publish them: snapshots contain
credentials and player data. Retain separate world backups; the update snapshot
covers management/database state, not a second copy of every world file.

The temporary updater has root filesystem capabilities, Docker-socket access,
a mount of this installation and host networking for loopback health checks. It
publishes no port and runs no listener. Like the worker, it has effective host
administrator authority. Its stopped container is retained for diagnosis and
is included in normal uninstallation. New installations build six images.

## Export, import and complete removal (0.7.0)

Use **Export & import** to export all stopped/archived worlds, or **Export world**
on an individual server. Each private ZIP includes installed files, dependencies,
characters, saves, gameplay settings, original configuration/history and supported
local MariaDB table data. ZIPs include game credentials and player data; they are
not encrypted. Download them somewhere private. Transfers require the explicit
host.transfers permission (included for administrators).

Import verifies paths, size limits, SHA-256 and ZIP integrity, and creates a new
archived instance. Restore it to review fresh CPU/RAM/port allocation, then start
it yourself. Public listing and NWSync remain disabled. Game passwords are retained;
local database and engine administration credentials are regenerated. Local users,
sessions, TLS keys and old host paths are not activated from a world ZIP. Original
configuration and historical snapshots remain available in the retained source ZIP.
Only managed gameplay settings are activated; the new host supplies network settings.

Limits: 64 GiB expanded and 100,000 files per world. MariaDB portable exports support
up to 100 ordinary InnoDB/MyISAM/Aria/MEMORY tables, including binary, decimal and
temporal values and supported generated columns. Views, triggers, routines, events,
external databases and unsupported schemas stop export with an explanation. They
are never silently omitted. No raw SQL scripts from uploaded archives are executed.
Database restoration uses a newly created, restricted world account/schema.

To remove the installation, stop worlds and wait for active jobs first. Keep the
management services running so the script can export. Run the removal script from your Git checkout:

```sh
cd worldkeeper-client
sudo python3 uninstall.py
```

The script offers backups by default, calls the same Export all worlds operation,
verifies copied world ZIPs outside the installation, then stops services and adds
a verified cold installation recovery ZIP. That additional safety copy preserves
local accounts, unprovisioned imports and other data; restoring it requires an
administrator, while world ZIPs use the client Import feature. A failed export or
backup aborts removal. Backup folders are private under the invoking user's
`Worldkeeper-backups` directory. Use `--backup-dir /mnt/backups/worldkeeper` to
choose another location, `--prefix /custom/install` for a custom installation, or
`--preview` to list the removal scope without changing anything.

After confirmation, removal deletes only the identified installation's containers,
networks and entire installation directory, and removes its unused client image
tags where safe. Docker, shared image/build caches, external databases, unrelated
applications and firewall/router rules remain. Downloaded scripts/archives outside
the installation are not tracked and may be removed separately.

## Your own modules

**My modules → Add your module** accepts a `.mod`, supporting files, a folder,
or a ZIP package. Name it as players know it, then follow four steps:

1. **Upload:** large files use bounded chunks. Pause safely, or return after an
   interruption and reselect the same file. Every received byte range is checked
   before resuming; a same-name, same-size file with different contents is rejected.
   Keep the browser open while uploading. File checking continues on the worker.
2. **Check files:** see declared HAK/TLK requirements for every included module,
   with separate server and player availability. Review destination conflicts,
   lowercase filename normalization and the expandable file-placement table.
   Add missing files without losing choices for unchanged resources.
3. **Server setup:** choose the starting module, native/NWN SQLite or private
   MariaDB persistence, and official bundled NWNX plugins. MariaDB requires NWNX
   SQL and creates an empty, restricted database for the instance. Existing scripts
   must use its connection; the importer does not translate persistence code or
   execute uploaded SQL. ServerLogRedirector retains the launcher's logging default.
4. **Review:** inspect the file counts, runtime choices and checks, then save the
   reusable template. Use Provision separately; the server remains stopped.

Draft choices are saved on this host and survive a refresh. My modules has search,
status filters and favorites. A provisioned personal module uses the same settings,
plugins, players, backups, archive and deletion screens as a catalog module.
Its player-files link creates a local ZIP containing only files assigned to players.
Both server and player copies of declared HAK/TLK requirements must be present.

Original uploads and SHA-256 checksums are retained in the local cache. Matching
resources are deduplicated; case normalization changes deployment filenames, not
resource bytes. Structural/dependency checks are separate from provisioning,
startup, player entry and gameplay validation. Import success certifies none of
those runtime/gameplay stages. No scripts or HAK/TLK contents are repaired.

ZIP traversal, links, unsupported entries and executable installers are rejected
or excluded. Extract RAR/7z locally first. Custom NWNX binaries are not accepted.
Existing player saves/servervaults belong in private world exports, not deployment
templates. Native database files can be included: stop the source server before
copying them. SQL documents stay as references and are not executed.

### Personal hosting without public directories

Use **Enable adventure listings** at the top of **Browse adventures**, or
**Enable persistent world listings** at the top of **Browse worlds**. Both are on
by default, including on existing installations. Each checkbox saves immediately.
Administrators can still open a disabled section to turn it back on; other users
do not see disabled sections. A disabled page makes no catalog requests.
A local account with `host.security` permission can change these host-wide choices.
Turn both off to hide the listings and reject catalog API requests and new remote
file downloads. An active preparation/download must finish before changing them.
Old catalog provisioning reviews are invalidated; saved servers, characters,
archives, downloaded resources and personal templates are retained.

No catalog service is needed to import local files, provision them from the local
cache or administer an existing server. Updates remain a separate, manual GitHub
operation using the established verified-release and recovery path. `git pull`
inside the source checkout does not update a running installation; use the console
updater. No second update script or automatic background updater is required.

This is application-level independence, not an air gap or network firewall.
Initial installation and updates still need release/verifier, image and package
sources. NWN, enabled plugins, public listing, NWSync and administrator-selected
external databases can have network requirements of their own. For a private PW,
restrict management access, leave public game listing off if appropriate, review
enabled plugins and apply/test suitable host egress rules. Full offline bootstrap
or offline verification is not currently supported. See [network inventory](../docs/NETWORK.md).


## Users and management storage

Users & access lists local accounts with searchable, sortable columns. An
administrator creates usernames and passwords, assigns specific servers or all
current and future servers, and selects Viewer, Operator, Administrator or Custom
rights. No self-registration or external identity service is required.

Rights separately cover viewing, lifecycle, settings/allocation, player controls,
progress backups, credentials, archiving, permanent deletion, provisioning, local
imports, cache management, database status, activity, updates, encryption and users.
Changes apply to existing sessions immediately; accounts can be disabled and all
their sessions revoked. Sessions expire after 12 hours. Each user has separate
catalog favorites. My account changes your password after checking the current
password. Administrators can reset another user's password in Users & access.
Passwords are 15–128 characters, stored only as salted scrypt hashes. Sign-in
attempts are limited locally and in MariaDB; password changes revoke sessions.

Upgrading from older external-authentication client releases signs out old sessions and starts
one-time local setup using the installation key. The first local administrator
has all permissions. Existing identities, grants and favorites are retained, but
cannot sign in until an administrator assigns them local credentials. 

The installer now starts the same private MariaDB for management storage even
when games use native persistence. A separate restricted administration schema
stores users, grants, hashed sessions, world configuration, local-import metadata,
provisioning records, activity, configuration history, manifests and favorites.
Games cannot access it. Current runtime settings.tml files are still generated on
disk from managed settings; module payloads and original save formats remain files.
Bootstrap installation/connection secrets and portable progress-backup manifests
remain local files needed to start services and restore artifacts.

Existing JSON management records migrate transactionally. The migration verifies
and retains a protected archive in data/state-migration before removing old active
JSON records. Failed initial upgrades restore the old records; a retry reimports
that restored state. Startup checks wait for the database-backed worker and local
console. Users & access → Management storage shows the active backend and size.

## NWSync and encryption

Downloading and provisioning a module do not prepare NWSync files. Enable
NWSync in that server’s settings to build player-only resources from its
declared HAK/TLK files using checksum-pinned neverwinter.nim 2.4.2 tooling in a
networkless, resource-limited container. No module contents, saves, database
files, passwords or configuration are published. Equal output resources are
stored once and linked across local worlds. Additional installation files stay
available through Player files. Modules without HAK/TLK dependencies need no
NWSync download.

My servers → Manage → NWSync shows the host address, manifest, state and build
time, with enable/disable and rebuild controls. NWSync starts disabled for every new world. Prepared downloads remain private
until you explicitly enable NWSync for that server. Enabling it automatically
starts preparation if needed; progress and retries use the existing job history.
Unchanged prepared files are reused when you enable it again. Modules without
HAK/TLK dependencies need no builder. A LAN bind and reachable address are
required before enabling downloads. Manual rebuilds require NWSync to be enabled. The endpoint
is `http(s)://HOST:5121/nwsync/WORLD/`. Game clients need no sign-in to
fetch these player resources. Central public module package downloads also need no sign-in. Stop the server before changing or rebuilding downloads.
Start refuses an enabled manifest that no longer matches the selected content.
Archive and disable withdraw HTTP access; restore retains the prepared manifest.

Encryption provides independent “Require HTTPS” switches for administration and
NWSync. The gateway accepts HTTP and TLS on TCP 5121; internal protocol listeners
remain unpublished. When a switch is on, HTTP redirects to HTTPS for that service.
When off, HTTP and HTTPS are both available. Changing administration's requirement
revokes existing sessions so users sign in again with the new transport policy.

Each installation receives a unique locally generated certificate. Browsers must
trust it for HTTPS administration. A PEM certificate chain and matching private
key can be installed in Encryption; private keys are never returned by the API.
NWSync HTTPS requires a certificate trusted by the game client: the UI refuses
the locally generated self-signed certificate for this purpose. Stop NWSync-enabled
worlds before changing their encryption requirement or certificate, then start
them to advertise the selected protocol. Encryption settings and build metadata
are in MariaDB; certificate keys and generated gateway files remain protected
local bootstrap/runtime files. The client does not request or renew public
certificates automatically.

For a DNS name on this host, install with `--hostname host.example.org` together
with its LAN `--listen` address. Use a matching trusted certificate in Encryption.
The installer checks the local HTTPS listener against the exact installed
certificate, so a public-name certificate does not fail a loopback health check.

## Network and trust disclosure

The stack comprises the edge gateway (TCP 5121), internal web console, private
worker, one networkless MariaDB, per-world game containers (UDP 5121), temporary
networkless NWSync builders, and the short-lived updater described above. Database socket relays are worker processes, not
extra containers. Full purposes, mounts, ports and review limitations are published
at https://client.dungeon-master.ai/#technical-details.

The worker has the Docker daemon socket and therefore effective host-administrator
power. No game, database, builder or browser console receives that socket. Local
host/origin checks, session authorization and container restrictions reduce risk;
they are not a guarantee against host compromise.

Enabled public catalogs, manifests and files use the central web/API service;
explicitly requested update checks and packages use GitHub releases. Installing/upgrading also downloads
container images and OS/Python packages. Games may contact public game services.
The worker/game networks do not have a destination allowlist or enforced outbound
firewall. Local accounts, credentials, private modules and saves are not uploaded
by the client. NWSync remains disabled until explicitly enabled.

Only local username/password authentication is implemented. Public downloads
send no repository access token. Obsolete remote repository credentials are
removed when the worker starts. Version 0.6.3 also enforces installer network
ownership even when Python optimizations are enabled.


Security maintenance (0.6.4)
---------------------------
New installations require HTTPS for administration. The installer generates a
local certificate; verify its fingerprint or install a certificate you trust.
Existing explicit encryption choices are retained. NWSync remains disabled until
you enable it, and has its own independent HTTPS policy.

Updates rebuild all six images with fresh OS packages. When the managed database
image changes within the same MariaDB release series, stop all local games first.
The installer pauses management, stops the database, takes a private offline copy
under `backups/database-*`, and replaces only this installation's database
container. Failed readiness checks restore the snapshot and old container. Keep
these backups private; they contain account hashes, configuration and world data.
Cross-series database upgrades require a separately reviewed migration.

Runtime images omit development toolchains, runtime package installers and the
Ruby/.NET NWNX interpreter plugins. Modules requiring those interpreter plugins
are rejected before provisioning or starting. Existing community resource files
are never rewritten by this maintenance update.

The client website provides a dated summary of security review scope and limits.
Detailed scan findings, operational evidence and individual exception reasons
are retained privately for remediation. Unresolved upstream findings remain open,
even when no distribution fix is available. Scanner results are evidence, not a
guarantee that all code is safe.

### Compact navigation (0.8.2)

My servers stays directly accessible. Library contains the catalogs, your modules and favorites; Operations contains provisioning, downloads, export/import and activity; Administration contains databases, users, encryption and client updates. Groups expand one at a time and follow the current page. Pages and empty groups without access are hidden. On smaller screens, use the header menu; Escape or the backdrop closes it. Navigation stays hidden during initial setup and sign-in.

## Authenticated releases and audit details

See [release verification](../docs/RELEASES.md), [external network destinations](../docs/NETWORK.md), [recovery](../docs/RECOVERY.md) and the [engineering audit](../docs/AUDIT.md). Legacy installations retain their data and accounts but are not automatically marked verified. Use the new verified bootstrap once to establish provenance. Client & updates exposes the installation record without implying a runtime or host security scan.

## Appearance and account controls

Choose Dungeon crawl, Ember, Forest (the default), Moonlit, Parchment or Underdark
in the header. The choice stays in this browser, including before sign-in, and
does not change any world settings. Your local account name opens My account;
Sign out is beside it, to the right of the theme selector. On small screens the
controls wrap onto a second header row. No external assets or sign-in services
are needed for themes.
