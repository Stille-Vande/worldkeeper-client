# Changelog

## 0.9.4 — Personal modules and optional directories

- Guide personal imports through upload, file checks, server setup and review. Show missing server/player HAKs and TLKs, conflicting destinations and lowercase filename adjustments before saving.
- Save unfinished choices locally; retain matching file choices when adding dependencies. Resume uploads by verifying every received byte range and safely retry chunks after interrupted acknowledgements.
- Choose native persistence or private MariaDB and the bundled official NWNX plugins. Templates use the existing provisioning and server-administration screens; imported game resources remain unchanged.
- Add separate Adventures and Persistent worlds directory checkboxes, both enabled by default. Disabling both stops catalog API downloads and browsing while retaining personal imports and existing servers.
- Check GitHub for updates only on explicit request. Opening Client & updates reads the last local result. Verified release installation and recovery remain unchanged.
- Document private-PW operation, network boundaries, import validation and community support. No changes to game content, player data, ports or existing account permissions.

- Validation: 170 unit tests on Python 3.12 and 3.13; eight browser suites in Chromium and Firefox; source checks, repository/history secret scanning, Python dependency audit and high-severity static analysis. These checks do not certify gameplay or complete security.

## 0.9.3 — Themes and Python installation

- Add six local console themes, with Forest as the default and alphabetized choices. Theme preferences stay in the browser.
- Place the local account name and sign-out controls at the top right beside the theme selector; the name opens My account.
- Remove the shell installer. The GitHub checkout and generated standalone `install.py` still use the same attested release and protected privilege handoff. `uninstall.py` and console updates are unchanged.
- New releases contain only Python install/remove entry points; previous published artifacts remain immutable.
- Validation: 163 unit tests and eight browser suites in Chromium and Firefox, including Parchment hover contrast and account controls at 320–1440px. No module or player data changes.


## 0.9.2 — NWNX plugin controls

- Added a compact, searchable NWNX tab to each world's administration page, with individual plugin checkboxes, official documentation links and template-default restoration.
- Bundle all 47 selectable plugins in the pinned official NWNX release, plus Core and the .NET support library. Existing template/profile selections are preserved; unused plugins remain disabled.
- Include the .NET 10 runtime and Ruby 3.3. The official Ruby plugin is rebuilt against Debian's runtime with a documented initialization correction; no community module, HAK, TLK or script is changed.
- Enforce world-scoped settings permission, stopped-server edits and stale-form protection. Keep SQL enabled for MariaDB worlds. Plugin choices survive private exports/imports.
- Add regression coverage for plugin settings, authorization, runtime environment and responsive Chromium/Firefox controls.


## 0.9.1 — update-page provenance permissions

- Correct the nonsecret provenance directory permissions when installing through
  the console updater's private umask. This also repairs an existing 0.9.0 directory
  without changing retained private evidence permissions.
- Treat inaccessible or malformed provenance records as UNKNOWN instead of failing
  the update-check operation. No authenticity status is upgraded automatically.
- Add regressions for private updater permissions, unreadable and malformed records.
  Affected 0.9.0 hosts can restore update checks with
  `sudo chmod 0755 /opt/worldkeeper/provenance` (substitute their installation prefix),
  then install this release through the console. Do not recursively change modes.

## 0.9.0 — authenticated releases and recovery review

- Make the GitHub release archive the common installation/update source. Publish the generated shell/Python bootstraps, canonical uninstaller, release builder and website mirror utility together.
- Check GitHub build attestations with the pinned official verifier and exact repository, owner, workflow and commit identities. Verify before elevation and repeat verification after copying into private root staging.
- Add explicit version selection, verification-only mode, safe bounded archive handling and durable installation provenance. Legacy/source installations remain UNKNOWN or UNVERIFIED; no existing trust claim is upgraded automatically.
- Build deterministic archives from clean tracked Git source. Separate read-only checks/build, attestation and publishing permissions; attest the archive and release assets before publication.
- Verify recovery copies, preserve source on repeated installation, harden privileged temporary writes, persist maintenance state, and block mutations after unverified recovery. Check worker, console and JavaScript health before success.
- Preserve the acting account in background jobs, and record safe failure identifiers. Add installation, publisher, archive, authorization, recovery and data-preservation regression coverage.
- Document external connections, Docker authority, verification guarantees, backups, scan limitations and legacy migration. No changes to module content, gameplay, ports or original save formats.

For executed checks and remaining limitations, see [the engineering audit](docs/AUDIT.md).

## 0.8.4

- Correct the provisioning lookup HTTP method and preserve the selected edition while loading defaults.
- Add regression coverage for local authentication and browser selection behavior.

## 0.8.3

- Resolve human-readable module names before provisioning and honor catalog plugin requirements.
- Preserve original module resources while improving suggested server names and browser lookup behavior.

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
