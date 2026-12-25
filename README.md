# Worldkeeper

An automated, containerized NWN:EE adventure and persistent world provisioning client for Linux and Docker. Preserve original community content, manage worlds locally, and see what has—and has not—been validated.

[Website and installation guide](https://client.dungeon-master.ai/) · [Adventures](https://adventures.dungeon-master.ai/) · [Persistent worlds](https://worlds.dungeon-master.ai/) · [Administration manual](client/README.md)

## What it does

- Browse public module catalogs or import your own module and supporting files with a guided dependency review.
- Turn off either public directory, or both for personal-module hosting; local accounts and server management remain available.
- Download checksum-verified server and player dependencies; provision a stopped world before starting it.
- Manage server settings, allocation, players, saves, archives, exports and imports from a local web console.
- Use local usernames, passwords and per-user permissions, stored in a private MariaDB.
- Run one active world on UDP 5121. Administration and optional NWSync share TCP 5121.
- Review and install published client updates from the local console, with progress and recovery snapshots.

Original community resources are the default. Provisioning readiness is not a claim of full NWN:EE gameplay compatibility. Startup, player entry, static analysis, repair verification and gameplay require separate evidence. Any future compatibility repair must be a separate, optional, documented edition.

## Install

Requires Linux **x86-64**, Python 3.9 or newer, Docker Engine and the Docker Compose plugin. The installer does not install Docker or change your firewall.

```sh
git clone https://github.com/Stille-Vande/worldkeeper-client.git
cd worldkeeper-client
# Review the source; verification happens before sudo is requested.
python3 install.py
```

By default, open **https://127.0.0.1:5121** on the host. The installation generates a local certificate; verify/trust it or install your own certificate. Use the one-time key in `/opt/worldkeeper/access.txt` to create your local administrator account. Subsequent sign-ins use your local username and password. Public module downloads need no account.

After setup, update through **Client & updates**. Existing installations older than 0.8.1 need a one-time installation from the current Git checkout before using the UI updater. Remove the installation with **uninstall.py**, which offers exports and a recovery backup. For LAN/headless access, encryption, NWSync and recovery, follow the [administration manual](client/README.md). NWSync is disabled by default. Your own modules, credentials and saves stay local.

The root `install.py` and standalone Python installer install the same published GitHub release. Installation and removal use only `install.py` and `uninstall.py`; there is no shell bootstrap. Authenticated releases include verified build provenance; explicit developer installs use `--from-source` and are labeled UNVERIFIED. See [release verification and legacy migration](docs/RELEASES.md). Installation/update builds Docker images and needs Internet access. Stop worlds and finish other jobs before updating.

## Understand the trust boundary

The management worker controls Docker and therefore has effective host-administrator privileges. The worker and the temporary update helper receive the Docker socket. Game, database, console and NWSync containers do not.

The stack publishes only TCP/UDP 5121, but it is **not offline or outbound-network isolated**. Enabled catalogs and downloads, requested updates, image/package builds and game services can need external connections. Both public directories can be disabled; update checks are manual. See [architecture](docs/ARCHITECTURE.md), the [external destination inventory](docs/NETWORK.md), [recovery guidance](docs/RECOVERY.md), the [manual](client/README.md#network-and-trust-disclosure), and [security reporting](SECURITY.md).

Tests and security scans reduce risk; they do not prove that software contains no vulnerabilities. This repository contains client source and synthetic tests, not production credentials, security incident reports, game assets or the community module archive.

## Develop

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r client/requirements.txt
python scripts/run_tests.py
```

Unit tests use temporary files and fake Docker/HTTP services. They do not deploy games or require a Docker socket or database server. [Contributing](CONTRIBUTING.md) describes browser tests and release packaging.

## License

Copyright (C) 2026 Stille-Vande and Worldkeeper contributors.

Worldkeeper's original code is licensed under **GNU GPL version 3 only** (`GPL-3.0-only`), without warranty. See [LICENSE](LICENSE). Upstream components and community content retain their own licenses; see [third-party notices](THIRD_PARTY_NOTICES.md). This project is not affiliated with or endorsed by the owners of Neverwinter Nights.

### NWNX plugins

Open a server's **Manage → NWNX plugins** tab to choose its plugins and read their official documentation. Stop the server before saving changes. All plugins from the bundled official NWNX release are installed; each world's template supplies its starting selection. [Runtime details and limits](docs/NWNX.md).

Questions, requests and feedback belong in [GitHub Discussions](https://github.com/Stille-Vande/worldkeeper-client/discussions). Use [Issues](https://github.com/Stille-Vande/worldkeeper-client/issues) for reproducible bugs and the [private security-reporting process](SECURITY.md) for suspected vulnerabilities.
