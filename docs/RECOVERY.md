# Updates, backups and recovery

Use **Client & updates** for normal updates. It checks active worlds, provisioning,
transfers, available space, the reviewed release and permissions before starting
an installation-scoped helper. The helper and manual installer/uninstaller share
a maintenance lock. Finish background work and stop worlds before any manual
installation; do not have another administrator initiate operations during it.
Manual installation rechecks running worlds after building images as well.
Maintenance state and installation configuration writes are atomic and flushed
before proceeding. If manual installation recovery cannot pass health checks, it
uses the same `recovery_required` block as the UI updater. Host-root operators
must still coordinate manual installation with other administrators; the existing
worker cannot retroactively acquire a new protocol during a legacy upgrade.

## Data retained

Normal updates preserve local accounts, permissions, settings, TLS materials,
world files, servervaults, characters, archives and per-world databases. They do
not update community game assets or convert original game persistence. Existing
installation paths and the current portable world ZIP format are retained.

The updater builds images before interrupting management. It then stops management
and the private database and makes a cold recovery snapshot under
`PREFIX/backups/client-update-JOB/`. Configuration and database copies are checked
for SHA-256 content, permissions and ownership before the snapshot is marked ready.
The snapshot includes the previous installation provenance record when present.
The game/servervault directories are not rewritten by the management update.

After installation, success requires the worker's authentication response, the
console page and its JavaScript assets, and the expected installed version. A
running container alone is insufficient. If application changes fail, recovery
revalidates the snapshot before replacing database data, retains failed database
data for investigation, verifies the restored copy, and checks the previous
management services. It never rolls game progress back to an older snapshot as a
side effect of a management update.

## Distinct backup states

- **Created:** a backup file/copy exists.
- **Verified:** its inventory/checksums and, for cold database copies, recorded
  ownership/modes match. This is a data check, not an application restore test.
- **Restored/tested:** a restoration actually ran and its stated checks succeeded.
  Synthetic regression tests do not mark a customer's own snapshot restore-tested.

The installation view reports the last update snapshot's actual state when
recorded. Portable world exports validate every inventory entry and hash, plus
ZIP structure. Legacy JSON-to-MariaDB migration now re-reads the backup archive
before committing migration or removing original records. Older JSON recovery
archives remain readable and are structurally validated; they are not retroactively
claimed to have authenticated provenance.

The uninstaller exports worlds and verifies copied ZIPs, then creates and checks a
cold whole-installation recovery ZIP before removal when backups are selected.
The recovery descriptor includes file and directory ownership/modes; restore it
with an administrator, not by blindly extracting over a running installation.
Existing older recovery archives may lack directory ownership records and need
that metadata reconstructed by the administrator. A failed export or recovery
backup prevents deletion. External databases require their own backup and are
not deleted by the client uninstaller.

## Interrupted operations

An updater that stops before applying changes leaves the installed services alone.
An interruption during snapshot/application/rollback is treated conservatively:
management mutations are blocked as `recovery_required` when the helper can no
longer confirm completion. This includes restart after an interrupted maintenance
operation. Do not clear that state merely to dismiss the message.

Keep worlds stopped. Preserve `data/client-updates/JOB/private.log`, the request
and status records, the recovery snapshot, previous source/images and any retained
failed database. Logs and snapshots may contain private operational information;
do not upload them publicly. Check free space, Docker health and filesystem
ownership. Restore the configuration and database only while the relevant services
are stopped, using the recorded installation identity and matching previous
images. Validate worker, console and account/world records before clearing a
recovery block. If a snapshot is damaged or ownership cannot be verified, automatic
recovery stops rather than guessing or silently discarding data.

Private update logs are bounded; activity records retain the existing bounded
history. Provisioning/import/export threads preserve the acting-account context.
Failure records use operation IDs and error classes rather than request bodies or
passwords. Docker logs also retain their existing size/count limits.

## Limits

Snapshots and exports contain passwords, local-account material and player data.
They are protected by filesystem permissions, not encrypted by Worldkeeper.
Use protected, preferably encrypted off-host storage. A backup on the same disk
cannot recover a lost disk. The maintenance tests use synthetic data and disposable
environments; they cannot simulate every hardware/power-loss failure or certify
all third-party database/image upgrades. Database major-series changes remain
blocked for a separately reviewed migration.
