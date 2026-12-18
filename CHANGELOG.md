# Changelog

## 0.8.2

- Group navigation into My servers, Library, Operations and Administration, with one expandable group at a time.
- Keep the current page highlighted, hide unavailable groups, and simplify setup by hiding navigation until sign-in.
- Replace the mobile scrolling menu strip with a full-height drawer, keyboard dismissal and focus handling.

## 0.8.1

- Correct extracted source directory and shell-script modes when updating from the private helper.
- Require the console page and JavaScript assets to load before an installation can pass its health check.
- Preserve live directory ownership when restoring configuration snapshots.
- 0.8.0 remains a pre-release; 0.8.1 supersedes that candidate.

## 0.8.0 — console-managed updates

Initial installation now uses a Git clone and the root Python installer. Client & updates can review and install a published GitHub release with a separate permission, bounded checksum-verified downloads, live progress, management/database recovery snapshots and rollback attempts. Active worlds/jobs prevent updating; failed recovery blocks further mutations. Uninstall.py remains the export-and-remove path and shares the maintenance lock. Source/license links and installed license notices are included.

No community resources or original save formats are modified.

## 0.7.2 — initial public source release

Publishes the existing Worldkeeper client source under GPL-3.0-only, with portable unit/browser fixtures, continuous integration, installation documentation and a private vulnerability-reporting policy.

The client payload matches the deployed 0.7.2 source. Features include local account administration, module provisioning/import, settings, archives, export/import, Python installation/removal, private MariaDB, optional NWSync and manual update checks. This source publication does not modify community modules or assert new gameplay-validation results.
