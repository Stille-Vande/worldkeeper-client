# Changelog

## 0.9.7 — More room for your worlds

- The server administration workspace now uses the available screen width.
- Enabled adventure and persistent-world libraries fill the space below their section controls, with the listings scrolling inside the browsing box. The layout follows the window size and browser zoom.
- Disabled libraries remain local; their browse frames stay unloaded. Sign-in forms and reading dialogs keep their comfortable widths.

## 0.9.6 — Prepare player downloads when you need them

- Downloading or provisioning a module now skips NWSync preparation. It stays disabled until you enable it in that server’s settings.
- Enabling NWSync prepares the player files in the background when needed. Existing unchanged downloads are reused, and modules without HAK/TLK dependencies need no build.
- Build progress and retries use the existing job history. Disable NWSync to stop serving its files; prepared files remain available for reuse. Manual builds and retries require it to be enabled.

Existing worlds, saves and game resources are unchanged. Start still checks that enabled NWSync downloads match the selected module.

## 0.9.5 — Directory controls where you browse

- Enable or disable adventure listings at the top of **Browse adventures**, and persistent-world listings at the top of **Browse worlds**. Each checkbox saves immediately for this host.
- Administrators can still visit a disabled section to turn it back on. The disabled page stays local and does not load the catalog; users without settings permission do not see disabled sections.
- Remove the combined directory settings from My modules and Client & updates. Existing choices are kept, and failed saves leave the previous setting in place.

Your servers, modules, saves and account permissions are unchanged.

## 0.9.4 — Bring your own world

Hosting a module of your own now has a guided setup, and you can choose whether the public libraries appear in your console.

- **A clearer path from upload to server.** My modules walks you through uploading files, checking dependencies, choosing server options and saving a reusable template. Missing HAKs/TLKs, filename adjustments and conflicting file locations appear before you finish.
- **Pick up where you left off.** Setup choices survive a refresh, and interrupted uploads can resume after checking the parts already received. Adding a missing file keeps the choices you've already made for unchanged files.
- **Choose what your world needs.** Select native persistence or a private MariaDB database and choose from the bundled NWNX plugins. Once provisioned, your module has the same administration screens as a library download. Original game files stay unchanged.
- **Keep the public libraries, or make room for your own collection.** Adventures and Persistent worlds now have separate switches, both on by default. Switch both off to stop catalog browsing and new API downloads while keeping local imports and server management available.
- **Check for updates on your schedule.** Opening Client & updates shows the last result; the Check for updates button contacts GitHub when you ask. The existing verified updater and recovery snapshots remain in place.

Existing worlds, saves, accounts and permissions are retained. No changes to gameplay or the port setup.

Checks run: 170 unit tests on Python 3.12 and 3.13; eight browser suites in Chromium and Firefox; source, secret, dependency and static-analysis checks. These cover the client, not gameplay validation of community modules.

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
