# Reporting a security concern

If you've found a possible security issue in Worldkeeper, please [send a private report through GitHub](https://github.com/Stille-Vande/worldkeeper-client/security/advisories/new). Thank you for helping us look after the people hosting and playing these worlds.

Include the client version, what you observed, and steps we can use to reproduce it with test data. Please leave passwords, access keys, private modules and player data out of the report. Keep exploit details out of public issues while we investigate, and coordinate public disclosure after assessment and remediation.

For ordinary bugs and setup questions, use [Issues](https://github.com/Stille-Vande/worldkeeper-client/issues) or [Discussions](https://github.com/Stille-Vande/worldkeeper-client/discussions).

## Keeping your installation maintained

Security fixes target the latest stable release. Keep Worldkeeper, Docker and your host OS updated, keep private backups of your worlds, and use HTTPS for administration. Older installations can follow the [administration guide](client/README.md) and [recovery guidance](docs/RECOVERY.md) when upgrading. This is a community project without a guaranteed support response time.

Worldkeeper's management worker controls Docker and has effective host-administrator privileges. Give administrative access only to trusted people, and keep management access on trusted networks where possible. [Architecture](docs/ARCHITECTURE.md) describes each service's access; [Network connections](docs/NETWORK.md) lists outbound connections.

## How we check releases

The project uses automated tests, dependency and secret scans, and manual review. Published releases include build provenance that the installer and updater verify against this repository. [Release verification](docs/RELEASES.md) explains those checks, and the [engineering audit](docs/AUDIT.md) records the review scope and remaining limitations.

These checks provide evidence about a release; they don't guarantee that every component or community module is free of vulnerabilities. Sensitive operational findings and unresolved exploit details are handled privately.
