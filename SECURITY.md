# Security policy

The [engineering audit](docs/AUDIT.md) records the review scope, executed checks,
remaining trust boundaries and limitations. [Release verification](docs/RELEASES.md)
explains how to authenticate published software and why a checksum alone is not
publisher authentication. No scan or attestation is a guarantee of complete security.

Please report suspected vulnerabilities privately using [GitHub's private vulnerability reporting form](https://github.com/Stille-Vande/worldkeeper-client/security/advisories/new).

Do not put credentials, private modules, player data, working exploit instructions or infrastructure details in public issues. Include the affected client version, impact and a minimal reproduction using synthetic data in the private report. Coordinate any public disclosure after assessment and remediation.

Security maintenance targets the latest stable client release. Older releases should be upgraded; back up worlds first and follow the administration manual. There is no guaranteed response-time or support SLA.

The worker has effective host-administrator access through Docker. Restrict administration to trusted users and networks, require HTTPS, protect backups and keep the host, Docker and client updated. See [architecture](docs/ARCHITECTURE.md) for the actual isolation boundaries and external connections.

Automated checks, vulnerability scans and manual review cannot establish that every component or community module is safe. Published summaries describe scope and limitations. Sensitive operational findings and unresolved exploit details are handled privately.
