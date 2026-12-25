# Architecture and network behavior

See also the detailed [external destination inventory](NETWORK.md),
[release trust model](RELEASES.md), [recovery procedures](RECOVERY.md), and
[executed engineering review](AUDIT.md). Release authenticity is independent of
runtime filesystem integrity and module gameplay validation.

Worldkeeper is a local Linux/Docker control plane with a separately hosted public module catalog. One installation can retain multiple stopped or archived worlds and run one active game on UDP 5121.

| Container | Purpose | Access |
| --- | --- | --- |
| Edge gateway | Routes administration and optionally NWSync on TCP 5121; terminates local TLS | Only published web listener; internal upstreams are not separately published |
| Console | Local web UI, sessions and bounded API forwarding | Internal listener; no Docker socket |
| Worker/agent | Provisioning, lifecycle, local library, updates, exports and database coordination | Docker socket and installation data; effective host-administrator authority |
| MariaDB | Local users, permissions, management metadata and optional per-world schemas | No network or TCP listener; restricted Unix-socket accounts |
| Game (per world) | NWN:EE/NWNX runtime and that world's mutable files | Active game uses UDP 5121; no Docker socket; restricted mounts/resources |
| Temporary updater | Applies an approved published release and manages recovery snapshots | Root filesystem capabilities, Docker socket, this installation directory and host networking for health checks; no listener or published port |
| Temporary NWSync builder | Builds player resources from declared HAK/TLK dependencies | Network disabled; resource limits; no Docker socket |

Per-world database socket relays are worker processes, not additional containers. Each local world has a restricted database account/schema and socket; it cannot administer other schemas. A Docker administrator or compromise of the management worker remains outside this isolation boundary.

## Authentication and storage

One-time installation-key setup creates a local administrator. Subsequent sessions use local usernames/passwords and explicit permissions; there is no external identity provider. Management records live in MariaDB; world resources, saves, original native persistence, generated configuration and protected bootstrap secrets remain local files. Worlds keep their original persistence format unless an explicitly prepared edition specifies otherwise.

Export ZIPs include world data and credentials and are not encrypted. Keep them private. The uninstall tool offers exports plus a cold installation backup before removing the identified installation. See the [manual](../client/README.md) for export limits and recovery behavior.

## Network connections

- Browser: local administration, plus enabled public catalog frames used for browsing modules.
- Worker: enabled catalog API, manifests and dependency files; GitHub release checks only when requested. Personal module provisioning uses local resources.
- Installation/update: image registries and OS/Python package sources used by Docker builds.
- Game: public game services and any behavior implemented by the selected module/plugins.
- NWSync: public player-resource downloads only when explicitly enabled; off by default.

The stack does not enforce a destination allowlist for outbound traffic. Publishing only TCP/UDP 5121 limits incoming listeners; it does not mean external traffic is impossible. No automatic router/firewall change is made by the installer.

## Validation boundaries

Unit/browser tests verify client behavior with owned synthetic fixtures. They do not prove successful engine startup, player entry or gameplay in every module. Checksums verify that received bytes match a manifest, not that those bytes are harmless or functionally compatible. Original content, source documentation and independent validation status must remain visible when preparing editions.

See the [update process and recovery limits](../client/README.md#updates-from-the-console-080) before applying a release. Update metadata remains in local files so progress survives database maintenance.
